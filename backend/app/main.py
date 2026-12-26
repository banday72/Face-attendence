from __future__ import annotations

import asyncio
import base64
import json
import logging
import re
import sys
import threading
import time
import traceback
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

_startup_error: str | None = None
_migration_error: str | None = None
_migration_lock = threading.Lock()
_migrations_ready = False
app: Any = None

try:
    from alembic.config import Config as AlembicConfig
    from fastapi import FastAPI, HTTPException, Request
    from fastapi.exceptions import RequestValidationError
    from fastapi.middleware.cors import CORSMiddleware
    from fastapi.middleware.trustedhost import TrustedHostMiddleware
    from httpx import ASGITransport, AsyncClient
    from httpx import Response as HttpxResponse
    from slowapi.errors import RateLimitExceeded
    from sqlalchemy import text
    from sqlalchemy.exc import SQLAlchemyError
    from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
    from starlette.responses import Response
    from starlette.types import ASGIApp

    from alembic import command as alembic_command
    from app.api.v1.endpoints import health
    from app.api.v1.router import api_router
    from app.core.config import Settings, settings
    from app.core.errors import (
        AppError,
        app_error_handler,
        http_exception_handler,
        request_validation_handler,
        unhandled_exception_handler,
    )
    from app.core.rate_limit import limiter, rate_limit_exception_handler
    from app.db.session import SessionLocal, engine
    from app.seed import disable_demo_accounts
    from app.services import report_feature_service
    from app.services.face_service import purge_expired_embeddings
except Exception:
    _startup_error = traceback.format_exc()
    logging.basicConfig(level=logging.ERROR)
    logging.getLogger("attendance").exception("Application import/startup failed")
    settings = None  # type: ignore[assignment]


def _vercel_proxy_handler_impl(event: dict[str, Any]) -> dict[str, Any]:
    payload = json.loads(event.get("body") or "{}")
    raw_headers = payload.get("headers", {})
    headers: dict[str, str] = {}
    if isinstance(raw_headers, dict):
        headers = {str(key): str(value) for key, value in raw_headers.items()}
    elif isinstance(raw_headers, list):
        for item in raw_headers:
            if isinstance(item, (list, tuple)) and len(item) >= 2:
                headers[str(item[0])] = str(item[1])
    headers["host"] = "localhost"
    body = payload.get("body")
    if payload.get("encoding") == "base64":
        body = base64.b64decode(body or "")
    elif isinstance(body, str):
        body = body.encode()
    elif body is None:
        body = b""
    elif not isinstance(body, bytes):
        body = json.dumps(body).encode()

    async def call_app() -> HttpxResponse:
        transport = ASGITransport(app=app, raise_app_exceptions=False)
        async with AsyncClient(transport=transport, base_url="http://localhost") as client:
            return await client.request(
                payload["method"],
                payload["path"],
                headers=headers,
                content=body,
            )

    response = asyncio.run(call_app())
    response_body = response.content
    result: dict[str, Any] = {
        "statusCode": response.status_code,
        "headers": dict(response.headers),
    }
    try:
        result["body"] = response_body.decode()
    except UnicodeDecodeError:
        result["body"] = base64.b64encode(response_body).decode()
        result["encoding"] = "base64"
    return result


def _vercel_proxy_handler(event: dict[str, Any], _context: Any) -> dict[str, Any]:
    try:
        if _startup_error is not None:
            return {
                "statusCode": 500,
                "headers": {"content-type": "application/json"},
                "body": json.dumps({"detail": "Application startup failed"}),
            }
        _ensure_database_ready()
        return _vercel_proxy_handler_impl(event)
    except Exception:
        logger.exception("Vercel handler failed")
        return {
            "statusCode": 500,
            "headers": {"content-type": "application/json"},
            "body": json.dumps({"detail": "Internal Server Error"}),
        }


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("attendance")

_vc_init: Any = sys.modules.get("vercel_runtime.vc_init")
if _vc_init is not None and not hasattr(_vc_init, "vc_handler"):
    _vc_init.vc_handler = _vercel_proxy_handler

