"""FastAPI application for the DuIvyEngine web runtime."""

from __future__ import annotations

import html as _html
import ipaddress
import json
import logging
import re
import secrets
from contextlib import asynccontextmanager
from functools import partial
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import (
    FileResponse,
    HTMLResponse,
    JSONResponse,
    PlainTextResponse,
    Response,
)
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from jinja2 import TemplateNotFound
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.concurrency import run_in_threadpool

from ... import __version__
from .content_loader import Catalog, load_catalog, normalize_content_dirs
from .limits import MAX_BODY_BYTES, sanitize_text_paths
from .session import InvalidRequest, SessionError, SessionManager

logger = logging.getLogger("duivyengine.web")

BRAND = "DuIvyEngine"
TOKEN_COOKIE = "die_token"
FRONTEND_DIR = Path(__file__).resolve().parents[1] / "frontend"
TEMPLATES_DIR = FRONTEND_DIR / "templates"
STATIC_DIR = FRONTEND_DIR / "static"
_UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
_JSON_POST_PATHS = re.compile(
    r"^/api/sessions$|^/api/sessions/[^/]+/control$|^/api/runs/load$"
)
_HOST_HEADER_RE = re.compile(
    r"^(?P<host>\[[0-9A-Fa-f:.]+\]|[A-Za-z0-9._-]+)(?P<port>:\d+)?$"
)
def _sanitize_error_detail(detail: str) -> str:
    return sanitize_text_paths(detail)


def _sanitize_state_payload(payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return payload
    error = payload.get("error")
    if isinstance(error, str) and error:
        payload["error"] = sanitize_text_paths(error)
    logs = payload.get("logs")
    if isinstance(logs, list):
        cleaned: list[Any] = []
        for entry in logs:
            if isinstance(entry, dict) and isinstance(entry.get("message"), str):
                entry = {**entry, "message": sanitize_text_paths(entry["message"])}
            cleaned.append(entry)
        payload["logs"] = cleaned
    return payload


class _BodyTooLarge(Exception):
    pass


class BodySizeLimitMiddleware:
    """ASGI middleware rejecting HTTP bodies larger than ``max_body_size``."""

    def __init__(self, app: Any, max_body_size: int = MAX_BODY_BYTES) -> None:
        self.app = app
        self.max_body_size = max(1, int(max_body_size))

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return
        declared_length: int | None = None
        for key, value in scope.get("headers", []):
            if key.lower() == b"content-length":
                try:
                    declared_length = int(value.decode("latin-1").strip())
                except (ValueError, UnicodeDecodeError):
                    declared_length = None
                break
        if declared_length is not None and declared_length > self.max_body_size:
            await self._send_too_large(scope, send)
            return
        received = 0
        response_started = False

        async def limited_receive() -> dict[str, Any]:
            nonlocal received
            message = await receive()
            if message.get("type") == "http.request":
                chunk = message.get("body", b"") or b""
                received += len(chunk)
                if received > self.max_body_size:
                    raise _BodyTooLarge()
            return message

        async def tracking_send(message: dict[str, Any]) -> None:
            nonlocal response_started
            if message.get("type") == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, limited_receive, tracking_send)
        except _BodyTooLarge:
            if not response_started:
                await self._send_too_large(scope, send)
            else:
                raise

    @staticmethod
    async def _send_too_large(scope: dict[str, Any], send: Any) -> None:
        async def _disconnect_receive() -> dict[str, Any]:
            return {"type": "http.disconnect"}

        response = JSONResponse({"detail": "request body too large"}, status_code=413)
        await response(scope, _disconnect_receive, send)


def _is_api_path(path: str) -> bool:
    return path == "/api" or path.startswith("/api/")


