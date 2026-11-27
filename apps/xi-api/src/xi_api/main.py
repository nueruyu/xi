import asyncio
import logging
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from starlette.middleware.trustedhost import TrustedHostMiddleware
from xi_core.application.exceptions import NotFoundError
from xi_core.domain.exceptions import ConflictError

from ._composition import AppContainer, Settings
from .routes.environments import environment_routes
from .routes.sessions import session_routes

_logger = logging.getLogger(__name__)


async def _worker(container: AppContainer) -> None:
    while True:
        try:
            if await container.execute_next_run.execute():
                continue
        except Exception:
            _logger.exception("The xi run worker could not process the queue")
        await asyncio.sleep(0.25)


def create_app(
    container: AppContainer | None = None, *, start_worker: bool = True
) -> FastAPI:
    if container is None:
        container = AppContainer(Settings.from_environment())
    components = container

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncGenerator[None]:
        await components.database.initialize()
        await components.recover_interrupted_runs.execute()
        worker = asyncio.create_task(_worker(components)) if start_worker else None
        try:
            yield
        finally:
            if worker is not None:
                worker.cancel()
                with suppress(asyncio.CancelledError):
                    await worker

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
    return app


app = create_app()
