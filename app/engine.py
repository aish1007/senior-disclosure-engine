"""The decision engine: which questions apply, what the decision is, and whether a template is sound.

Everything here is pure: no database, no clock, no I/O. Callers pass the template content, the
answers and the as-of date, so every decision can be tested exhaustively and replayed later from
exactly what was recorded.
"""
from __future__ import annotations

import calendar
import math
import re
from dataclasses import dataclass
from datetime import date
from enum import Enum

ENGINE_VERSION = "1.0.0"  # bump whenever decide() could return something different for the same inputs

ANSWER_TYPES = {"yes_no", "single_select", "multi_select", "date", "partial_date", "numeric", "free_text"}
OUTCOMES = ("DECLINE", "POSTPONE", "REFER")  # strictest first; APPROVE only when every rule is PASS
MAX_TEXT = 2000
EARLIEST_YEAR = 1900


class Tri(Enum):
    """A check's answer: yes, no, or can't tell from what was disclosed."""

    YES = "yes"
    NO = "no"
    UNKNOWN = "unknown"


class InvalidAnswer(ValueError):
    pass


class MissingAnswers(Exception):
    def __init__(self, missing: list[str]):
        super().__init__(f"missing answers: {missing}")
        self.missing = missing


@dataclass(frozen=True)
class Decision:
    outcome: str
    rule_results: list[dict]  # one per rule of the template, in template order
    disclosures: list[dict]   # every question that applied, as shown, with its answer (None if optional and blank)


# ---------------------------------------------------------------------------
# Checks: each takes a present answer and returns YES or NO (or UNKNOWN for "don't know" dates).
# ---------------------------------------------------------------------------

def _eq(value, arg, as_of: date) -> Tri:
    return Tri.YES if type(value) is type(arg) and value == arg else Tri.NO


def _any_of(value, arg, as_of: date) -> Tri:
    chosen = value if isinstance(value, list) else [value]
    return Tri.YES if set(chosen) & set(arg) else Tri.NO


def _age_between(value, arg, as_of: date) -> Tri:
    born = date.fromisoformat(value)
    age = as_of.year - born.year - ((as_of.month, as_of.day) < (born.month, born.day))
    low, high = arg
    return Tri.YES if low <= age <= high else Tri.NO


def _within_years(value, arg, as_of: date) -> Tri:
    earliest, latest = date_range(value)
    if earliest is None:
        return Tri.UNKNOWN
    cutoff = _years_before(as_of, arg)
    if earliest >= cutoff:
        return Tri.YES
    if latest < cutoff:
        return Tri.NO
    return Tri.UNKNOWN  # e.g. "2021" when the cutoff falls inside 2021


def _text_beyond(value, arg, as_of: date) -> Tri:
    return Tri.NO if _normalise(value) in {_normalise(a) for a in arg} else Tri.YES


CHECKS = {
    "eq": _eq,
    "any_of": _any_of,
    "age_between": _age_between,
    "within_years": _within_years,
    "text_beyond": _text_beyond,
}


def _normalise(text: str) -> str:
    return " ".join(text.lower().split()).strip(".!")


def _years_before(day: date, years: int) -> date:
    try:
        return day.replace(year=day.year - years)
    except ValueError:  # 29 February in a year that doesn't have one
        return day.replace(year=day.year - years, day=28)


def date_range(value) -> tuple[date | None, date | None]:
    """Earliest and latest day a date answer could mean; (None, None) for "don't know"."""
    if isinstance(value, str):
        day = date.fromisoformat(value)
        return day, day
    if value.get("unknown"):
        return None, None
    year, month = value["year"], value.get("month")
    if month is None:
        return date(year, 1, 1), date(year, 12, 31)
    return date(year, month, 1), date(year, month, calendar.monthrange(year, month)[1])


# ---------------------------------------------------------------------------
# Conditions
# ---------------------------------------------------------------------------

