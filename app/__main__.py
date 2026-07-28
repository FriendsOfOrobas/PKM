"""`python -m app` / `pkm` entry point."""

from __future__ import annotations

import uvicorn

from app.config import settings_from_env


def main() -> None:
    settings = settings_from_env()
    uvicorn.run("app.main:app", host=settings.host, port=settings.port)


if __name__ == "__main__":
    main()
