"""A plain-text table of the open tickets, for pasting into a chat or an email."""

from tabulate import tabulate

from backend.models import Status, Ticket


def open_tickets_table(tickets: list[Ticket]) -> str:
    rows = [[t.id, t.priority.value, t.title] for t in tickets if t.status is Status.open]
    return tabulate(rows, headers=["ID", "Priority", "Title"])
