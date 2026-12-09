import hmac
import logging
import warnings
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware

from . import config, scheduler
from .api.routes import router

warnings.filterwarnings("ignore", message=".*OpenSSL.*")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    scheduler.start()
    yield
    scheduler.stop()


app = FastAPI(
    title="Options Insight API",
    version="0.1.0",
    description="US stock & options analysis for 10 watchlist tickers. Free data only. Educational use.",
    lifespan=lifespan,
)
OPEN_PATHS = {"/", "/api/v1/health", "/docs", "/openapi.json"}


@app.middleware("http")
async def require_access_code(request: Request, call_next):
    """When ACCESS_CODE is set, every API call except health/docs must carry it (header or ?code=)."""
    expected = config.ACCESS_CODE
    if expected and request.method != "OPTIONS" and request.url.path not in OPEN_PATHS:
        given = request.headers.get("x-access-code") or request.query_params.get("code") or ""
        if not hmac.compare_digest(given.encode(), expected.encode()):
            return JSONResponse({"detail": "접근 코드가 필요하거나 올바르지 않습니다 (설정에서 접근 코드를 입력하세요)"},
                                status_code=401)
    return await call_next(request)


# added last so it wraps everything: preflights are answered here and 401s still carry CORS headers
app.add_middleware(CORSMiddleware, allow_origins=config.CORS_ORIGINS, allow_methods=["*"], allow_headers=["*"])
app.include_router(router)


@app.get("/")
def root():
    return {"name": "Options Insight API", "docs": "/docs", "schema": "/shared/API_SCHEMA.md"}
