"""FastAPI app Communication Gateway.

Uruchomienie lokalne:
    uvicorn main:app --reload --port 8000

Endpointy `/tasks/...` i `/locks/...` są tymczasowe - pozwalają przeklikać
kolejkę bez działającej Crew. W Kroku 4 Manager Agent będzie wołał
`queue_manager` bezpośrednio z Pythona i te trasy znikną.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Body, FastAPI, HTTPException, Query, status

from app import __version__, queue_manager
from app.channels import obsidian, telegram
from app.config import Settings, settings_from_env
from app.db import Database
from app.deps import AppSettings, DbConn
from app.models import FileLock, Health, TaskStatus, VaultTask


def create_app(settings: Settings | None = None) -> FastAPI:
    """Fabryka aplikacji. Testy wstrzykują własne ustawienia i własną bazę."""
    resolved = settings or settings_from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        database = Database(resolved.db_path)
        database.setup()
        app.state.database = database
        app.state.settings = resolved
        try:
            yield
        finally:
            database.close()

    app = FastAPI(
        title="PMS Communication Gateway",
        version=__version__,
        summary="Normalizuje i kolejkuje zadania z Obsidiana i Telegrama",
        lifespan=lifespan,
    )

    app.include_router(obsidian.router)
    app.include_router(telegram.router)

    # ----------------------------------------------------------------------
    # zdrowie
    # ----------------------------------------------------------------------

    @app.get("/health", response_model=Health, tags=["health"])
    def health(conn: DbConn, settings: AppSettings) -> Health:
        return Health(
            status="ok",
            release=settings.release,
            pending=queue_manager.count_by_status(conn, TaskStatus.PENDING),
            locks=queue_manager.count_locks(conn),
        )

    # ----------------------------------------------------------------------
    # kolejka (tymczasowe, do ręcznych testów)
    # ----------------------------------------------------------------------

    # Obie trasy muszą być zarejestrowane przed /tasks/{task_id}, inaczej
    # "pending" trafiłoby w trasę z parametrem int i poległo na walidacji.

    @app.post("/tasks/pending/next", response_model=VaultTask | None, tags=["tasks"])
    def claim_next_task(conn: DbConn) -> VaultTask | None:
        """Pobiera najstarsze oczekujące zadanie i przestawia je na in_progress."""
        return queue_manager.next_pending(conn)

    @app.get("/tasks/pending/next", response_model=VaultTask | None, tags=["tasks"])
    def claim_next_task_via_get(conn: DbConn) -> VaultTask | None:
        """To samo co POST, dla zgodności z curl-em z `docs/README.md`.

        Zmienia stan mimo GET-a, więc nie nadaje się do niczego poza ręcznym
        testowaniem - i tak znika w Kroku 4 razem z resztą obwodnicy.
        """
        return queue_manager.next_pending(conn)

    @app.get("/tasks", response_model=list[VaultTask], tags=["tasks"])
    def list_tasks(
        conn: DbConn,
        task_status: Annotated[TaskStatus | None, Query(alias="status")] = None,
        limit: Annotated[int, Query(ge=1, le=200)] = 50,
        offset: Annotated[int, Query(ge=0)] = 0,
    ) -> list[VaultTask]:
        return queue_manager.list_tasks(conn, status=task_status, limit=limit, offset=offset)

    @app.get("/tasks/{task_id}", response_model=VaultTask, tags=["tasks"])
    def get_task(task_id: int, conn: DbConn) -> VaultTask:
        task = queue_manager.get_task(conn, task_id)
        if task is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "nie ma takiego zadania")
        return task

    @app.post("/tasks/{task_id}/status/{new_status}", response_model=VaultTask, tags=["tasks"])
    def set_task_status(
        task_id: int,
        new_status: TaskStatus,
        conn: DbConn,
        result: Annotated[str | None, Body(embed=True)] = None,
        error: Annotated[str | None, Body(embed=True)] = None,
    ) -> VaultTask:
        task = queue_manager.set_status(conn, task_id, new_status, result=result, error=error)
        if task is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "nie ma takiego zadania")
        return task

    # ----------------------------------------------------------------------
    # locki (tymczasowe, do ręcznych testów)
    # ----------------------------------------------------------------------

    @app.get("/locks", response_model=list[FileLock], tags=["locks"])
    def list_locks(conn: DbConn) -> list[FileLock]:
        return queue_manager.list_locks(conn)

    @app.post(
        "/locks",
        response_model=FileLock,
        status_code=status.HTTP_201_CREATED,
        tags=["locks"],
    )
    def acquire_lock(
        conn: DbConn,
        path: Annotated[str, Body(embed=True)],
        task_id: Annotated[int, Body(embed=True)],
    ) -> FileLock:
        if queue_manager.get_task(conn, task_id) is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "nie ma takiego zadania")
        if not queue_manager.acquire_lock(conn, path, task_id):
            existing = queue_manager.get_lock(conn, path)
            owner = existing.task_id if existing else "?"
            raise HTTPException(
                status.HTTP_409_CONFLICT, f"plik jest zablokowany przez zadanie {owner}"
            )
        lock = queue_manager.get_lock(conn, path)
        assert lock is not None  # noqa: S101 - właśnie go założyliśmy
        return lock

    @app.delete("/locks", status_code=status.HTTP_204_NO_CONTENT, tags=["locks"])
    def release_lock(
        conn: DbConn,
        path: Annotated[str, Body(embed=True)],
        task_id: Annotated[int, Body(embed=True)],
    ) -> None:
        if not queue_manager.release_lock(conn, path, task_id):
            raise HTTPException(
                status.HTTP_404_NOT_FOUND, "to zadanie nie trzyma locka na tej ścieżce"
            )

    return app


app = create_app()


def serve() -> None:
    """Wejście dla systemd - cała konfiguracja idzie ze zmiennych środowiskowych."""
    import uvicorn

    settings = settings_from_env()
    uvicorn.run(app, host=settings.host, port=settings.port)


if __name__ == "__main__":
    serve()