def evaluate(condition: dict, answers: dict, as_of: date) -> Tri:
    """Three-valued: `all` is NO as soon as one part is NO, so an irrelevant follow-up can't block a PASS."""
    if "all" in condition:
        parts = [evaluate(c, answers, as_of) for c in condition["all"]]
        return Tri.NO if Tri.NO in parts else Tri.UNKNOWN if Tri.UNKNOWN in parts else Tri.YES
    if "any" in condition:
        parts = [evaluate(c, answers, as_of) for c in condition["any"]]
        return Tri.YES if Tri.YES in parts else Tri.UNKNOWN if Tri.UNKNOWN in parts else Tri.NO
    if "not" in condition:
        inner = evaluate(condition["not"], answers, as_of)
        return {Tri.YES: Tri.NO, Tri.NO: Tri.YES}.get(inner, Tri.UNKNOWN)
    check = next(k for k in CHECKS if k in condition)  # the validator guarantees exactly one
    value = answers.get(condition["q"])
    if value is None:  # not asked, or an optional question left blank
        return Tri.NO if check == "text_beyond" else Tri.UNKNOWN
    return CHECKS[check](value, condition[check], as_of)


def referenced(condition: dict) -> set[str]:
    for combiner in ("all", "any"):
        if combiner in condition:
            return set().union(*(referenced(c) for c in condition[combiner]))
    if "not" in condition:
        return referenced(condition["not"])
    return {condition["q"]}


# ---------------------------------------------------------------------------
# Which questions apply
# ---------------------------------------------------------------------------

def walk(content: dict, answers: dict, as_of: date, stop_at_knockout: bool = True) -> tuple[list[dict], int | None]:
    """The questions that apply, in order, and the index where a knockout ended the interview (or None).

    A follow-up only counts its parent's answer if the parent itself applied, so stale answers left
    behind on hidden or cut-off questions can never change what is shown or decided.
    """
    knockouts = [r["when"] for r in content["rules"] if r.get("knockout")] if stop_at_knockout else []
    shown, seen = [], {}
    for index, question in enumerate(content["questions"]):
        if "show_if" in question and not _holds(question["show_if"], seen, as_of):
            continue
        shown.append(question)
        if question["id"] in answers:
            seen[question["id"]] = answers[question["id"]]
        if any(_holds(k, seen, as_of) for k in knockouts):
            return shown, index
    return shown, None


def _holds(condition: dict, answers: dict, as_of: date) -> bool:
    try:
        return evaluate(condition, answers, as_of) is Tri.YES
    except Exception:  # a broken condition never ends the interview early; decide() refers the broken rule
        return False


def applicable_questions(content: dict, answers: dict, as_of: date) -> list[dict]:
    """The one definition of what is shown, checked on submit, and recorded as a disclosure."""
    return walk(content, answers, as_of)[0]


def visible_ids(content: dict, answers: dict, as_of: date) -> set[str]:
    """Questions whose follow-up conditions hold, ignoring knockouts.

    Answers outside this set belong to follow-ups that no longer apply and are deleted. Answers cut
    off only by a knockout are kept, so fixing a mistyped date of birth doesn't wipe the rest.
    """
    return {q["id"] for q in walk(content, answers, as_of, stop_at_knockout=False)[0]}


# ---------------------------------------------------------------------------
# Deciding
# ---------------------------------------------------------------------------

def decide(content: dict, answers: dict, as_of: date) -> Decision:
    """Run every rule and combine by precedence. Refuses to decide while a required answer is missing."""
    questions, stop = walk(content, answers, as_of)
    missing = [q["id"] for q in questions if q.get("required", True) and answers.get(q["id"]) is None]
    if missing:
        raise MissingAnswers(missing)

    given = {q["id"]: answers[q["id"]] for q in questions if q["id"] in answers}
    position = {q["id"]: i for i, q in enumerate(content["questions"])}
    results = [_run_rule(rule, given, as_of, stop, position) for rule in content["rules"]]
    outcome = next((o for o in OUTCOMES if any(r["result"] == o for r in results)), "APPROVE")
    disclosures = [_disclosure(q, given.get(q["id"])) for q in questions]
    return Decision(outcome, results, disclosures)


