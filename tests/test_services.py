"""Unit tests: business rules only. No web server and no real clock."""

from datetime import datetime, timedelta, timezone

import pytest

from backend import services
from backend.models import Priority, Status, TicketCreate
from backend.repository import TicketRepository

NOW = datetime(2026, 1, 15, 12, 0, tzinfo=timezone.utc)


def test_high_priority_ticket_is_overdue_after_four_hours():
    created = NOW - timedelta(hours=5)
    assert services.is_overdue(Priority.high, Status.open, created, NOW) is True


def test_low_priority_ticket_is_not_overdue_after_five_hours():
    created = NOW - timedelta(hours=5)
    assert services.is_overdue(Priority.low, Status.open, created, NOW) is False


def test_closed_ticket_is_never_overdue():
    created = NOW - timedelta(days=30)
    assert services.is_overdue(Priority.high, Status.closed, created, NOW) is False


def test_closing_a_ticket_twice_is_refused(tmp_path):
    repo = TicketRepository(tmp_path / "rules.db")
    ticket = services.open_ticket(repo, TicketCreate(title="Broken headset", requester="Rui"), NOW)

    assert services.close_ticket(repo, ticket.id, NOW).status is Status.closed
    with pytest.raises(services.TicketAlreadyClosed):
        services.close_ticket(repo, ticket.id, NOW)


def test_closing_a_missing_ticket_is_refused(tmp_path):
    repo = TicketRepository(tmp_path / "rules.db")
    with pytest.raises(services.TicketNotFound):
        services.close_ticket(repo, 999, NOW)
