"""The decision engine: every rule, precedence, missing and ambiguous information, and answer checks."""
import copy
import random
from datetime import date

import pytest

from app.engine import (OUTCOMES, InvalidAnswer, MissingAnswers, Tri, applicable_questions, date_range, decide,
                        evaluate, reason_codes, validate_answer, visible_ids, _years_before)
from tests.conftest import TODAY, load_template

TEMPLATE = load_template()
BASE = {"full_name": "Sudd Example", "dob": "1991-06-15", "tobacco_use": False, "heart": False,
        "cancer": False, "hospital": False, "occupation": "office or retail"}


def run(as_of=TODAY, content=TEMPLATE, **changes):
    decision = decide(content, {**BASE, **changes}, as_of)
    return decision, {r["rule_id"]: r["result"] for r in decision.rule_results}


def test_healthy_applicant_is_approved_and_every_rule_runs():
    decision, results = run()
    assert decision.outcome == "APPROVE"
    assert list(results) == ["R1", "R2", "R3", "R4", "R5", "R6"]
    assert set(results.values()) == {"PASS"}


# --- R1 age ----------------------------------------------------------------

@pytest.mark.parametrize("dob, expected", [
    ("2008-12-11", "PASS"),     # 18 today
    ("2008-12-12", "DECLINE"),  # 17, 18 tomorrow
    ("1966-12-11", "PASS"),     # 60 today
    ("1965-12-12", "PASS"),     # 60, 61 tomorrow
    ("1965-12-11", "DECLINE"),  # 61 today
])
def test_age_boundaries_are_inclusive(dob, expected):
    assert run(dob=dob)[1]["R1"] == expected


@pytest.mark.parametrize("as_of, expected", [(date(2026, 2, 28), "DECLINE"), (date(2026, 3, 1), "PASS")])
def test_leap_day_birthday_turns_18_on_1_march(as_of, expected):
    assert run(as_of=as_of, dob="2008-02-29")[1]["R1"] == expected


# --- R2 cancer within 5 years (cutoff 2021-12-11) -----------------------------

@pytest.mark.parametrize("cancer_date, expected", [
    ({"year": 2023, "month": 5}, "DECLINE"),
    ({"year": 2022}, "DECLINE"),               # every day of 2022 is within 5 years
    ({"year": 2021, "month": 12}, "REFER"),    # 1 Dec is outside, 31 Dec is inside: can't tell
    ({"year": 2021}, "REFER"),
    ({"year": 2021, "month": 11}, "PASS"),
    ({"unknown": True}, "REFER"),
])
def test_cancer_dates_including_partial_and_unknown(cancer_date, expected):
    assert run(cancer=True, cancer_date=cancer_date)[1]["R2"] == expected


def test_no_cancer_passes_without_a_date():
    assert run(cancer=False)[1]["R2"] == "PASS"


def test_date_helpers():
    assert date_range({"year": 2024, "month": 2}) == (date(2024, 2, 1), date(2024, 2, 29))
    assert date_range("2020-05-01") == (date(2020, 5, 1), date(2020, 5, 1))
    assert date_range({"unknown": True}) == (None, None)
    assert _years_before(date(2028, 2, 29), 5) == date(2023, 2, 28)


# --- R3 hospital ---------------------------------------------------------------

@pytest.mark.parametrize("when, expected", [
    (["in hospital now"], "POSTPONE"),
    (["surgery planned"], "POSTPONE"),
    (["in hospital in the last 12 months"], "POSTPONE"),
    (["in hospital more than 12 months ago"], "PASS"),
    (["in hospital more than 12 months ago", "surgery planned"], "POSTPONE"),
])
def test_hospital(when, expected):
    assert run(hospital=True, hospital_when=when)[1]["R3"] == expected


# --- R4 tobacco + heart ---------------------------------------------------------

@pytest.mark.parametrize("changes, expected", [
    ({"tobacco_use": True, "tobacco_freq": "daily", "heart": True, "heart_conditions": ["other"]}, "REFER"),
    ({"tobacco_use": True, "tobacco_freq": "weekly", "heart": True, "heart_conditions": ["other"]}, "PASS"),
    ({"tobacco_use": True, "tobacco_freq": "daily", "heart": False}, "PASS"),
    ({"heart": True, "heart_conditions": ["other"]}, "PASS"),  # non-smoker: frequency never asked, still a clear PASS
])
def test_tobacco_and_heart(changes, expected):
    assert run(**changes)[1]["R4"] == expected


def test_a_stale_follow_up_answer_is_ignored():
    # tobacco_freq left behind from an earlier "yes" must not count once tobacco_use is "no"
    decision, results = run(tobacco_use=False, tobacco_freq="daily", heart=True, heart_conditions=["other"])
    assert results["R4"] == "PASS"
    assert "tobacco_freq" not in [d["question_id"] for d in decision.disclosures]


# --- R5 occupation, R6 free text ---------------------------------------------------

