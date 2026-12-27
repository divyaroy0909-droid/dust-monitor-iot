"""Settings — read from the repo-root .env (same file the Node backend uses)."""
import os
from pathlib import Path

from dotenv import load_dotenv

APP_DIR = Path(__file__).resolve().parent
AI_DIR = APP_DIR.parent
REPO_ROOT = AI_DIR.parent

load_dotenv(REPO_ROOT / ".env")
load_dotenv(AI_DIR / ".env")

# ---- MongoDB (readings the web app stored) --------------------------
MONGODB_URI = os.getenv("MONGODB_URI", "mongodb://localhost:27017/dust_monitor")

# ---- Groq (the LLM) --------------------------------------------------
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")

# ---- AstraDB (summaries, alerts, chat messages) ----------------------
# accept both our names and the ones Astra's own docs use
def _env(*names: str) -> str:
    for name in names:
        value = (os.getenv(name) or "").strip().strip('"').strip("'")
        if value:
            return value
    return ""


ASTRADB_API_KEY = _env("ASTRADB_API_KEY", "ASTRA_DB_APPLICATION_TOKEN")
ASTRADB_ENDPOINT = _env("ASTRADB_ENDPOINT", "ASTRA_DB_API_ENDPOINT")
ASTRADB_KEYSPACE = _env("ASTRADB_KEYSPACE", "ASTRA_DB_KEYSPACE") or "default_keyspace"

# ---- Service ---------------------------------------------------------
AI_PORT = int(os.getenv("AI_PORT", "8000"))
FRONTEND_ORIGIN = os.getenv("FRONTEND_ORIGIN", "http://localhost:5173")

# compliance loop
COMPLIANCE_INTERVAL_SEC = int(os.getenv("COMPLIANCE_INTERVAL_SEC", "20"))
COMPLIANCE_WINDOW_MIN = int(os.getenv("COMPLIANCE_WINDOW_MIN", "1"))
LLM_COOLDOWN_SEC = int(os.getenv("LLM_COOLDOWN_SEC", "300"))

# web search for the chatbot (off by default if no internet)
WEB_SEARCH_ENABLED = os.getenv("WEB_SEARCH_ENABLED", "1") not in ("0", "false", "False")