def _host_name(value: str) -> str:
    """Parse a Host header strictly; return normalized hostname or empty string."""
    raw = (value or "").strip().lower()
    if not raw:
        return ""
    match = _HOST_HEADER_RE.fullmatch(raw)
    if match is None:
        return ""
    host = match.group("host")
    if host.startswith("["):
        inner = host[1:-1]
        try:
            ipaddress.IPv6Address(inner)
        except ValueError:
            return ""
        return inner
    if host.endswith("."):
        host = host[:-1]
    if not host or host.endswith(".") or ".." in host:
        return ""
    return host


def _is_json_post_path(path: str) -> bool:
    return _JSON_POST_PATHS.match(path) is not None


def _normalize_origin_netloc(netloc: str, scheme: str) -> str:
    value = (netloc or "").strip().lower().rstrip(".")
    if scheme == "http" and value.endswith(":80"):
        value = value[:-3]
    elif scheme == "https" and value.endswith(":443"):
        value = value[:-4]
    return value


def _origin_allowed(request: Request) -> bool:
    """Same-origin guard for unsafe API requests (browser CSRF defense)."""
    origin = request.headers.get("origin")
    if origin is not None:
        raw_origin = origin.strip()
        if not raw_origin or raw_origin.lower() == "null":
            return False
        try:
            parsed = urlsplit(raw_origin)
        except ValueError:
            return False
        scheme = (parsed.scheme or "").lower()
        netloc = (parsed.netloc or "").lower()
        if scheme not in ("http", "https") or not netloc:
            return False
        request_scheme = (request.url.scheme or "http").lower()
        if scheme != request_scheme:
            return False
        host_header = request.headers.get("host", "")
        expected = _normalize_origin_netloc(host_header, scheme)
        if not expected or _normalize_origin_netloc(netloc, scheme) != expected:
            return False
        try:
            parsed_port = parsed.port
        except ValueError:
            return False
        if parsed_port is not None and not (1 <= parsed_port <= 65535):
            return False
    sec_fetch_site = request.headers.get("sec-fetch-site")
    if sec_fetch_site is not None:
        token = sec_fetch_site.strip().lower()
        if token not in ("same-origin", "none"):
            return False
    return True


def _is_loopback_client(host: str) -> bool:
    name = (host or "").strip().lower().strip("[]")
    if name in ("", "localhost", "testclient"):
        return True
    try:
        return ipaddress.ip_address(name).is_loopback
    except ValueError:
        return False


def _token_ok(token: str, supplied: str | None) -> bool:
    if not token or not supplied:
        return False
    try:
        return secrets.compare_digest(token.encode("utf-8"), supplied.encode("utf-8"))
    except (TypeError, UnicodeError):
        return False


def _unauthorized(request: Request) -> Response:
    if _is_api_path(request.url.path):
        return JSONResponse({"detail": "token required"}, status_code=401)
    if request.url.path.startswith("/static/"):
        return PlainTextResponse("token required", status_code=401)
    body = (
        "<!doctype html><html lang=\"zh-CN\"><head><meta charset=\"utf-8\">"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
        "<title>需要访问令牌 · DuIvyEngine</title>"
        "<style>body{font-family:system-ui,-apple-system,'Segoe UI',sans-serif;"
        "background:#f6f3ec;color:#1f2937;display:grid;place-items:center;"
        "min-height:100vh;margin:0}main{max-width:32rem;padding:2.5rem;"
        "background:#fff;border-radius:1rem;box-shadow:0 12px 40px rgba(15,23,42,.12)}"
        "h1{margin-top:0;color:#0f5132}code{background:#eef2f0;padding:.15rem .4rem;"
        "border-radius:.35rem}</style></head><body><main>"
        "<h1>需要访问令牌</h1>"
        "<p>请在地址后追加 <code>?token=...</code> 以获取访问权限；"
        "首次访问后浏览器会保留登录 Cookie。</p>"
        "</main></body></html>"
    )
    return HTMLResponse(body, status_code=401)


