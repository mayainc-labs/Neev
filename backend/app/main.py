"""FastAPI application factory."""

import logging
import uuid
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError

from app.api import api_router
from app.core.config import get_settings
from app.core.errors import BusinessRuleError, NotFoundError, PermissionDeniedError
from app.core.request_context import request_id


def configure_logging() -> None:
    """Show the app's INFO messages (for example, the emails of the "log" mailer). Without a handler,
    Python shows only warnings and errors."""
    logger = logging.getLogger("app")
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(levelname)s:     %(name)s: %(message)s"))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False


def create_app() -> FastAPI:
    settings = get_settings()
    if settings.dev_auth_user and settings.app_env != "local":
        raise RuntimeError("DEV_AUTH_USER is set outside APP_ENV=local. Remove it: it signs in without Clerk")
    if settings.app_env == "local":
        from app.devtools import demo

        demo.register()
    app = FastAPI(title="Neev ERP API", version="0.1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def add_request_id(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        """Give each request an id. The audit trail stores it; the response returns it."""
        rid = request.headers.get("x-request-id", "")[:64] or uuid.uuid4().hex
        token = request_id.set(rid)
        try:
            response = await call_next(request)
        finally:
            request_id.reset(token)
        response.headers["X-Request-ID"] = rid
        return response

    @app.exception_handler(BusinessRuleError)
    async def business_rule_handler(_: Request, exc: BusinessRuleError) -> JSONResponse:
        return JSONResponse(status_code=422, content={"code": exc.code, "message": exc.message})

    @app.exception_handler(NotFoundError)
    async def not_found_handler(_: Request, exc: NotFoundError) -> JSONResponse:
        return JSONResponse(status_code=404, content={"code": exc.code, "message": exc.message})

    @app.exception_handler(PermissionDeniedError)
    async def permission_handler(_: Request, exc: PermissionDeniedError) -> JSONResponse:
        return JSONResponse(status_code=403, content={"message": str(exc) or "Permission denied"})

    @app.exception_handler(IntegrityError)
    async def integrity_handler(_: Request, exc: IntegrityError) -> JSONResponse:
        """A database constraint refused the change. The services check first; this is the last guard."""
        if getattr(exc.orig, "sqlstate", None) == "23505":
            return JSONResponse(status_code=409, content={"code": "duplicate", "message": "This record exists already"})
        return JSONResponse(
            status_code=422, content={"code": "constraint", "message": "The data breaks a database rule"}
        )

    app.include_router(api_router)
    return app


configure_logging()
app = create_app()
