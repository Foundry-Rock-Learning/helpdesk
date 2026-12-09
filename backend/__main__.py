"""Lets you start the API with:  python -m backend

"-m" means "run this package as a program"; Python then runs this file.
The port comes from settings, so changing APP_PORT in .env really moves the server.
"""

import uvicorn

from backend.config import load_settings

if __name__ == "__main__":
    settings = load_settings()
    uvicorn.run(
        "backend.main:app",
        host="127.0.0.1",
        port=settings.port,
        reload=settings.app_env == "dev",  # restart on code changes, on a developer machine only
    )
