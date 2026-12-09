"""Eval tests: the labelled tickets are well-formed, and the scoring adds up."""

from backend.llm import FakeProvider
from backend.models import Category, Priority
from evals import run_eval


def test_the_eval_set_is_well_formed():
    tickets = run_eval.load_tickets()
    assert len(tickets) == 40
    assert [t["id"] for t in tickets] == list(range(1, 41))
    for ticket in tickets:
        Priority(ticket["expected_priority"])  # raises if a label is misspelt
        Category(ticket["expected_category"])
        assert ticket["ambiguous"] == bool(ticket["note"])  # every ambiguous ticket says why


def test_some_tickets_are_marked_ambiguous_but_most_are_not():
    ambiguous = sum(t["ambiguous"] for t in run_eval.load_tickets())
    assert 5 <= ambiguous <= 15


def test_a_ticket_is_scored_against_its_label():
    ticket = {"id": 1, "title": "Cannot log in", "description": "My password expired and I am locked out",
              "expected_priority": "high", "expected_category": "access", "ambiguous": False}  # fmt: skip
    row = run_eval.score_ticket(FakeProvider(), ticket)
    assert row["both_correct"] is True
    assert row["cost_usd"] == 0


def test_a_failed_call_counts_as_a_wrong_answer_and_is_recorded():
    ticket = {"id": 1, "title": "Printer [fake:nonsense]", "description": "",
              "expected_priority": "low", "expected_category": "hardware", "ambiguous": False}  # fmt: skip
    row = run_eval.score_ticket(FakeProvider(), ticket)
    assert row["both_correct"] is False
    assert row["error"].startswith("BadReplyError")


def test_the_summary_is_plain_arithmetic():
    rows = [
        {"priority_correct": True, "category_correct": True, "both_correct": True, "ambiguous": False,
         "cost_usd": 0.002, "seconds": 1.0, "error": ""},
        {"priority_correct": True, "category_correct": False, "both_correct": False, "ambiguous": True,
         "cost_usd": 0.004, "seconds": 3.0, "error": ""},
    ]  # fmt: skip
    summary = run_eval.summarise(rows)
    assert summary["priority"] == 1.0
    assert summary["both"] == 0.5
    assert (summary["both_clear"], summary["both_ambiguous"]) == (1.0, 0.0)
    assert summary["cost_per_ticket"] == 0.003
    assert summary["seconds_per_ticket"] == 2.0
