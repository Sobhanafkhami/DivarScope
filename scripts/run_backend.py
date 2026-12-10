"""Development runner for the DivarScope FastAPI backend."""

from __future__ import annotations

import uvicorn

from backend.app.core.config import get_settings


def main() -> None:
    settings = get_settings()
    uvicorn.run(
        "backend.app.main:app",
        host=settings.API_HOST,
        port=settings.API_PORT,
        reload=(settings.APP_ENV == "development"),
    )


if __name__ == "__main__":
    main()
