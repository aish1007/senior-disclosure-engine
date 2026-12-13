"""Load schema.postgres.sql into a throwaway PostgreSQL and try to break every guarantee. Run by hand: python docs/check_schema_postgres.py docs/schema.postgres.sql (needs a server on /tmp:5433)."""
import sys, json, hashlib, psycopg

DSN = "host=/tmp port=5433 user=postgres"
schema = open(sys.argv[1]).read()

with psycopg.connect(DSN, autocommit=True) as c:
    c.execute("DROP DATABASE IF EXISTS schema_test")
    c.execute("CREATE DATABASE schema_test")

conn = psycopg.connect(DSN + " dbname=schema_test", autocommit=True)
conn.execute(schema)
results = []


def ok(name, sql, params=()):
    try:
        r = conn.execute(sql, params)
        results.append(("PASS", name)); return r
    except Exception as e:
        results.append(("FAIL", f"{name} -> unexpected error: {e}".splitlines()[0]))


def refused(name, sql, params=()):
    try:
        conn.execute(sql, params)
        results.append(("FAIL", f"{name} -> was allowed"))
    except Exception as e:
        results.append(("PASS", f"{name} -> refused: {str(e).splitlines()[0][:90]}"))


h = lambda s: hashlib.sha256(s.encode()).hexdigest()
questions = [{"id": "dob", "type": "date"}, {"id": "tobacco_use", "type": "yes_no"},
             {"id": "tobacco_freq", "type": "single_select"}, {"id": "heart", "type": "yes_no"},
             {"id": "cancer_date", "type": "partial_date"}, {"id": "anything_else", "type": "free_text"}]
rules = [{"id": f"R{i}"} for i in range(1, 7)]
content = json.dumps({"questions": questions, "rules": rules})

ok("create users", "INSERT INTO users (name, email, role) VALUES ('Sudd','s@x','applicant'),('Jane','j@x','underwriter')")
ok("publish v7", "INSERT INTO template_versions (version, content, questions_hash, rules_hash, source_commit) VALUES (7, %s, %s, %s, 'abc')",
   (content, h("q7"), h("r7")))
ok("publish v8", "INSERT INTO template_versions (version, content, questions_hash, rules_hash, source_commit) VALUES (8, %s, %s, %s, 'def')",
   (content, h("q8"), h("r7")))
refused("template with no rules list", "INSERT INTO template_versions (version, content, questions_hash, rules_hash, source_commit) VALUES (9, '{\"questions\": []}', %s, %s, 'x')", (h("a"), h("b")))
refused("edit a published template", "UPDATE template_versions SET content = '{\"questions\":[],\"rules\":[]}' WHERE version = 7")
refused("delete a template version", "DELETE FROM template_versions WHERE version = 7")

iv = ok("start interview: pins latest published", "INSERT INTO interviews (applicant_id, template_version) SELECT 1, max(version) FROM template_versions WHERE status='published' RETURNING id, template_version").fetchone()
results.append(("PASS" if iv[1] == 8 else "FAIL", f"pinned version is {iv[1]} (expected 8)"))
iid = iv[0]
refused("change an interview's pin", "UPDATE interviews SET template_version = 7 WHERE id = %s", (iid,))

ok("save typed answer", "INSERT INTO answers VALUES (%s, 'tobacco_use', 'yes_no', 'true')", (iid,))
ok("autosave upsert", "INSERT INTO answers VALUES (%s, 'tobacco_use', 'yes_no', 'true') ON CONFLICT (interview_id, question_id) DO UPDATE SET value = EXCLUDED.value", (iid,))
ok("partial date with unknown", "INSERT INTO answers VALUES (%s, 'cancer_date', 'partial_date', '{\"unknown\": true}')", (iid,))
refused("wrong JSON type for yes_no", "INSERT INTO answers VALUES (%s, 'heart', 'yes_no', '\"yes\"')", (iid,))
refused("bad date format", "INSERT INTO answers VALUES (%s, 'dob', 'date', '\"11/09/1994\"')", (iid,))
refused("question not in pinned version (typo)", "INSERT INTO answers VALUES (%s, 'tobaco_use', 'yes_no', 'true')", (iid,))
refused("type differs from the template", "INSERT INTO answers VALUES (%s, 'heart', 'free_text', '\"yes\"')", (iid,))

disc = json.dumps([{"question_id": "tobacco_use", "text_shown": "Do you use tobacco?", "answer_type": "yes_no", "value": True}])
res = lambda d: json.dumps([{"rule_id": f"R{i}", "result": d.get(i, "PASS")} for i in range(1, 7)])
dec_sql = "INSERT INTO decisions (interview_id, template_version, engine_version, as_of, disclosures, rule_results, outcome, request_id) VALUES (%s, %s, 'git:3f9c', '2026-12-11', %s, %s, %s, 'req-1') RETURNING id"

