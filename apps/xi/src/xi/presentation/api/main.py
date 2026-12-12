import asyncio
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from filelock import FileLock, Timeout
from starlette.middleware.trustedhost import TrustedHostMiddleware

from ...application.exceptions import NotFoundError
from ...composition import AppContainer, Settings
from ...domain.exceptions import ConflictError
from .routes.environments import environment_routes
from .routes.history import history_routes
from .routes.model_profiles import model_profile_routes
from .routes.publication import publication_routes
from .routes.run import run_routes
from .routes.sessions import session_routes


def create_app(
    container: AppContainer | None = None, *, start_worker: bool = True
) -> FastAPI:
    if container is None:
        container = AppContainer(Settings.from_environment())
    components = container

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncGenerator[None]:
        data = components.settings.data
        data.mkdir(mode=0o700, parents=True, exist_ok=True)
        lock = FileLock(
            data / "server.lock", timeout=0, mode=0o600, fallback_to_soft=False
        )
        try:
            lock.acquire()
        except Timeout as error:
            raise RuntimeError(
                f"Another xi API process already owns {data}."
            ) from error
        try:
            await components.database.initialize()
            await components.recover_interrupted_runs.execute()
            await components.recover_session_jobs.execute()
            worker = (
                asyncio.create_task(components.session_job_worker.run())
                if start_worker
                else None
            )
            try:
                yield
            finally:
                if worker is not None:
                    worker.cancel()
                    with suppress(asyncio.CancelledError):
                        await worker
        finally:
            lock.release()

    app = FastAPI(title="xi", lifespan=lifespan)
    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "[::1]"]
    )

    @app.middleware("http")
    async def require_same_origin(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        origin = request.headers.get("origin")
        if request.method not in {"GET", "HEAD", "OPTIONS"} and origin not in (
            None,
            f"{request.url.scheme}://{request.headers.get('host', '')}",
        ):
            return JSONResponse(
                {"detail": "Cross-origin writes are not allowed."}, status_code=403
            )
        return await call_next(request)

    @app.exception_handler(NotFoundError)
    async def not_found(_: Request, exc: NotFoundError) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=404)

    @app.exception_handler(ConflictError)
    async def conflict(_: Request, exc: ConflictError) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=409)

    @app.exception_handler(ValueError)
    async def invalid_value(_: Request, exc: ValueError) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=422)

    app.include_router(environment_routes(components), prefix="/api")
    app.include_router(session_routes(components), prefix="/api")
    app.include_router(history_routes(components), prefix="/api")
    app.include_router(run_routes(components), prefix="/api")
    app.include_router(model_profile_routes(components.settings), prefix="/api")
    app.include_router(publication_routes(components), prefix="/api")
    return app


app = create_app()
