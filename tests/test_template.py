"""What CI runs on every template change: the validator, then the golden test applicants."""
import copy
import json
from datetime import date

import pytest

from app.engine import decide, validate_answer, validate_template
from tests.conftest import ROOT, load_template

TEMPLATE = load_template()
CASES = json.loads((ROOT / "templates" / "cases.json").read_text())


def test_the_shipped_template_is_sound():
    assert validate_template(TEMPLATE) == []


@pytest.mark.parametrize("case", CASES["cases"], ids=lambda c: c["name"])
def test_golden_applicants(case):
    as_of = date.fromisoformat(CASES["as_of"])
    answers = {**CASES["base_answers"], **case["answers"]}
    questions = {q["id"]: q for q in TEMPLATE["questions"]}
    for question_id, value in answers.items():  # the cases themselves must be answers the app would accept
        validate_answer(questions[question_id], value, as_of)
    decision = decide(TEMPLATE, answers, as_of)
    results = {r["rule_id"]: r["result"] for r in decision.rule_results}
    assert decision.outcome == case["outcome"]
    assert {k: results[k] for k in case["results"]} == case["results"]


def broken(change) -> list[str]:
    content = copy.deepcopy(TEMPLATE)
    change(content)
    return validate_template(content)


def rule(content, rule_id):
    return next(r for r in content["rules"] if r["id"] == rule_id)


def question(content, question_id):
    return next(q for q in content["questions"] if q["id"] == question_id)


@pytest.mark.parametrize("name, change, message", [
    ("typo in a rule's question", lambda c: rule(c, "R4")["when"]["all"][1].update(q="tobaco_use"), "'tobaco_use' is not a question"),
    ("wrong value type", lambda c: rule(c, "R4")["when"]["all"][0].update(eq="yes"), "doesn't fit 'heart'"),
    ("option that doesn't exist", lambda c: rule(c, "R5")["when"].update(any_of=["astronaut"]), "doesn't fit 'occupation'"),
    ("follow-up points at a later question", lambda c: question(c, "tobacco_freq").update(show_if={"q": "heart", "eq": True}), "not an earlier one"),
    ("duplicate question id", lambda c: c["questions"].append(dict(question(c, "dob"))), "duplicate id"),
    ("unknown check", lambda c: rule(c, "R1").update(when={"q": "dob", "older_than": 60}), "exactly one check"),
    ("knockout on a REFER rule", lambda c: rule(c, "R5").update(knockout=True), "only DECLINE rules can be knockouts"),
    ("unknown outcome", lambda c: rule(c, "R5").update(outcome="MAYBE"), "outcome must be one of"),
    ("duplicate reason code", lambda c: rule(c, "R6").update(code="HAZARDOUS_OCCUPATION"), "unique reason code"),
    ("select without options", lambda c: question(c, "occupation").pop("options"), "options"),
    ("unexpected key", lambda c: question(c, "dob").update(label="DOB"), "unknown key 'label'"),
    ("missing question text", lambda c: question(c, "dob").update(text=" "), "needs text"),
    ("age range on a yes/no", lambda c: rule(c, "R1").update(when={"q": "heart", "age_between": [18, 60]}), "doesn't fit 'heart'"),
])
def test_the_validator_catches_unsafe_templates(name, change, message):
    errors = broken(change)
    assert any(message in e for e in errors), errors


def test_the_validator_rejects_the_wrong_shape():
    assert validate_template({"questions": []}) != []
    assert validate_template({"questions": [], "rules": []}) != []
    assert validate_template([]) != []


@pytest.mark.parametrize("change, message", [
    (lambda c: c["questions"].append("not a question"), "needs a string id"),
    (lambda c: c["rules"].append({"code": "X"}), "needs a string id"),
    (lambda c: question(c, "anything_else").update(required="no"), "'required' must be true or false"),
    (lambda c: question(c, "dob").update(options=["a"]), "only select questions have options"),
    (lambda c: rule(c, "R4").update(when={"all": [], "any": []}), "needs a non-empty list"),
    (lambda c: rule(c, "R1").update(when={"not": {"q": "dob", "eq": True}, "q": "dob"}), "can't be combined"),
    (lambda c: rule(c, "R1").update(when="dob is old"), "non-empty object"),
    (lambda c: rule(c, "R1").update(reason=""), "needs a reason"),
    (lambda c: rule(c, "R2").update(id="R1"), "duplicate id"),
])
def test_the_validator_catches_more_shapes(change, message):
    errors = broken(change)
    assert any(message in e for e in errors), errors


def test_an_unsafe_template_stops_the_app_from_starting(app):
    from app.db import get_db
    from app.templates import TemplateError, publish

    unsafe = copy.deepcopy(TEMPLATE)
    unsafe["rules"][3]["when"]["all"][1]["q"] = "tobaco_use"
    with app.app_context(), pytest.raises(TemplateError, match="tobaco_use"):
        publish(get_db(), unsafe, "test")


def test_the_editor_schema_matches_the_engine():
    # The schema is only editor help; this keeps it from drifting away from what validate_template() accepts.
    from app.engine import ANSWER_TYPES, CHECKS, OUTCOMES, QUESTION_KEYS, RULE_KEYS
    d = json.loads((ROOT / "templates" / "disclosure.schema.json").read_text())["definitions"]
    assert set(d["question"]["properties"]["type"]["enum"]) == ANSWER_TYPES
    assert tuple(d["rule"]["properties"]["outcome"]["enum"]) == OUTCOMES
    assert set(d["question"]["properties"]) == QUESTION_KEYS
    assert set(d["rule"]["properties"]) == RULE_KEYS
    leaves = [set(branch["properties"]) - {"q"} for branch in d["condition"]["oneOf"]]
    assert {k for leaf in leaves for k in leaf} - {"all", "any", "not"} == set(CHECKS)


def test_the_example_in_the_docs_is_valid():
    doc = (ROOT / "docs" / "templates.md").read_text()
    example = json.loads(doc.split("```json", 1)[1].split("```", 1)[0])
    assert validate_template(example) == []