refused("decision missing a rule result", dec_sql, (iid, 8, disc, json.dumps([{"rule_id": "R1", "result": "PASS"}]), "APPROVE"))
refused("decision with a duplicate rule", dec_sql, (iid, 8, disc, json.dumps([{"rule_id": "R1", "result": "PASS"}] * 6), "APPROVE"))
refused("APPROVE when R4 said REFER (wrong approve)", dec_sql, (iid, 8, disc, res({4: "REFER"}), "APPROVE"))
refused("SKIPPED without a DECLINE", dec_sql, (iid, 8, disc, res({3: "SKIPPED"}), "APPROVE"))
refused("decision on a different version than the pin", dec_sql, (iid, 7, disc, res({4: "REFER"}), "REFER"))
refused("disclosure missing text_shown", dec_sql, (iid, 8, json.dumps([{"question_id": "x", "answer_type": "yes_no", "value": True}]), res({4: "REFER"}), "REFER"))

with conn.transaction():
    did = conn.execute(dec_sql, (iid, 8, disc, res({4: "REFER"}), "REFER")).fetchone()[0]
    conn.execute("INSERT INTO referrals (decision_id, reasons) VALUES (%s, '[\"R4\"]')", (did,))
    conn.execute("UPDATE interviews SET status='decided', decided_at=now() WHERE id=%s", (iid,))
results.append(("PASS", "submit transaction: decision + referral + decided"))

refused("second decision for same interview (double submit)", dec_sql, (iid, 8, disc, res({4: "REFER"}), "REFER"))
refused("edit a decision", "UPDATE decisions SET outcome='APPROVE' WHERE id=%s", (did,))
refused("delete a decision", "DELETE FROM decisions WHERE id=%s", (did,))
refused("change an answer after decision", "UPDATE answers SET value='false' WHERE interview_id=%s AND question_id='tobacco_use'", (iid,))
refused("delete a decided interview", "DELETE FROM interviews WHERE id=%s", (iid,))
ok("underwriter claims and resolves referral", "UPDATE referrals SET status='resolved', assigned_to=2, final_outcome='APPROVE', resolved_at=now() WHERE decision_id=%s", (did,))
refused("edit a resolved referral", "UPDATE referrals SET final_outcome='DECLINE' WHERE decision_id=%s", (did,))

# knockout: DECLINE + SKIPPED is allowed
k = conn.execute("INSERT INTO interviews (applicant_id, template_version) VALUES (1, 8) RETURNING id").fetchone()[0]
ok("knockout decision: R1 DECLINE, rest SKIPPED", dec_sql, (k, 8, disc, json.dumps([{"rule_id": "R1", "result": "DECLINE"}] + [{"rule_id": f"R{i}", "result": "SKIPPED"} for i in range(2, 7)]), "DECLINE"))
did2 = conn.execute("SELECT id FROM decisions WHERE interview_id=%s", (k,)).fetchone()[0]
refused("referral for a non-REFER decision", "INSERT INTO referrals (decision_id, reasons) VALUES (%s, '[]')", (did2,))

# retire + restart
r = conn.execute("INSERT INTO interviews (applicant_id, template_version) VALUES (1, 7) RETURNING id").fetchone()[0]
with conn.transaction():
    conn.execute("UPDATE template_versions SET status='retired', retired_at=now() WHERE version=7")
    conn.execute("UPDATE interviews SET status='superseded' WHERE template_version=7 AND status='in_progress'")
results.append(("PASS", "retire v7: unsubmitted v7 session superseded"))
refused("start interview on retired v7", "INSERT INTO interviews (applicant_id, template_version) VALUES (1, 7)")
refused("reopen a superseded interview", "UPDATE interviews SET status='in_progress' WHERE id=%s", (r,))
refused("un-retire a version", "UPDATE template_versions SET status='published', retired_at=NULL WHERE version=7")

ok("audit row", "INSERT INTO audit_log (actor_id, action, interview_id, request_id) VALUES (2, 'view_referral', %s, 'req-2')", (iid,))
refused("edit audit log", "UPDATE audit_log SET action='x'")

# cleanup: old draft goes, answers cascade, decided stays
d = conn.execute("INSERT INTO interviews (applicant_id, template_version, last_activity_at) VALUES (1, 8, now() - interval '31 days') RETURNING id").fetchone()[0]
conn.execute("INSERT INTO answers VALUES (%s, 'heart', 'yes_no', 'false')", (d,))
n = conn.execute("DELETE FROM interviews WHERE status <> 'decided' AND last_activity_at < now() - interval '30 days'").rowcount
left = conn.execute("SELECT count(*) FROM answers WHERE interview_id=%s", (d,)).fetchone()[0]
results.append(("PASS" if n == 1 and left == 0 else "FAIL", f"cleanup deleted {n} stale draft, its answers left: {left}"))

for s, msg in results:
    print(f"{s}  {msg}")
print(f"\n{sum(s == 'PASS' for s, _ in results)}/{len(results)} passed")
