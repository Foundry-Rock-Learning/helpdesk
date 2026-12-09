"""Reset the local database to the sample tickets.

Run from the repo root:  python -m scripts.seed_db
(Running "python scripts/seed_db.py" fails with "No module named 'backend'",
because Python then looks for imports inside scripts/ instead of the repo root.)
"""

from backend import services
from backend.config import SEED_FILE, load_settings
from backend.repository import TicketRepository

if __name__ == "__main__":
    settings = load_settings()
    loaded = services.reseed(TicketRepository(settings.database_path), SEED_FILE)
    print(f"Loaded {loaded} sample tickets into {settings.database_path}")