def _install_token_guard(app: FastAPI, token: str) -> None:
    @app.middleware("http")
    async def token_guard(request: Request, call_next: Any) -> Response:
        query_token = request.query_params.get("token")
        cookie_token = request.cookies.get(TOKEN_COOKIE)
        query_ok = _token_ok(token, query_token)
        if not (query_ok or _token_ok(token, cookie_token)):
            return _unauthorized(request)
        response = await call_next(request)
        if query_ok:
            response.set_cookie(
                TOKEN_COOKIE,
                token,
                httponly=True,
                samesite="lax",
                path="/",
            )
        return response


def _install_host_guard(app: FastAPI, allowed_hosts: Iterable[str]) -> None:
    def _normalize(entry: Any) -> str:
        raw = str(entry).strip().lower()
        if raw.startswith("[") and raw.endswith("]"):
            raw = raw[1:-1]
        return raw.rstrip(".")

    allowed = frozenset(
        normalized
        for normalized in (_normalize(host) for host in allowed_hosts)
        if normalized
    )

    @app.middleware("http")
    async def host_guard(request: Request, call_next: Any) -> Response:
        host = _host_name(request.headers.get("host", ""))
        if host and host in allowed:
            return await call_next(request)
        if _is_api_path(request.url.path):
            return JSONResponse({"detail": "forbidden host"}, status_code=403)
        return PlainTextResponse("forbidden host", status_code=403)


def _install_csrf_guard(app: FastAPI) -> None:
    @app.middleware("http")
    async def csrf_guard(request: Request, call_next: Any) -> Response:
        method = request.method.upper()
        path = request.url.path
        if method in _UNSAFE_METHODS and _is_api_path(path):
            if not _origin_allowed(request):
                return JSONResponse(
                    {"detail": "cross-origin request forbidden"}, status_code=403
                )
            if method == "POST" and _is_json_post_path(path):
                content_type = request.headers.get("content-type", "")
                media_type = content_type.split(";", 1)[0].strip().lower()
                if media_type != "application/json":
                    return JSONResponse(
                        {"detail": "Content-Type must be application/json"},
                        status_code=415,
                    )
        return await call_next(request)


def _install_security_headers(app: FastAPI) -> None:
    @app.middleware("http")
    async def security_headers(request: Request, call_next: Any) -> Response:
        response = await call_next(request)
        _apply_security_headers(response)
        if request.url.path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-store")
        else:
            response.headers.setdefault("Cache-Control", "no-cache")
        return response


def _apply_security_headers(response: Response) -> Response:
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    return response


def _format_validation_errors(errors: list[dict[str, Any]]) -> str:
    parts: list[str] = []
    for error in errors:
        location = ".".join(str(item) for item in error.get("loc", ()))
        message = error.get("msg", "invalid value")
        parts.append(f"{location}: {message}" if location else str(message))
    return "; ".join(parts) or "invalid request"


def _parse_json_object_bytes(raw: bytes) -> dict[str, Any]:
    if not raw:
        raise InvalidRequest("request body must be valid JSON")
    try:
        payload = json.loads(raw)
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise InvalidRequest("request body must be valid JSON") from None
    if not isinstance(payload, dict):
        raise InvalidRequest("request body must be a JSON object")
    return payload


async def _read_json_object(request: Request) -> dict[str, Any]:
    raw = await request.body()
    return await run_in_threadpool(_parse_json_object_bytes, raw)


def _fallback_page(template_name: str, context: dict[str, Any], status_code: int) -> HTMLResponse:
    brand = _html.escape(str(context.get("brand", BRAND)))
    if template_name == "error.html":
        code = _html.escape(str(context.get("status_code", status_code)))
        detail = _html.escape(str(context.get("detail", context.get("message", "error"))))
        body = f"<h1>{code}</h1><p>{detail}</p>"
    elif template_name == "lesson.html":
        lesson = context.get("lesson") or {}
        scenario = context.get("scenario") or {}
        title = _html.escape(str(lesson.get("title") or lesson.get("id") or "Lesson"))
        body = f"<h1>{title}</h1><p>{_html.escape(str(scenario.get('id', '')))}</p>"
    elif template_name == "results.html":
        run = context.get("run") or {}
        title = _html.escape(str(run.get("title") or context.get("run_id", "Run")))
        body = f"<h1>{title}</h1><p>run {_html.escape(str(context.get('run_id', '')))}</p>"
    else:
        links = "".join(
            f"<li><a href=\"/lesson/{_html.escape(str(item.get('id', '')))}\">"
            f"{_html.escape(str(item.get('title') or item.get('id', '')))}</a></li>"
            for item in (context.get("lessons") or [])
        )
        body = f"<h1>{brand}</h1><ul>{links}</ul>"
    page = (
        "<!doctype html><html lang=\"zh-CN\"><head><meta charset=\"utf-8\">"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
        f"<title>{brand}</title></head><body><main>{body}</main></body></html>"
    )
    return HTMLResponse(page, status_code=status_code)