def _run_rule(rule: dict, given: dict, as_of: date, stop: int | None, position: dict) -> dict:
    base = {"rule_id": rule["id"], "code": rule["code"]}
    try:
        if stop is not None and any(position[q] > stop for q in referenced(rule["when"])):
            return {**base, "result": "SKIPPED", "basis": "not_reached",
                    "reason": "Not reached: the interview ended at a knockout."}
        verdict = evaluate(rule["when"], given, as_of)
    except Exception as exc:  # fail closed: a rule we can't run sends the case to a person, never to APPROVE
        return {**base, "result": "REFER", "basis": "error",
                "reason": f"The rule could not be evaluated ({type(exc).__name__})."}
    if verdict is Tri.YES:
        return {**base, "result": rule["outcome"], "basis": "met", "reason": rule["reason"]}
    if verdict is Tri.NO:
        return {**base, "result": "PASS", "basis": "not_met", "reason": None}
    return {**base, "result": "REFER", "basis": "unknown",
            "reason": f"Not enough information to check: {rule['reason']}"}


def reason_codes(rule_results: list[dict]) -> list[str]:
    """E.g. ["DAILY_TOBACCO_WITH_HEART_CONDITION", "CANCER_WITHIN_5_YEARS_UNKNOWN"]."""
    return [r["code"] if r["basis"] == "met" else f"{r['code']}_{r['basis'].upper()}"
            for r in rule_results if r["result"] in OUTCOMES]


def _disclosure(question: dict, value) -> dict:
    disclosure = {"question_id": question["id"], "text_shown": question["text"],
                  "answer_type": question["type"], "value": value}
    if "options" in question:
        disclosure["options_shown"] = question["options"]
    return disclosure


# ---------------------------------------------------------------------------
# Answers (checked on every save and again on submit)
# ---------------------------------------------------------------------------

def validate_answer(question: dict, value, as_of: date) -> None:
    """Raise InvalidAnswer unless `value` is a valid answer to `question` as of `as_of`."""
    kind, options = question["type"], question.get("options", [])
    if kind == "yes_no":
        ok = isinstance(value, bool)
    elif kind == "single_select":
        ok = isinstance(value, str) and value in options
    elif kind == "multi_select":
        ok = (isinstance(value, list) and len(value) > 0 and len(set(map(str, value))) == len(value)
              and all(isinstance(v, str) and v in options for v in value))
    elif kind == "free_text":
        ok = isinstance(value, str) and len(value) <= MAX_TEXT
        if ok and question.get("required", True) and not value.strip():
            raise InvalidAnswer("This answer can't be blank.")
    elif kind == "numeric":
        ok = isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
    elif kind == "date":
        ok = _valid_date(value, as_of)
    elif kind == "partial_date":
        ok = _valid_partial_date(value, as_of)
    else:
        ok = False
    if not ok:
        raise InvalidAnswer(f"Not a valid answer for a {kind} question.")


def _valid_date(value, as_of: date) -> bool:
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return False
    try:
        day = date.fromisoformat(value)
    except ValueError:  # e.g. 2026-02-30
        return False
    return EARLIEST_YEAR <= day.year and day <= as_of


def _valid_partial_date(value, as_of: date) -> bool:
    if not isinstance(value, dict):
        return False
    if value == {"unknown": True}:
        return True
    if not set(value) <= {"year", "month"} or type(value.get("year")) is not int:
        return False
    month = value.get("month")
    if month is not None and (type(month) is not int or not 1 <= month <= 12):
        return False
    return EARLIEST_YEAR <= value["year"] and (value["year"], month or 1) <= (as_of.year, as_of.month)


# ---------------------------------------------------------------------------
# Templates (checked in CI and again when the app publishes one)
# ---------------------------------------------------------------------------

QUESTION_KEYS = {"id", "type", "text", "options", "show_if", "required"}
RULE_KEYS = {"id", "code", "outcome", "reason", "when", "knockout"}


