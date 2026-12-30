from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent
ENV_PATH = ROOT_DIR / ".env"

load_dotenv(dotenv_path=ENV_PATH)

LOCATION = "Ho Chi Minh City, Vietnam"
COUNTRY_INDEED = "Vietnam"

SEARCH_TERMS = [
    "Backend Intern",
    "Java Intern",
    "Full Stack Intern",
    "Software Engineer Intern",
    "QA QC Intern",
    "Software Tester Intern",
    "QA Automation Intern",
    "Manual Tester Intern",
    "Java Spring Boot Intern",
    "Python Backend Intern",
]

SITES = ["linkedin", "indeed"]
HOURS_OLD = 168
RESULTS_WANTED = 20

EXCLUDED_TITLE_KEYWORDS = [
    "senior",
    "lead",
    "manager",
    "principal",
    "architect",
    "middle",
    "mid-level",
    "director",
    "head of",
    "3+ years",
    "5+ years",
    "chemical",
    "chemistry",
    "agriculture",
    "minerals",
    "oil gas",
    "garment",
    "textile",
    "food safety",
    "pharma",
    "tiếng thái",
    "thẩm định hồ sơ",
    "sales",
    "marketing",
    "accounting",
    "recruitment",
    "hr intern",
]

GEMINI_MODEL = (os.getenv("GEMINI_MODEL") or "gemini-2.5-flash").strip() or "gemini-2.5-flash"


def _parse_int_env(name: str, default: int) -> int:
    raw = (os.getenv(name) or "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


MATCH_THRESHOLD = _parse_int_env("MATCH_THRESHOLD", 75)
MATCH_REQUEST_DELAY_SECONDS = 2


def get_database_url(prefer_unpooled: bool = False) -> str:
    if prefer_unpooled:
        url = os.getenv("DATABASE_URL_UNPOOLED") or os.getenv("DATABASE_URL")
    else:
        url = os.getenv("DATABASE_URL") or os.getenv("DATABASE_URL_UNPOOLED")
    if not url:
        raise RuntimeError(
            "Missing DATABASE_URL in environment or root .env file."
        )
    return url


def get_gemini_api_key() -> str | None:
    key = (os.getenv("GEMINI_API_KEY") or "").strip()
    return key or None


def get_telegram_config() -> tuple[str | None, str | None]:
    token = (os.getenv("TELEGRAM_BOT_TOKEN") or "").strip() or None
    chat_id = (os.getenv("TELEGRAM_CHAT_ID") or "").strip() or None
    return token, chat_id