if _startup_error is None:

  class RequestContextMiddleware(BaseHTTPMiddleware):
      async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
          request.state.request_id = request.headers.get("x-request-id") or str(uuid.uuid4())
          started = time.perf_counter()
          response = await call_next(request)
          elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
          response.headers["X-Request-ID"] = request.state.request_id
          response.headers["X-Response-Time-Ms"] = str(elapsed_ms)
          logger.info(
              "%s %s %s %.2fms rid=%s",
              request.method,
              request.url.path,
              response.status_code,
              elapsed_ms,
              request.state.request_id,
          )
          return response


  class SecurityHeadersMiddleware(BaseHTTPMiddleware):
      def __init__(self, app: ASGIApp, production: bool = False) -> None:
          super().__init__(app)
          self.production = production

      async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
          response = await call_next(request)
          response.headers["X-Content-Type-Options"] = "nosniff"
          response.headers["X-Frame-Options"] = "DENY"
          response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
          response.headers["Permissions-Policy"] = "camera=(self), microphone=(), geolocation=(self)"
          if self.production:
              response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
          return response


  def run_database_migrations() -> None:
      alembic_ini = Path(__file__).resolve().parents[1] / "alembic.ini"
      alembic_config = AlembicConfig(str(alembic_ini))
      alembic_config.set_main_option("script_location", str(alembic_ini.parent / "alembic"))
      with engine.begin() as connection:
          if engine.dialect.name == "postgresql":
              connection.execute(text("SELECT pg_advisory_xact_lock(:lock_id)"), {"lock_id": 724928113})
          alembic_config.attributes["connection"] = connection
          alembic_command.upgrade(alembic_config, "head")


  def expected_revision() -> str:
      versions_dir = Path(__file__).resolve().parents[1] / "alembic" / "versions"
      revisions: dict[str, str | None] = {}
      for path in versions_dir.glob("*.py"):
          source = path.read_text(encoding="utf-8")
          revision = re.search(
              r"^revision(?:\s*:[^=]+)?\s*=\s*['\"]([^'\"]+)['\"]", source, re.MULTILINE
          )
          if not revision:
              continue
          down = re.search(
              r"^down_revision(?:\s*:[^=]+)?\s*=\s*(?:['\"]([^'\"]+)['\"]|None)",
              source,
              re.MULTILINE,
          )
          revisions[revision.group(1)] = down.group(1) if down else None
      down_revisions = {value for value in revisions.values() if value}
      heads = set(revisions) - down_revisions
      if len(heads) != 1:
          raise RuntimeError(f"Expected one Alembic head, found {len(heads)}")
      return heads.pop()


  def current_revision() -> str | None:
      try:
          with engine.connect() as connection:
              value = connection.execute(text("SELECT version_num FROM alembic_version LIMIT 1")).scalar()
              return str(value) if value else None
      except SQLAlchemyError:
          return None


  def verify_database_readiness() -> None:
      if current_revision() is None:
          raise RuntimeError("Database has not been migrated. Check DATABASE_URL and startup migration logs.")


  def ensure_database_ready() -> None:
      global _migrations_ready
      if settings.is_testing or _migrations_ready:
          return
      with _migration_lock:
          if _migrations_ready:
              return
          if current_revision() != expected_revision():
              run_database_migrations()
          verify_database_readiness()
          _migrations_ready = True


  def _ensure_database_ready() -> None:
      ensure_database_ready()


  def _purge_expired_face_embeddings() -> int:
      with SessionLocal() as db:
          deleted = purge_expired_embeddings(db, settings.face_retention_days)
          db.commit()
      return deleted


  def _run_due_scheduled_exports() -> int:
      with SessionLocal() as db:
          processed = report_feature_service.run_due_scheduled_exports(db)
          db.commit()
      return processed


  async def face_retention_task() -> None:
      while True:
          await asyncio.sleep(24 * 60 * 60)
          try:
              deleted = await asyncio.to_thread(_purge_expired_face_embeddings)
              if deleted:
                  logger.info("Purged %d expired face embeddings", deleted)
          except Exception:
              logger.exception("Face retention cleanup failed")


  async def scheduled_export_task() -> None:
      while True:
          await asyncio.sleep(60)
          try:
              processed = await asyncio.to_thread(_run_due_scheduled_exports)
              if processed:
                  logger.info("Processed %d due scheduled exports", processed)
          except Exception:
              logger.exception("Scheduled export runner failed")


  @asynccontextmanager
  async def lifespan(app: FastAPI) -> AsyncIterator[None]:
      global _migration_error
      retention_task: asyncio.Task[None] | None = None
      scheduled_export_runner: asyncio.Task[None] | None = None
      if not settings.is_testing:
          try:
              ensure_database_ready()
          except Exception:
              _migration_error = traceback.format_exc()
              logger.exception("Startup migration failed")
          try:
              disabled = disable_demo_accounts()
              if disabled:
                  logger.info("Disabled %d public demo accounts", disabled)
          except Exception:
              logger.exception("Failed to disable demo accounts")
          if settings.face_retention_days > 0:
              retention_task = asyncio.create_task(face_retention_task())
          scheduled_export_runner = asyncio.create_task(scheduled_export_task())

      yield
      for task in (retention_task, scheduled_export_runner):
          if task is not None:
              task.cancel()
              try:
                  await task
              except asyncio.CancelledError:
                  pass


  def create_app(config: Settings | None = None) -> FastAPI:
      active = config or settings
      application = FastAPI(
          title="Smart University Attendance API",
          version="1.0.0",
          description="Role-based attendance management with QR, geolocation, and encrypted face verification.",
          lifespan=lifespan,
          openapi_tags=[
              {"name": "auth", "description": "Registration, login, and token rotation."},
              {"name": "admin", "description": "Administrative management of users and academic data."},
              {"name": "academic", "description": "Shared academic reference data."},
              {"name": "sessions", "description": "Attendance sessions and rotating QR tokens."},
              {"name": "attendance", "description": "Check-ins, rosters, corrections, and dashboards."},
              {"name": "face", "description": "Consent-based biometric registration and deletion."},
              {"name": "reports", "description": "Aggregated analytics and exports."},
              {"name": "health", "description": "Liveness and readiness probes."},
          ],
      )

      application.add_middleware(SecurityHeadersMiddleware, production=active.environment == "production")
      application.add_middleware(RequestContextMiddleware)
      application.add_middleware(TrustedHostMiddleware, allowed_hosts=active.trusted_hosts)
      application.add_middleware(
          CORSMiddleware,
          allow_origins=active.cors_origins_list,
          allow_credentials=True,
          allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
          allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
      )

      application.add_exception_handler(AppError, app_error_handler)
      application.add_exception_handler(HTTPException, http_exception_handler)
      application.add_exception_handler(RequestValidationError, request_validation_handler)
      application.add_exception_handler(Exception, unhandled_exception_handler)

      application.add_exception_handler(RateLimitExceeded, rate_limit_exception_handler)
      if not active.is_testing:
          application.state.limiter = limiter

      application.include_router(api_router)
      application.add_api_route("/health", health.health, methods=["GET"], include_in_schema=False)
      application.add_api_route("/ready", health.ready, methods=["GET"], include_in_schema=False)
      return application



  try:
    app = create_app()
  except Exception:
    _startup_error = traceback.format_exc()
    logger.exception("Application startup failed")

if _startup_error is not None:
    try:
        from fastapi import FastAPI as _FastAPI
        from fastapi.responses import JSONResponse as _JSONResponse

        _err_app = _FastAPI()

        @_err_app.api_route("/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"])
        async def _startup_error_route(path: str):
            return _JSONResponse(
                status_code=500,
                content={"detail": "Application startup failed"},
            )

        app = _err_app
    except Exception:
        logger.exception("Unable to build startup error app")
        async def _startup_error_app(scope, receive, send):
            if scope["type"] == "lifespan":
                while True:
                    message = await receive()
                    if message["type"] == "lifespan.startup":
                        await send({"type": "lifespan.startup.complete"})
                    elif message["type"] == "lifespan.shutdown":
                        await send({"type": "lifespan.shutdown.complete"})
                        return
            if scope["type"] != "http":
                return
            body = json.dumps({"detail": "Application startup failed"}).encode()
            await send(
                {
                    "type": "http.response.start",
                    "status": 500,
                    "headers": [(b"content-type", b"application/json")],
                }
            )
            await send({"type": "http.response.body", "body": body})

        app = _startup_error_app

handler = app
