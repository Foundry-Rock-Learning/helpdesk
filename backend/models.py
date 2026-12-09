"""The shapes of data crossing a boundary: what comes in and what goes out.

That includes the boundary with the model: Suggestion is what a model's reply
must look like before the rest of the app will touch it.
"""

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


class Priority(str, Enum):
    low = "low"
    medium = "medium"
    high = "high"


class Category(str, Enum):
    access = "access"
    hardware = "hardware"
    software = "software"
    network = "network"
    security = "security"
    other = "other"


class Status(str, Enum):
    open = "open"
    closed = "closed"


class Suggestion(BaseModel):
    """What the model suggests for a ticket. A person still decides."""

    priority: Priority
    category: Category
    summary: str = Field(min_length=1, max_length=200)


class TicketCreate(BaseModel):
    """What a caller must send to open a ticket."""

    title: str = Field(min_length=3, max_length=120)
    requester: str = Field(min_length=1, max_length=60)
    description: str = Field(default="", max_length=2000)
    priority: Priority = Priority.medium


class Ticket(TicketCreate):
    """A stored ticket, as the API returns it."""

    id: int
    status: Status
    created_at: datetime
    overdue: bool = False
    suggestion: Suggestion | None = None  # None: not triaged yet, or the model call failed
    suggested_by: str | None = None  # which model made the suggestion


class Summary(BaseModel):
    open: int
    closed: int
    overdue: int
