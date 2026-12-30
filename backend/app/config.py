"""Central settings. Everything is overridable with environment variables (or backend/.env)."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_dotenv() -> None:
    env_file = BASE_DIR / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv()


def _env(name: str, default: str) -> str:
    return os.environ.get(name, default)


WATCHLIST = ["SPY", "NVDA", "AAPL", "AMZN", "SPCX", "MSFT", "AMD", "META", "ORCL", "NFLX",
             "QQQ", "IWM", "MU", "TSLA"]
ETFS = {"SPY", "QQQ", "IWM"}   # no earnings reports or 8-K filings

COMPANY_NAMES = {
    "SPY": "SPDR S&P 500 ETF",
    "NVDA": "NVIDIA",
    "AAPL": "Apple",
    "AMZN": "Amazon",
    "SPCX": "SpaceX",
    "MSFT": "Microsoft",
    "AMD": "Advanced Micro Devices",
    "META": "Meta Platforms",
    "ORCL": "Oracle",
    "NFLX": "Netflix",
    "QQQ": "Nasdaq-100 ETF",
    "IWM": "iShares Russell 2000 ETF",
    "MU": "Micron Technology",
    "TSLA": "Tesla",
}

# auto = try live (yfinance) and fall back to mock on failure; live = never mock; mock = offline only
DATA_MODE = _env("DATA_MODE", "auto").lower()

DB_PATH = Path(_env("DB_PATH", str(BASE_DIR / "data" / "options_insight.db")))

# Rate-limit protection for free sources
MAX_EXPIRATIONS = int(_env("MAX_EXPIRATIONS", "5"))
MAX_DAYS_TO_EXPIRY = int(_env("MAX_DAYS_TO_EXPIRY", "60"))
CHAIN_CACHE_TTL_SEC = int(_env("CHAIN_CACHE_TTL_SEC", str(15 * 60)))
QUOTE_CACHE_TTL_SEC = int(_env("QUOTE_CACHE_TTL_SEC", str(5 * 60)))
EARNINGS_CACHE_TTL_SEC = int(_env("EARNINGS_CACHE_TTL_SEC", str(12 * 3600)))
NEWS_INTERVAL_MIN = int(_env("NEWS_INTERVAL_MIN", "60"))

# Market assumptions
RISK_FREE_RATE = float(_env("RISK_FREE_RATE", "0.04"))
UNUSUAL_VOL_OI_RATIO = float(_env("UNUSUAL_VOL_OI_RATIO", "2.0"))
UNUSUAL_MIN_VOLUME = int(_env("UNUSUAL_MIN_VOLUME", "500"))
EARNINGS_WARNING_DAYS = int(_env("EARNINGS_WARNING_DAYS", "7"))

# Zero-cost AI chain: Ollama -> Gemini free tier -> local keyword scoring
OLLAMA_URL = _env("OLLAMA_URL", "http://localhost:11434")
OLLAMA_MODEL = _env("OLLAMA_MODEL", "llama3.1:8b")
GEMINI_API_KEY = _env("GEMINI_API_KEY", "")
GEMINI_MODEL = _env("GEMINI_MODEL", "gemini-2.0-flash")
AI_MAX_ITEMS_PER_RUN = int(_env("AI_MAX_ITEMS_PER_RUN", "40"))

# Optional free-tier keys
FINNHUB_API_KEY = _env("FINNHUB_API_KEY", "")

# Generic client name; set your own contact here if SEC asks for one.
HTTP_USER_AGENT = _env("HTTP_USER_AGENT", "OptionsInsight/0.1 (personal research tool)")

ENABLE_SCHEDULER = _env("ENABLE_SCHEDULER", "1") == "1"
CORS_ORIGINS = [o.strip() for o in _env("CORS_ORIGINS", "*").split(",") if o.strip()]

# Shared secret for a hosted deployment. Empty = open (local use). Clients send it as X-Access-Code.
ACCESS_CODE = _env("ACCESS_CODE", "")

# Paper-trading positions go to Turso (hosted SQLite) when set; otherwise the local SQLite file.
TURSO_DATABASE_URL = _env("TURSO_DATABASE_URL", "")
TURSO_AUTH_TOKEN = _env("TURSO_AUTH_TOKEN", "")
