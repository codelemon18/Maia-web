"""FastAPI 앱. 내부망 전용 HTTP 서비스다(인터넷에 직접 노출하지 말 것)."""

from __future__ import annotations

import hmac
import logging
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path

import chess
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import __version__
from .backends import PolicyBackend, create_backend
from .config import ConfigError, Settings
from .policy import EmptyPolicyError, NoLegalMovesError, build_policy
from .schemas import LicenseInfo, MetaResponse, MoveOut, PolicyRequest, PolicyResponse

logger = logging.getLogger("maia_web")

STATIC_DIR = Path(__file__).parent / "static"
_IGNORED_FEN_STATUS = chess.STATUS_BAD_CASTLING_RIGHTS | chess.STATUS_INVALID_EP_SQUARE


def _error(status: int, message: str, headers: dict[str, str] | None = None) -> JSONResponse:
    return JSONResponse({"error": message}, status_code=status, headers=headers)


class ServiceState:
    def __init__(self, settings: Settings, backend: PolicyBackend) -> None:
        self.settings = settings
        self.backend = backend
        self.ready = threading.Event()
        self.error: str | None = None
        self.loader_started = False
        self._load_lock = threading.Lock()

    def load(self) -> None:
        with self._load_lock:
            if self.ready.is_set():
                return
            try:
                self.backend.load()
            except Exception as exc:  # noqa: BLE001 - 상태로 노출하고 서비스는 계속 응답한다
                logger.exception("모델 로드 실패")
                self.error = f"{type(exc).__name__}: {exc}"
                return
            self.error = None
            self.ready.set()

    def ensure_loaded(self) -> bool:
        if self.ready.is_set():
            return True
        if not self.loader_started and self.error is None:
            self.load()
        return self.ready.is_set()


def _parse_board(fen: str) -> chess.Board:
    try:
        board = chess.Board(fen.strip())
    except ValueError as exc:
        raise ValueError(f"잘못된 FEN 입니다: {exc}") from exc
    problems = board.status() & ~_IGNORED_FEN_STATUS
    if problems:
        names = ", ".join(flag.name.lower() for flag in chess.Status if problems & flag)
        raise ValueError(f"불가능한 국면입니다: {names}")
    return board


def create_app(settings: Settings | None = None, backend: PolicyBackend | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    settings.validate()
    state = ServiceState(settings, backend or create_backend(settings))
    elo_range = settings.elo_range

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        if settings.load_on_startup:
            state.loader_started = True
            threading.Thread(target=state.load, name="maia-model-loader", daemon=True).start()
        yield

    app = FastAPI(
        title="Maia-3 분석 웹 서비스",
        version=__version__,
        description="내부망 전용. AGPL-3.0. 소스: " + settings.source_url,
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.state.service = state

    @app.middleware("http")
    async def require_token(request: Request, call_next):
        if request.url.path.startswith("/v1/") and not settings.allow_no_auth:
            header = request.headers.get("authorization", "")
            scheme, _, supplied = header.partition(" ")
            expected = settings.auth_token or ""
            ok = scheme.lower() == "bearer" and hmac.compare_digest(
                supplied.strip().encode("utf-8"), expected.encode("utf-8")
            )
            if not ok:
                return _error(401, "인증이 필요합니다 (Authorization: Bearer <token>)", {"WWW-Authenticate": "Bearer"})
        return await call_next(request)

    @app.exception_handler(RequestValidationError)
    async def on_validation_error(_: Request, exc: RequestValidationError):
        first = exc.errors()[0] if exc.errors() else {}
        location = ".".join(str(part) for part in first.get("loc", ()) if part != "body")
        return _error(400, f"요청 형식 오류: {location or 'body'}: {first.get('msg', '잘못된 요청')}")

    @app.exception_handler(StarletteHTTPException)
    async def on_http_error(_: Request, exc: StarletteHTTPException):
        return _error(exc.status_code, str(exc.detail), dict(exc.headers or {}))

    @app.get("/healthz")
    def healthz():
        if state.ensure_loaded():
            return {"status": "ok"}
        if state.error:
            return _error(503, f"모델 로드 실패: {state.error}")
        return JSONResponse({"status": "loading"}, status_code=503)

    @app.get("/v1/meta", response_model=MetaResponse)
    def meta():
        if not state.ensure_loaded():
            return _error(503, state.error or "모델을 로드하는 중입니다")
        info = state.backend.info
        return MetaResponse(
            model=info.model,
            version=info.version,
            eloMin=elo_range.minimum,
            eloMax=elo_range.maximum,
            license=LicenseInfo(
                code="AGPL-3.0",
                weights=info.weights_license,
                note=info.note,
                source=settings.source_url,
            ),
            backend=info.backend,
            eloPolicy=settings.elo_policy,
        )

    @app.post("/v1/policy", response_model=PolicyResponse, response_model_exclude_none=True)
    def policy(request: PolicyRequest):
        if not state.ensure_loaded():
            return _error(503, state.error or "모델을 로드하는 중입니다")
        try:
            board = _parse_board(request.fen)
        except ValueError as exc:
            return _error(400, str(exc))

        if settings.elo_policy == "reject" and not (
            elo_range.contains(request.eloSelf) and elo_range.contains(request.eloOppo)
        ):
            return _error(
                422,
                f"Elo 는 {elo_range.minimum:g}~{elo_range.maximum:g} 범위여야 합니다 "
                f"(eloSelf={request.eloSelf:g}, eloOppo={request.eloOppo:g})",
            )
        elo_self = elo_range.clamp(request.eloSelf)
        elo_oppo = elo_range.clamp(request.eloOppo)

        started = time.perf_counter()
        try:
            raw = state.backend.predict(board, elo_self, elo_oppo)
            moves = build_policy(
                board,
                raw.logits,
                temperature=1.0 if request.temperature is None else request.temperature,
                top_k=request.topK,
            )
        except NoLegalMovesError as exc:
            return _error(400, str(exc))
        except EmptyPolicyError as exc:
            logger.error("추론 결과 없음: %s", exc)
            return _error(500, str(exc))
        except Exception as exc:  # noqa: BLE001
            logger.exception("추론 실패")
            return _error(500, f"추론 실패: {type(exc).__name__}")
        latency_ms = int(round((time.perf_counter() - started) * 1000))

        out_moves = [
            MoveOut(
                uci=item.uci,
                prob=item.prob,
                san=board.san(chess.Move.from_uci(item.uci)) if request.includeSan else None,
            )
            for item in moves
        ]
        return PolicyResponse(
            moves=out_moves,
            value=raw.value,
            model=state.backend.info.model,
            latencyMs=latency_ms,
            eloSelfUsed=elo_self,
            eloOppoUsed=elo_oppo,
            clamped=elo_self != request.eloSelf or elo_oppo != request.eloOppo,
        )

    @app.get("/source", include_in_schema=False)
    def source():
        return RedirectResponse(settings.source_url, status_code=302)

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(STATIC_DIR / "index.html", media_type="text/html; charset=utf-8")

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    return app


def main() -> None:
    import uvicorn

    try:
        settings = Settings.from_env()
    except ConfigError as exc:
        raise SystemExit(f"설정 오류: {exc}") from exc
    uvicorn.run(create_app(settings), host=settings.host, port=settings.port, log_level="info")


if __name__ == "__main__":
    main()
