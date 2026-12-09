"""Score one or more models against the labelled tickets in evals/tickets.jsonl.

Run from the repo root:
    python -m evals.run_eval                              # the fake provider: free, offline
    python -m evals.run_eval --models haiku sonnet opus   # real models: needs a key, costs money
    python -m evals.run_eval --models haiku --limit 5     # a cheap first try

Prints accuracy, cost per ticket and seconds per ticket for each model, and writes
one row per ticket per model to evals/results/results.csv for the notebook.
"""

import argparse
import csv
import json
import sys
from pathlib import Path

from backend import llm, pricing, triage
from backend.config import load_settings

EVALS_DIR = Path(__file__).resolve().parent
TICKETS_FILE = EVALS_DIR / "tickets.jsonl"
RESULTS_FILE = EVALS_DIR / "results" / "results.csv"

COLUMNS = [
    "model", "ticket_id", "ambiguous", "expected_priority", "predicted_priority", "expected_category",
    "predicted_category", "priority_correct", "category_correct", "both_correct", "input_tokens",
    "output_tokens", "cost_usd", "seconds", "error", "prompt_version",
]  # fmt: skip


def load_tickets(path: Path = TICKETS_FILE) -> list[dict]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def score_ticket(provider: llm.Provider, ticket: dict) -> dict:
    """Send one ticket through the app's own triage code and compare with the label."""
    row = {
        "model": provider.model,
        "ticket_id": ticket["id"],
        "ambiguous": ticket["ambiguous"],
        "expected_priority": ticket["expected_priority"],
        "expected_category": ticket["expected_category"],
        "predicted_priority": "",
        "predicted_category": "",
        "input_tokens": 0,
        "output_tokens": 0,
        "cost_usd": 0.0,
        "seconds": 0.0,
        "error": "",
        "prompt_version": triage.prompt_version(),
    }
    try:
        result = triage.suggest(provider, ticket["title"], ticket["description"])
    except llm.LLMAuthError:
        raise  # a bad key fails every ticket the same way: stop instead of repeating it 40 times
    except llm.LLMError as error:
        row["error"] = f"{type(error).__name__}: {error}"  # a failed call counts as a wrong answer
    else:
        row["predicted_priority"] = result.suggestion.priority.value
        row["predicted_category"] = result.suggestion.category.value
        row["input_tokens"] = result.reply.input_tokens
        row["output_tokens"] = result.reply.output_tokens
        row["cost_usd"] = result.cost_usd
        row["seconds"] = result.reply.seconds
    row["priority_correct"] = row["predicted_priority"] == row["expected_priority"]
    row["category_correct"] = row["predicted_category"] == row["expected_category"]
    row["both_correct"] = row["priority_correct"] and row["category_correct"]
    return row


def summarise(rows: list[dict]) -> dict:
    """Turn one model's rows into the numbers in the printed table."""

    def share(subset: list[dict], column: str) -> float:
        return sum(r[column] for r in subset) / len(subset) if subset else float("nan")

    clear = [r for r in rows if not r["ambiguous"]]
    ambiguous = [r for r in rows if r["ambiguous"]]
    return {
        "tickets": len(rows),
        "priority": share(rows, "priority_correct"),
        "category": share(rows, "category_correct"),
        "both": share(rows, "both_correct"),
        "both_clear": share(clear, "both_correct"),
        "both_ambiguous": share(ambiguous, "both_correct"),
        "cost_per_ticket": sum(r["cost_usd"] for r in rows) / len(rows),
        "seconds_per_ticket": sum(r["seconds"] for r in rows) / len(rows),
        "total_cost": sum(r["cost_usd"] for r in rows),
        "errors": sum(bool(r["error"]) for r in rows),
    }


def print_table(summaries: dict[str, dict]) -> None:
    def pct(value: float) -> str:
        return "-" if value != value else f"{value:.0%}"  # value != value is only true for "not a number"

    print()
    print(f"{'model':<20} {'tickets':>7} {'priority':>9} {'category':>9} {'both':>6} {'clear':>6} "
          f"{'ambig.':>6} {'$/ticket':>10} {'s/ticket':>9} {'errors':>6}")  # fmt: skip
    for model, s in summaries.items():
        print(f"{model:<20} {s['tickets']:>7} {pct(s['priority']):>9} {pct(s['category']):>9} "
              f"{pct(s['both']):>6} {pct(s['both_clear']):>6} {pct(s['both_ambiguous']):>6} "
              f"{s['cost_per_ticket']:>10.6f} {s['seconds_per_ticket']:>9.2f} {s['errors']:>6}")  # fmt: skip
    print()
    print("priority, category = share of tickets where the model matched the label. both = matched on both.")
    print("clear, ambig. = 'both' for the tickets marked clear and the ones marked ambiguous.")
    print(f"Total cost of this run: ${sum(s['total_cost'] for s in summaries.values()):.4f}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Score models against the labelled tickets.")
    parser.add_argument("--models", nargs="+", help="short names or IDs from config/models.toml")
    parser.add_argument("--limit", type=int, help="only the first N tickets")
    parser.add_argument("--out", type=Path, default=RESULTS_FILE, help="where to write the CSV")
    args = parser.parse_args()

    settings = load_settings()
    if args.models:
        names = args.models
    else:  # no --models: whatever the app itself would use
        names = ["fake"] if settings.llm_provider == "fake" else [settings.triage_model]

    try:
        providers = [llm.provider_for_model(settings, pricing.resolve_model(name)) for name in names]
    except (ValueError, llm.LLMError) as error:
        sys.exit(f"Cannot start: {error}")

    tickets = load_tickets()[: args.limit]
    all_rows: list[dict] = []
    summaries: dict[str, dict] = {}
    for provider in providers:
        print(f"{provider.model}: ", end="", flush=True)
        rows = []
        for ticket in tickets:
            try:
                row = score_ticket(provider, ticket)
            except llm.LLMAuthError as error:
                sys.exit(f"\nStopped: {error}")
            rows.append(row)
            print("." if row["both_correct"] else ("E" if row["error"] else "x"), end="", flush=True)
        print()
        all_rows += rows
        summaries[provider.model] = summarise(rows)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(all_rows)

    print_table(summaries)
    print(f"Rows written to {args.out}")


if __name__ == "__main__":
    main()
