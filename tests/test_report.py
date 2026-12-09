"""The open-tickets report: a table a person can read."""

from backend import report, services
from backend.models import TicketCreate
from backend.repository import TicketRepository


def test_the_report_lists_an_open_ticket(tmp_path):
    repo = TicketRepository(tmp_path / "report.db")
    services.open_ticket(repo, TicketCreate(title="VPN is down", requester="Ada"))
    assert "VPN is down" in report.open_tickets_table(services.list_tickets(repo))