def validate_template(content) -> list[str]:
    """Every problem that would make the template unsafe to publish. Empty means it's sound."""
    if not isinstance(content, dict) or set(content) != {"questions", "rules"}:
        return ["The template must be an object with exactly 'questions' and 'rules'."]
    questions, rules = content["questions"], content["rules"]
    if not isinstance(questions, list) or not questions or not isinstance(rules, list) or not rules:
        return ["'questions' and 'rules' must be non-empty lists."]

    errors, known = [], {}
    for i, q in enumerate(questions):
        where = f"question {i + 1}"
        if not isinstance(q, dict) or not isinstance(q.get("id"), str) or not q["id"]:
            errors.append(f"{where}: needs a string id.")
            continue
        where = f"question '{q['id']}'"
        errors += [f"{where}: unknown key '{k}'." for k in sorted(set(q) - QUESTION_KEYS)]
        if q["id"] in known:
            errors.append(f"{where}: duplicate id.")
        if q.get("type") not in ANSWER_TYPES:
            errors.append(f"{where}: type must be one of {sorted(ANSWER_TYPES)}.")
        if not isinstance(q.get("text"), str) or not q["text"].strip():
            errors.append(f"{where}: needs text.")
        is_select = q.get("type") in ("single_select", "multi_select")
        options = q.get("options")
        if is_select and not (isinstance(options, list) and options and all(isinstance(o, str) and o for o in options)
                              and len(set(options)) == len(options)):
            errors.append(f"{where}: needs a list of unique, non-empty options.")
        if not is_select and "options" in q:
            errors.append(f"{where}: only select questions have options.")
        if "required" in q and not isinstance(q["required"], bool):
            errors.append(f"{where}: 'required' must be true or false.")
        if "show_if" in q:  # may only point at earlier questions, which also rules out loops
            errors += _check_condition(q["show_if"], known, where)
        known[q["id"]] = q

    rule_ids, codes = set(), set()
    for i, r in enumerate(rules):
        if not isinstance(r, dict) or not isinstance(r.get("id"), str) or not r["id"]:
            errors.append(f"rule {i + 1}: needs a string id.")
            continue
        where = f"rule '{r['id']}'"
        errors += [f"{where}: unknown key '{k}'." for k in sorted(set(r) - RULE_KEYS)]
        if r["id"] in rule_ids:
            errors.append(f"{where}: duplicate id.")
        if not isinstance(r.get("code"), str) or not r["code"] or r["code"] in codes:
            errors.append(f"{where}: needs a unique reason code.")
        if r.get("outcome") not in OUTCOMES:
            errors.append(f"{where}: outcome must be one of {list(OUTCOMES)}.")
        if not isinstance(r.get("reason"), str) or not r["reason"].strip():
            errors.append(f"{where}: needs a reason.")
        if "knockout" in r and (r["knockout"] is not True or r.get("outcome") != "DECLINE"):
            errors.append(f"{where}: only DECLINE rules can be knockouts (knockout: true).")
        errors += _check_condition(r.get("when"), known, where)
        rule_ids.add(r["id"])
        codes.add(r.get("code"))
    return errors


def _check_condition(condition, known: dict, where: str) -> list[str]:
    if not isinstance(condition, dict) or not condition:
        return [f"{where}: a condition must be a non-empty object."]
    for combiner in ("all", "any"):
        if combiner in condition:
            parts = condition[combiner]
            if set(condition) != {combiner} or not isinstance(parts, list) or not parts:
                return [f"{where}: '{combiner}' needs a non-empty list and nothing else."]
            return [e for p in parts for e in _check_condition(p, known, where)]
    if "not" in condition:
        if set(condition) != {"not"}:
            return [f"{where}: 'not' can't be combined with other keys."]
        return _check_condition(condition["not"], known, where)

    checks = [k for k in condition if k != "q"]
    if "q" not in condition or len(checks) != 1 or checks[0] not in CHECKS:
        return [f"{where}: a condition needs 'q' and exactly one check from {sorted(CHECKS)}."]
    question = known.get(condition["q"])
    if question is None:
        return [f"{where}: '{condition['q']}' is not a question (or not an earlier one)."]
    check, arg, kind = checks[0], condition[checks[0]], question.get("type")
    options = question.get("options", [])
    fits = {
        "eq": lambda: (kind == "yes_no" and isinstance(arg, bool)) or (kind == "single_select" and arg in options),
        "any_of": lambda: (kind in ("single_select", "multi_select") and isinstance(arg, list) and arg
                           and all(a in options for a in arg)),
        "age_between": lambda: (kind == "date" and isinstance(arg, list) and len(arg) == 2
                                and all(type(a) is int for a in arg) and arg[0] <= arg[1]),
        "within_years": lambda: kind in ("date", "partial_date") and type(arg) is int and arg > 0,
        "text_beyond": lambda: kind == "free_text" and isinstance(arg, list) and all(isinstance(a, str) for a in arg),
    }[check]()
    return [] if fits else [f"{where}: '{check}' with {arg!r} doesn't fit '{condition['q']}' ({kind})."]
