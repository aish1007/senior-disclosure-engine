from app import create_app


def test_health():
    client = create_app().test_client()
    res = client.get("/health")
    assert res.status_code == 200
    assert res.get_json()["status"] == "ok"


def test_database_tables_can_be_read():
    client = create_app().test_client()
    res = client.get("/database/tables")
    assert res.status_code == 200
    assert {"template_versions", "interviews", "answers", "decisions", "referrals", "audit_log", "users"} <= set(res.get_json()["tables"])


def test_starting_twice_publishes_the_template_once():
    create_app()
    client = create_app().test_client()
    res = client.post("/api/v1/interviews", headers={"X-User-Id": "1"})
    assert res.get_json()["template_version"] == 1