@pytest.mark.parametrize("job, expected", [
    ("office or retail", "PASS"), ("healthcare", "PASS"), ("work at heights", "REFER"),
    ("heavy machinery", "REFER"), ("explosives", "REFER"), ("offshore or mining", "REFER"),
])
def test_occupation(job, expected):
    assert run(occupation=job)[1]["R5"] == expected


def test_other_occupation_is_referred():
    assert run(occupation="other", occupation_other="Stunt performer")[1]["R5"] == "REFER"


@pytest.mark.parametrize("text, expected", [
    ("", "PASS"), ("no", "PASS"), ("None.", "PASS"), ("  N/A ", "PASS"),
    ("I get chest pains", "REFER"), ("nothing really, just a cough", "REFER"),
])
def test_free_text(text, expected):
    assert run(anything_else=text)[1]["R6"] == expected


def test_free_text_left_blank_passes():
    assert run()[1]["R6"] == "PASS"


# --- precedence and knockouts ------------------------------------------------------

def test_postpone_beats_refer_and_both_are_recorded():
    decision, results = run(hospital=True, hospital_when=["in hospital now"], tobacco_use=True,
                            tobacco_freq="daily", heart=True, heart_conditions=["other"])
    assert decision.outcome == "POSTPONE"
    assert (results["R3"], results["R4"]) == ("POSTPONE", "REFER")
    assert reason_codes(decision.rule_results) == ["HOSPITAL_NOW_PLANNED_OR_RECENT", "DAILY_TOBACCO_WITH_HEART_CONDITION"]


def test_age_knockout_ends_the_interview_and_skips_rules_not_reached():
    answers = {**BASE, "dob": "2010-01-01", "occupation": "explosives"}  # occupation answered before the fix-up
    assert [q["id"] for q in applicable_questions(TEMPLATE, answers, TODAY)] == ["full_name", "dob"]
    decision = decide(TEMPLATE, answers, TODAY)
    assert decision.outcome == "DECLINE"
    assert [r["result"] for r in decision.rule_results] == ["DECLINE"] + ["SKIPPED"] * 5
    assert [d["question_id"] for d in decision.disclosures] == ["full_name", "dob"]


def test_answers_cut_off_by_a_knockout_are_kept_for_a_corrected_date_of_birth():
    answers = {**BASE, "dob": "2010-01-01"}
    assert "occupation" in visible_ids(TEMPLATE, answers, TODAY)  # kept, not deleted
    assert "occupation" not in [q["id"] for q in applicable_questions(TEMPLATE, answers, TODAY)]


def test_cancer_knockout_still_runs_rules_already_reached():
    decision, results = run(cancer=True, cancer_date={"year": 2024, "month": 1}, occupation="explosives")
    assert decision.outcome == "DECLINE"
    assert results == {"R1": "PASS", "R2": "DECLINE", "R3": "SKIPPED", "R4": "PASS", "R5": "SKIPPED", "R6": "SKIPPED"}


# --- missing information -------------------------------------------------------------

def test_refuses_to_decide_when_a_required_answer_is_missing():
    answers = {k: v for k, v in BASE.items() if k != "occupation"}
    with pytest.raises(MissingAnswers) as e:
        decide(TEMPLATE, answers, TODAY)
    assert e.value.missing == ["occupation"]


def test_a_required_follow_up_counts_as_missing():
    with pytest.raises(MissingAnswers) as e:
        decide(TEMPLATE, {**BASE, "tobacco_use": True}, TODAY)
    assert e.value.missing == ["tobacco_freq"]


def test_a_rule_that_cannot_run_refers_and_never_approves():
    broken = copy.deepcopy(TEMPLATE)
    broken["rules"][0]["when"] = {"not": {"q": "dob", "age_between": "not a range"}}
    decision, results = run(content=broken)
    assert results["R1"] == "REFER"
    assert decision.rule_results[0]["basis"] == "error"
    assert decision.outcome == "REFER"
    assert reason_codes(decision.rule_results) == ["AGE_OUT_OF_RANGE_ERROR"]


def test_unknown_reason_code_suffix():
    decision, _ = run(cancer=True, cancer_date={"unknown": True})
    assert reason_codes(decision.rule_results) == ["CANCER_WITHIN_5_YEARS_UNKNOWN"]


# --- disclosures ---------------------------------------------------------------------

def test_disclosures_are_every_applicable_question_as_shown():
    decision, _ = run(tobacco_use=True, tobacco_freq="weekly")
    disclosed = {d["question_id"]: d for d in decision.disclosures}
    assert list(disclosed) == ["full_name", "dob", "tobacco_use", "tobacco_freq", "heart", "cancer",
                               "hospital", "occupation", "anything_else"]
    assert disclosed["tobacco_freq"] == {"question_id": "tobacco_freq", "text_shown": "How often?",
                                         "answer_type": "single_select", "value": "weekly",
                                         "options_shown": ["occasionally", "weekly", "daily"]}
    assert disclosed["anything_else"]["value"] is None  # optional, shown, left blank


