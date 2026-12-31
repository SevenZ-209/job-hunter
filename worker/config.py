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

# Extra Vietnam job sources (scraped by dedicated modules)
JOBSGO_SEARCH_URLS = [
    "https://jobsgo.vn/viec-lam-it-phan-mem-tai-ho-chi-minh.html?q=intern",
    "https://jobsgo.vn/viec-lam-it-phan-mem-tai-ho-chi-minh.html?q=fresher",
    "https://jobsgo.vn/viec-lam-tai-ho-chi-minh.html?q=backend+intern",
    "https://jobsgo.vn/viec-lam-tai-ho-chi-minh.html?q=qa+qc+intern",
]
JOBSGO_MAX_RESULTS = 20

ITVIEC_SEARCH_SLUGS = [
    "intern",
    "fresher",
    "trainee",
]
ITVIEC_MAX_RESULTS = 20
ITVIEC_MAX_PAGES = 2

SCRAPER_DELAY_MIN_SECONDS = 2.0
SCRAPER_DELAY_MAX_SECONDS = 4.5

HCMC_LOCATION_KEYWORDS = [
    "ho chi minh",
    "hồ chí minh",
    "hcm",
    "tp.hcm",
    "tp hcm",
    "tphcm",
    "saigon",
    "sài gòn",
    "thủ đức",
    "thu duc",
]

IT_TITLE_KEYWORDS = [
    "it ",
    " it",
    "software",
    "developer",
    "engineer",
    "backend",
    "back-end",
    "frontend",
    "front-end",
    "full stack",
    "full-stack",
    "fullstack",
    "java",
    "python",
    "node",
    "react",
    "next",
    "typescript",
    "javascript",
    "dotnet",
    ".net",
    "c#",
    "c++",
    "golang",
    "php",
    "mobile",
    "android",
    "ios",
    "flutter",
    "qa",
    "qc",
    "tester",
    "testing",
    "automation",
    "devops",
    "cloud",
    "security",
    "data",
    "ai",
    "ml",
    "machine learning",
    "database",
    "sql",
    "web",
    "lập trình",
    "kiểm thử",
    "phần mềm",
    "công nghệ thông tin",
    "hệ thống",
    "system",
    "network",
    "erp",
    "sap",
]

INTERN_FRESHER_KEYWORDS = [
    "intern",
    "fresher",
    "trainee",
    "thực tập",
    "thuc tap",
    "mới ra trường",
    "entry",
    "junior",
]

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
