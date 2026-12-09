"""Business rules. No HTTP and no SQL in this file, which is what makes it easy to test."""

import json
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path

from backend import triage
from backend.llm import LLMError, Provider
from backend.models import Priority, Status, Suggestion, Summary, Ticket, TicketCreate
from backend.repository import TicketRepository

logger = logging.getLogger(__name__)

# Service-level agreement: how many hours a ticket may stay open, by priority.
SLA_HOURS = {Priority.high: 4, Priority.medium: 24, Priority.low: 72}


class TicketNotFound(Exception):
    pass


class TicketAlreadyClosed(Exception):
    pass


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def is_overdue(priority: Priority, status: Status, created_at: datetime, now: datetime) -> bool:
    if status is Status.closed:
        return False
    return now - created_at > timedelta(hours=SLA_HOURS[priority])


def _to_ticket(row: dict, now: datetime) -> Ticket:
    ticket = Ticket(**row)
    if row.get("ai_priority"):  # the suggestion is stored as three plain columns
        ticket.suggestion = Suggestion(
            priority=row["ai_priority"], category=row["ai_category"], summary=row["ai_summary"]
        )
        ticket.suggested_by = row["ai_model"]
    ticket.overdue = is_overdue(ticket.priority, ticket.status, ticket.created_at, now)
    return ticket


def list_tickets(
    repo: TicketRepository, status: Status | None = None, now: datetime | None = None
) -> list[Ticket]:
    now = now or utc_now()
    return [_to_ticket(row, now) for row in repo.list(status.value if status else None)]


def _store_suggestion(repo: TicketRepository, provider: Provider, row: dict) -> dict:
    result = triage.suggest(provider, row["title"], row["description"])
    suggestion = result.suggestion
    return repo.set_suggestion(
        row["id"],
        suggestion.priority.value,
        suggestion.category.value,
        suggestion.summary,
        result.reply.model,
    )


def open_ticket(
    repo: TicketRepository, data: TicketCreate, now: datetime | None = None, provider: Provider | None = None
) -> Ticket:
    now = now or utc_now()
    row = repo.add(
        data.title.strip(),
        data.requester.strip(),
        data.priority.value,
        now,
        description=data.description.strip(),
    )
    logger.info("Opened ticket %s (%s priority) for %s", row["id"], row["priority"], row["requester"])
    if provider is not None:
        # The ticket is already saved. A model that is slow, down or talking nonsense
        # must never stop someone reporting a problem: we log it and carry on.
        try:
            row = _store_suggestion(repo, provider, row)
        except LLMError as error:
            logger.warning("Ticket %s has no AI suggestion: %s", row["id"], error)
    return _to_ticket(row, now)


def triage_ticket(
    repo: TicketRepository, provider: Provider, ticket_id: int, now: datetime | None = None
) -> Ticket:
    """Ask the model again about an existing ticket. Unlike open_ticket, this lets LLMError out."""
    existing = repo.get(ticket_id)
    if existing is None:
        raise TicketNotFound(f"Ticket {ticket_id} does not exist")
    return _to_ticket(_store_suggestion(repo, provider, existing), now or utc_now())


def close_ticket(repo: TicketRepository, ticket_id: int, now: datetime | None = None) -> Ticket:
    existing = repo.get(ticket_id)
    if existing is None:
        raise TicketNotFound(f"Ticket {ticket_id} does not exist")
    if existing["status"] == Status.closed.value:
        raise TicketAlreadyClosed(f"Ticket {ticket_id} is already closed")
    row = repo.set_status(ticket_id, Status.closed.value)
    logger.info("Closed ticket %s", ticket_id)
    return _to_ticket(row, now or utc_now())


def summarise(repo: TicketRepository, now: datetime | None = None) -> Summary:
    tickets = list_tickets(repo, now=now)
    return Summary(
        open=sum(t.status is Status.open for t in tickets),
        closed=sum(t.status is Status.closed for t in tickets),
        overdue=sum(t.overdue for t in tickets),
    )


def reseed(repo: TicketRepository, seed_file: Path, now: datetime | None = None) -> int:
    """Wipe the table and reload the sample tickets. Returns how many were loaded."""
    now = now or utc_now()
    seed = json.loads(seed_file.read_text(encoding="utf-8"))
    repo.clear()
    for item in seed:
        created_at = now - timedelta(hours=item["hours_ago"])
        repo.add(
            item["title"],
            item["requester"],
            item["priority"],
            created_at,
            item["status"],
            item.get("description", ""),
        )
    logger.info("Loaded %s sample tickets from %s", len(seed), seed_file.name)
    return len(seed)