# --- three-valued logic ---------------------------------------------------------------

def test_three_valued_combinators():
    yes, no, unknown = {"q": "a", "eq": True}, {"q": "a", "eq": False}, {"q": "missing", "eq": True}
    answers = {"a": True}
    assert evaluate({"all": [yes, unknown]}, answers, TODAY) is Tri.UNKNOWN
    assert evaluate({"all": [no, unknown]}, answers, TODAY) is Tri.NO
    assert evaluate({"any": [yes, unknown]}, answers, TODAY) is Tri.YES
    assert evaluate({"any": [no, unknown]}, answers, TODAY) is Tri.UNKNOWN
    assert evaluate({"any": [no, no]}, answers, TODAY) is Tri.NO
    assert evaluate({"not": unknown}, answers, TODAY) is Tri.UNKNOWN
    assert evaluate({"not": yes}, answers, TODAY) is Tri.NO


# --- the safety property, on random applicants ------------------------------------------

def _random_answers(rng: random.Random) -> dict:
    answers = {}
    for q in TEMPLATE["questions"]:
        if rng.random() < 0.08:
            continue  # sometimes missing
        kind = q["type"]
        if kind == "yes_no":
            answers[q["id"]] = rng.random() < 0.5
        elif kind == "single_select":
            answers[q["id"]] = rng.choice(q["options"])
        elif kind == "multi_select":
            answers[q["id"]] = rng.sample(q["options"], rng.randint(1, len(q["options"])))
        elif kind == "date":
            answers[q["id"]] = date(rng.randint(1950, 2015), rng.randint(1, 12), rng.randint(1, 28)).isoformat()
        elif kind == "partial_date":
            answers[q["id"]] = rng.choice([{"unknown": True}, {"year": rng.randint(2010, 2026)},
                                           {"year": rng.randint(2010, 2025), "month": rng.randint(1, 12)}])
        else:
            answers[q["id"]] = rng.choice(["", "none", "n/a", "chest pain", "Ok", "Sudd Example"])
    return answers


def test_random_applicants_never_get_an_unsafe_approve():
    rng, decided = random.Random(2026), 0
    for _ in range(4000):
        try:
            decision = decide(TEMPLATE, _random_answers(rng), TODAY)
        except MissingAnswers:
            continue
        decided += 1
        results = [r["result"] for r in decision.rule_results]
        assert [r["rule_id"] for r in decision.rule_results] == [r["id"] for r in TEMPLATE["rules"]]
        assert decision.outcome == next((o for o in OUTCOMES if o in results), "APPROVE")
        if any(r["basis"] in ("unknown", "error") for r in decision.rule_results):
            assert decision.outcome != "APPROVE"
        if decision.outcome == "APPROVE":
            assert set(results) == {"PASS"}
        if "SKIPPED" in results:
            assert decision.outcome == "DECLINE"
    assert decided > 1000


# --- answer validation -------------------------------------------------------------------

Q = {q["id"]: q for q in TEMPLATE["questions"]}


@pytest.mark.parametrize("question, value", [
    ("tobacco_use", True), ("tobacco_freq", "daily"), ("heart_conditions", ["arrhythmia", "other"]),
    ("dob", "1991-06-15"), ("cancer_date", {"year": 2020}), ("cancer_date", {"year": 2026, "month": 12}),
    ("cancer_date", {"unknown": True}), ("anything_else", ""), ("full_name", "Sudd Example"),
])
def test_valid_answers(question, value):
    validate_answer(Q[question], value, TODAY)


@pytest.mark.parametrize("question, value", [
    ("tobacco_use", 1), ("tobacco_use", "yes"), ("tobacco_freq", "hourly"),
    ("heart_conditions", []), ("heart_conditions", ["other", "other"]), ("heart_conditions", "other"),
    ("dob", "2026-12-12"), ("dob", "1891-01-01"), ("dob", "2020-W01-1"), ("dob", "2026-02-30"), ("dob", 19910615),
    ("cancer_date", {"year": 2027}), ("cancer_date", {"year": 2026, "month": 13}), ("cancer_date", {"year": "2020"}),
    ("cancer_date", {"unknown": False}), ("cancer_date", {"year": 2020, "day": 1}),
    ("full_name", "   "), ("anything_else", "x" * 2001), ("anything_else", None),
])
def test_invalid_answers(question, value):
    with pytest.raises(InvalidAnswer):
        validate_answer(Q[question], value, TODAY)


@pytest.mark.parametrize("value, ok", [(3, True), (2.5, True), (True, False), (float("nan"), False), ("3", False)])
def test_numeric_answers(value, ok):
    question = {"id": "n", "type": "numeric", "text": "How many?"}
    if ok:
        validate_answer(question, value, TODAY)
    else:
        with pytest.raises(InvalidAnswer):
            validate_answer(question, value, TODAY)
