import logging
import warnings
from contextlib import asynccontextmanager

from fastapi import FastAPI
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
app.add_middleware(CORSMiddleware, allow_origins=config.CORS_ORIGINS, allow_methods=["*"], allow_headers=["*"])
app.include_router(router)


@app.get("/")
def root():
    return {"name": "Options Insight API", "docs": "/docs", "schema": "/shared/API_SCHEMA.md"}
