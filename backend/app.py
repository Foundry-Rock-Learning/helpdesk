"""The HTTP layer: turns web requests into calls to services.py, and results into JSON."""

import logging
import secrets
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from backend import llm, services
from backend.config import SEED_FILE, Settings
from backend.models import Status, Summary, Ticket, TicketCreate
from backend.repository import TicketRepository


def create_app(settings: Settings, provider: llm.Provider | None = None) -> FastAPI:
    logging.basicConfig(level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    repo = TicketRepository(settings.database_path)
    if repo.count() == 0:  # first run on this machine: load the sample tickets
        services.reseed(repo, SEED_FILE)

    # Who suggests a priority and category: the fake rules, or a real model. Tests pass their own.
    provider = provider or llm.make_provider(settings)

    app = FastAPI(title="Helpdesk API", version="2.0.0")
    # Browsers block a page on one address from calling an API on another,
    # unless the API names that page's address as allowed. That list is config.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.frontend_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )

    def require_admin(x_api_key: Annotated[str, Header()] = "") -> None:
        # compare_digest takes the same time whether or not the key is close to right.
        if not secrets.compare_digest(x_api_key.encode(), settings.admin_api_key.encode()):
            raise HTTPException(status_code=401, detail="Missing or wrong X-API-Key header")

    @app.get("/health")
    def health() -> dict:
        return {
            "status": "ok",
            "env": settings.app_env,
            "llm_provider": provider.name,
            "triage_model": provider.model,
        }

    @app.get("/api/tickets")
    def list_tickets(status: Status | None = None) -> list[Ticket]:
        return services.list_tickets(repo, status)

    @app.post("/api/tickets", status_code=201)
    def open_ticket(data: TicketCreate) -> Ticket:
        return services.open_ticket(repo, data, provider=provider)

    @app.post("/api/tickets/{ticket_id}/close")
    def close_ticket(ticket_id: int) -> Ticket:
        try:
            return services.close_ticket(repo, ticket_id)
        except services.TicketNotFound as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        except services.TicketAlreadyClosed as error:
            raise HTTPException(status_code=409, detail=str(error)) from error

    @app.post("/api/tickets/{ticket_id}/triage")
    def triage_ticket(ticket_id: int) -> Ticket:
        try:
            return services.triage_ticket(repo, provider, ticket_id)
        except services.TicketNotFound as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        except llm.LLMError as error:
            # 502 Bad Gateway: we are fine, but a service we depend on let us down.
            raise HTTPException(status_code=502, detail=str(error)) from error

    @app.get("/api/summary")
    def summary() -> Summary:
        return services.summarise(repo)

    @app.post("/api/admin/reseed", dependencies=[Depends(require_admin)])
    def reseed() -> dict:
        return {"loaded": services.reseed(repo, SEED_FILE)}

    return app
