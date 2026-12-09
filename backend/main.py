"""Entry point for the web server: builds the app from this machine's settings.

Kept separate from app.py so tests can build an app with their own settings
without needing a .env file.
"""

from backend.app import create_app
from backend.config import load_settings

app = create_app(load_settings())