def _enrich_run_title(record: dict[str, Any], catalog: Catalog) -> dict[str, Any]:
    scenario_id = str(record.get("scenario_id") or "")
    title = record.get("title")
    if scenario_id and (not title or title == scenario_id):
        try:
            public = catalog.get_scenario_public(scenario_id)
        except Exception:
            public = None
        if isinstance(public, dict) and public.get("title"):
            record["title"] = public["title"]
    return record


def create_app(
    *,
    content_dirs: Any = None,
    runs_dir: Any = None,
    token: str = "",
    root: str = "",
    allowed_hosts: Iterable[str] | None = None,
) -> FastAPI:
    """Create the FastAPI application.

    Parameters mirror the web backend contract: optional extra content
    directories, output directory for runs, access token, root path that
    restricts loading external runs, and an optional Host allow-list.
    """
    version = __version__
    extra_content_dirs = normalize_content_dirs(content_dirs)
    runs_path = Path(runs_dir).expanduser() if runs_dir is not None else (Path.cwd() / "die_runs")
    root_path = str(root) if root else ""
    if isinstance(allowed_hosts, str):
        allowed_hosts = [allowed_hosts]
    manager = SessionManager(content_dirs=extra_content_dirs, runs_dir=runs_path, root=root_path)
    catalog = load_catalog(extra_content_dirs)
    templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        try:
            yield
        finally:
            manager.shutdown()

    app = FastAPI(
        title=BRAND,
        version=version,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
    )
    app.state.manager = manager
    app.state.catalog = catalog
    app.state.runs_dir = manager.runs_dir
    app.state.root = root_path
    app.state.token = token or ""
    app.state.version = version
    app.state.allowed_hosts = list(allowed_hosts) if allowed_hosts else []

    app.mount(
        "/static",
        StaticFiles(directory=str(STATIC_DIR), check_dir=False),
        name="static",
    )

    app.add_middleware(BodySizeLimitMiddleware, max_body_size=MAX_BODY_BYTES)
    if token:
        _install_token_guard(app, token)
    _install_csrf_guard(app)
    if allowed_hosts:
        _install_host_guard(app, allowed_hosts)
    _install_security_headers(app)

    def base_context(request: Request, *, active_lesson_id: str | None = None) -> dict[str, Any]:
        recent_runs: list[dict[str, Any]] = []
        try:
            manager.cleanup_expired()
        except Exception:  # pragma: no cover - defensive
            logger.exception("session TTL cleanup failed")
        try:
            recent_runs = manager.list_recent_runs()
            for item in recent_runs:
                scenario_id = str(item.get("scenario_id") or "")
                title = item.get("title")
                if scenario_id and (not title or title == scenario_id):
                    public = catalog.get_scenario_public(scenario_id)
                    if isinstance(public, dict) and public.get("title"):
                        item["title"] = public["title"]
        except Exception:  # pragma: no cover - recent runs are best-effort
            logger.exception("failed to list recent runs")
        return {
            "request": request,
            "brand": BRAND,
            "version": version,
            "lessons": catalog.lessons,
            "recent_runs": recent_runs,
            "active_lesson_id": active_lesson_id,
        }

    def render_template(
        request: Request,
        template_name: str,
        context: dict[str, Any],
        *,
        status_code: int = 200,
    ) -> Response:
        try:
            return templates.TemplateResponse(
                request, template_name, context, status_code=status_code
            )
        except TemplateNotFound:
            logger.warning("template not found: %s", template_name)
            return _fallback_page(template_name, context, status_code)

    def render_error(request: Request, status_code: int, detail: str) -> Response:
        detail = _sanitize_error_detail(detail)
        if _is_api_path(request.url.path):
            return JSONResponse({"detail": detail}, status_code=status_code)
        context = base_context(request)
        context.update(
            {
                "status_code": status_code,
                "detail": detail,
                "message": detail,
                "error": detail,
            }
        )
        return render_template(request, "error.html", context, status_code=status_code)

    # -- exception handlers -------------------------------------------------
    @app.exception_handler(SessionError)
    async def session_error_handler(request: Request, exc: SessionError) -> Response:
        return render_error(request, exc.status_code, exc.detail)

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> Response:
        detail = exc.detail if isinstance(exc.detail, str) else str(exc.detail)
        if _is_api_path(request.url.path):
            return JSONResponse(
                {"detail": detail},
                status_code=exc.status_code,
                headers=getattr(exc, "headers", None),
            )
        return render_error(request, exc.status_code, detail)

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError) -> Response:
        detail = _format_validation_errors(list(exc.errors()))
        if _is_api_path(request.url.path):
            return JSONResponse({"detail": detail}, status_code=400)
        return render_error(request, 400, detail)

    @app.exception_handler(Exception)
    async def unexpected_exception_handler(request: Request, exc: Exception) -> Response:
        logger.exception("unhandled error on %s", request.url.path)
        if _is_api_path(request.url.path):
            response: Response = JSONResponse(
                {"detail": "internal server error"}, status_code=500
            )
        else:
            response = render_error(request, 500, "internal server error")
        return _apply_security_headers(response)

    # -- pages --------------------------------------------------------------
    @app.get("/", response_class=HTMLResponse)
    def index_page(request: Request) -> Response:
        context = base_context(request)
        context["scenarios"] = catalog.scenario_dicts
        return render_template(request, "index.html", context)

    @app.get("/lesson/{lesson_id}", response_class=HTMLResponse)
    def lesson_page(request: Request, lesson_id: str) -> Response:
        lesson = catalog.get_lesson(lesson_id)
        if lesson is None:
            return render_error(request, 404, f"lesson not found: {lesson_id}")
        scenario_id = catalog.scenario_id_for_lesson(lesson_id)
        if not scenario_id:
            scenario_id = str(lesson.get("scenario_id") or lesson.get("scenario") or lesson_id)
        scenario = catalog.get_scenario_public(scenario_id, lesson_id=lesson_id)
        if scenario is None:
            return render_error(request, 404, f"scenario not found for lesson: {lesson_id}")
        page_data = {"lesson": lesson, "scenario": scenario}
        page_data_json = json.dumps(page_data, ensure_ascii=False).replace("</", "<\\/")
        context = base_context(request, active_lesson_id=lesson_id)
        context.update(
            {
                "lesson": lesson,
                "scenario": scenario,
                "lesson_id": lesson_id,
                "scenario_id": scenario.get("id", scenario_id),
                "page_data": page_data,
                "page_data_json": page_data_json,
            }
        )
        return render_template(request, "lesson.html", context)

    @app.get("/results/{run_id}", response_class=HTMLResponse)
    def results_page(request: Request, run_id: str) -> Response:
        try:
            run = _enrich_run_title(manager.run_record(run_id), catalog)
        except SessionError as exc:
            return render_error(request, exc.status_code, exc.detail)
        context = base_context(request)
        context.update({"run": run, "run_id": run_id})
        try:
            return render_template(request, "results.html", context)
        except Exception:
            logger.exception("failed to render results page for %s", run_id)
            return render_error(request, 400, "invalid run metadata")

    # -- API ----------------------------------------------------------------
    @app.get("/api/health")
    def api_health() -> dict[str, Any]:
        return {"status": "ok", "version": version}

    @app.get("/api/scenarios")
    def api_scenarios() -> dict[str, Any]:
        return {"scenarios": catalog.scenario_dicts}

    @app.post("/api/sessions")
    async def api_create_session(request: Request) -> dict[str, Any]:
        body = await _read_json_object(request)
        session = await run_in_threadpool(
            partial(
                manager.create,
                body.get("scenario_id"),
                parameters=body.get("parameters"),
                steps=body.get("steps"),
                seed=body.get("seed"),
                dt=body.get("dt"),
                demo_fps=body.get("demo_fps"),
                frame_stride=body.get("frame_stride"),
            )
        )
        worker = session.worker
        return {
            "session_id": session.session_id,
            "total_steps": worker.total_steps,
            "total_frames": worker.total_frames,
            "frame_stride": worker.frame_stride,
            "demo_fps": worker.demo_fps,
        }

    @app.get("/api/sessions/{session_id}/state")
    def api_session_state(
        session_id: str,
        since_sample: int = 0,
        since_log: int = 0,
    ) -> dict[str, Any]:
        return _sanitize_state_payload(
            manager.state(session_id, since_sample=since_sample, since_log=since_log)
        )

    @app.post("/api/sessions/{session_id}/control")
    async def api_session_control(session_id: str, request: Request) -> dict[str, Any]:
        body = await _read_json_object(request)
        if "fps" in body:
            fps_value = body.get("fps")
        elif "value" in body:
            fps_value = body.get("value")
        else:
            fps_value = None
        await run_in_threadpool(
            partial(manager.control, session_id, body.get("action"), fps=fps_value)
        )
        return {"ok": True}

    @app.post("/api/sessions/{session_id}/close")
    def api_session_close(session_id: str) -> dict[str, Any]:
        manager.close_session(session_id)
        return {"ok": True}

    @app.delete("/api/sessions/{session_id}")
    def api_session_delete(session_id: str) -> dict[str, Any]:
        manager.close_session(session_id)
        return {"ok": True}

    @app.delete("/api/sessions/{session_id}/close")
    def api_session_delete_close(session_id: str) -> dict[str, Any]:
        manager.close_session(session_id)
        return {"ok": True}

    @app.get("/api/sessions/{session_id}/frame/{index}")
    def api_session_frame(session_id: str, index: int) -> Response:
        text = manager.session_frame(session_id, index)
        return PlainTextResponse(text)

    @app.post("/api/runs/load")
    async def api_load_run(request: Request) -> dict[str, Any]:
        body = await _read_json_object(request)
        client_host = request.client.host if request.client else ""
        run_id = await run_in_threadpool(
            partial(
                manager.load_run,
                body.get("path"),
                loopback=_is_loopback_client(client_host),
            )
        )
        return {"run_id": run_id}

    @app.get("/api/runs/browse")
    def api_browse_runs(request: Request, path: str = "") -> dict[str, Any]:
        client_host = request.client.host if request.client else ""
        return manager.browse_runs(path, loopback=_is_loopback_client(client_host))

    @app.get("/api/runs/{run_id}/data")
    def api_run_data(run_id: str) -> dict[str, Any]:
        data = manager.run_data(run_id)
        data["run"] = _enrich_run_title(data["run"], catalog)
        return data

    @app.get("/api/runs/{run_id}/frame/{index}")
    def api_run_frame(run_id: str, index: int) -> Response:
        return PlainTextResponse(manager.run_frame(run_id, index))

    @app.get("/api/runs/{run_id}/download/{name}")
    def api_run_download(run_id: str, name: str) -> Response:
        path = manager.run_download_path(run_id, name)
        if name.endswith(".json"):
            media_type = "application/json"
        else:
            media_type = "text/plain; charset=utf-8"
        return FileResponse(path, media_type=media_type, filename=name)

    return app
