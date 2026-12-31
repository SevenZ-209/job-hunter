from __future__ import annotations

import argparse
import hashlib
import sys
import time
from datetime import date, datetime
from typing import Any
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

import pandas as pd
import psycopg2
from jobspy import scrape_jobs

try:
    from worker import config
except ImportError:
    import config


def _configure_stdio() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")


def _is_missing(value: Any) -> bool:
    if value is None:
        return True
    try:
        missing = pd.isna(value)
        if isinstance(missing, bool):
            return missing
    except (TypeError, ValueError):
        pass
    return False


def clean_str(value: Any, max_len: int | None = None) -> str | None:
    if _is_missing(value):
        return None
    text = str(value).strip()
    if not text or text.lower() in {"nan", "none", "nat", "null"}:
        return None
    if max_len is not None and len(text) > max_len:
        return text[:max_len]
    return text


def clean_posted_at(value: Any) -> datetime | None:
    if _is_missing(value):
        return None
    if isinstance(value, pd.Timestamp):
        if pd.isna(value):
            return None
        dt = value.to_pydatetime()
        return dt.replace(tzinfo=None) if dt.tzinfo else dt
    if isinstance(value, datetime):
        return value.replace(tzinfo=None) if value.tzinfo else value
    if isinstance(value, date):
        return datetime(value.year, value.month, value.day)
    if isinstance(value, str):
        parsed = pd.to_datetime(value, errors="coerce")
        if pd.isna(parsed):
            return None
        dt = parsed.to_pydatetime()
        return dt.replace(tzinfo=None) if dt.tzinfo else dt
    return None


def is_excluded_title(title: str) -> tuple[bool, str | None]:
    lowered = title.lower()
    for keyword in config.EXCLUDED_TITLE_KEYWORDS:
        if keyword.lower() in lowered:
            return True, keyword
    return False, None


def normalize_url_for_id(source: str, url: str) -> str:
    parsed = urlparse(url.strip())
    scheme = parsed.scheme.lower() or "https"
    netloc = parsed.netloc.lower()
    path = parsed.path.rstrip("/")

    if source in {"linkedin", "itviec", "jobsgo"}:
        return urlunparse((scheme, netloc, path, "", "", ""))

    if source == "indeed":
        qs = parse_qs(parsed.query)
        if "jk" in qs and qs["jk"]:
            query = urlencode({"jk": qs["jk"][0]})
            return urlunparse((scheme, netloc, path, "", query, ""))

    return urlunparse((scheme, netloc, path, "", parsed.query, ""))


def build_external_id(source: str, job_url: str | None, raw_id: str | None) -> str | None:
    if job_url:
        normalized = normalize_url_for_id(source, job_url)
        if len(normalized) <= 255:
            return normalized
        if raw_id:
            candidate = f"{source}:{raw_id}"
            if len(candidate) <= 255:
                return candidate
        digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
        return f"{source}:sha256:{digest}"

    if raw_id:
        candidate = f"{source}:{raw_id}"
        return candidate[:255]

    return None


def extract_job_record(row: pd.Series, fallback_site: str) -> dict[str, Any] | None:
    source = (clean_str(row.get("site"), max_len=50) or fallback_site).lower()[:50]
    title = clean_str(row.get("title"), max_len=255)
    job_url = clean_str(row.get("job_url")) or clean_str(row.get("job_url_direct"))
    raw_id = clean_str(row.get("id"))

    if not title or not job_url:
        return None

    external_id = build_external_id(source, job_url, raw_id)
    if not external_id:
        return None

    return {
        "source": source,
        "external_id": external_id,
        "title": title,
        "company": clean_str(row.get("company"), max_len=255),
        "location": clean_str(row.get("location"), max_len=255),
        "url": job_url,
        "description": clean_str(row.get("description")),
        "posted_at": clean_posted_at(row.get("date_posted")),
    }


def get_existing_external_ids(source: str | None = None) -> set[str]:
    db_url = config.get_database_url(prefer_unpooled=False)
    with psycopg2.connect(db_url) as conn:
        with conn.cursor() as cur:
            if source:
                cur.execute(
                    "SELECT external_id FROM jobs WHERE source = %s;",
                    (source,),
                )
            else:
                cur.execute("SELECT external_id FROM jobs;")
            return {str(row[0]) for row in cur.fetchall()}


def save_jobs_to_db(
    candidates: list[dict[str, Any]],
) -> tuple[list[tuple[int, str, str, str | None, str | None]], int]:
    inserted_rows: list[tuple[int, str, str, str | None, str | None]] = []
    db_duplicates = 0

    if not candidates:
        return inserted_rows, db_duplicates

    db_url = config.get_database_url(prefer_unpooled=False)
    with psycopg2.connect(db_url) as conn:
        with conn.cursor() as cur:
            for job in candidates:
                cur.execute(
                    """
                    INSERT INTO jobs (
                        source, external_id, title, company,
                        location, url, description, posted_at
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (external_id) DO NOTHING
                    RETURNING id, source, title, company, location;
                    """,
                    (
                        job["source"],
                        job["external_id"],
                        job["title"],
                        job["company"],
                        job["location"],
                        job["url"],
                        job["description"],
                        job["posted_at"],
                    ),
                )
                inserted = cur.fetchone()
                if inserted:
                    inserted_rows.append(inserted)
                else:
                    db_duplicates += 1
        conn.commit()

    return inserted_rows, db_duplicates


def is_hcmc_location(location: str | None) -> bool:
    if not location:
        return True
    lowered = location.lower()
    return any(kw in lowered for kw in config.HCMC_LOCATION_KEYWORDS)


def is_it_related(title: str, extra_text: str = "") -> bool:
    combined = f" {title} {extra_text} ".lower()
    return any(kw in combined for kw in config.IT_TITLE_KEYWORDS)


def is_intern_or_fresher(title: str, extra_text: str = "") -> bool:
    combined = f"{title} {extra_text}".lower()
    return any(kw in combined for kw in config.INTERN_FRESHER_KEYWORDS)


def scrape_term_site(
    search_term: str,
    site: str,
    results_wanted: int,
    hours_old: int,
) -> pd.DataFrame:
    kwargs: dict[str, Any] = {
        "site_name": [site],
        "search_term": search_term,
        "location": config.LOCATION,
        "results_wanted": results_wanted,
        "hours_old": hours_old,
        "country_indeed": config.COUNTRY_INDEED,
        "verbose": 0,
    }
    if site == "linkedin":
        kwargs["fetch_description"] = True

    df = scrape_jobs(**kwargs)
    return df if isinstance(df, pd.DataFrame) else pd.DataFrame()


def run_scraper(
    results_wanted: int | None = None,
    hours_old: int | None = None,
) -> dict[str, Any]:
    _configure_stdio()

    limit = results_wanted if results_wanted is not None else config.RESULTS_WANTED
    max_age_hours = hours_old if hours_old is not None else config.HOURS_OLD

    print(
        f"[Scraper] Start scanning {len(config.SEARCH_TERMS)} terms across "
        f"{', '.join(config.SITES)} | location='{config.LOCATION}' | "
        f"hours_old={max_age_hours} | results_wanted={limit}"
    )

    total_fetched = 0
    filtered_out = 0
    invalid_skipped = 0
    in_batch_duplicates = 0
    errors: list[str] = []

    candidates: list[dict[str, Any]] = []
    seen_external_ids: set[str] = set()

    for term in config.SEARCH_TERMS:
        for site in config.SITES:
            try:
                df = scrape_term_site(
                    search_term=term,
                    site=site,
                    results_wanted=limit,
                    hours_old=max_age_hours,
                )
            except Exception as exc:
                msg = f"Failed scraping term='{term}' on site='{site}': {exc}"
                print(f"  [WARN] {msg}", file=sys.stderr)
                errors.append(msg)
                continue

            row_count = len(df)
            total_fetched += row_count
            print(f"  [OK] term='{term}' | site='{site}' -> fetched {row_count} jobs")

            if row_count == 0:
                continue

            for _, row in df.iterrows():
                record = extract_job_record(row, fallback_site=site)
                if record is None:
                    invalid_skipped += 1
                    continue

                excluded, _ = is_excluded_title(record["title"])
                if excluded:
                    filtered_out += 1
                    continue

                if record["external_id"] in seen_external_ids:
                    in_batch_duplicates += 1
                    continue

                seen_external_ids.add(record["external_id"])
                candidates.append(record)

            time.sleep(1)

    inserted_rows, db_duplicates = save_jobs_to_db(candidates)

    total_duplicates = in_batch_duplicates + db_duplicates
    summary = {
        "total_fetched": total_fetched,
        "filtered_out": filtered_out,
        "invalid_skipped": invalid_skipped,
        "duplicates_skipped": total_duplicates,
        "inserted_count": len(inserted_rows),
        "errors_count": len(errors),
        "sample_inserted": inserted_rows[:8],
    }

    print("\n================ SCRAPER SUMMARY ================")
    print(f"Total jobs fetched (raw):        {summary['total_fetched']}")
    print(f"Excluded by Hard Filter:         {summary['filtered_out']}")
    print(f"Invalid rows skipped:            {summary['invalid_skipped']}")
    print(f"Duplicates skipped (batch + DB): {summary['duplicates_skipped']}")
    print(f"New jobs saved to Neon:          {summary['inserted_count']}")
    print(f"Scrape errors (handled):         {summary['errors_count']}")

    if inserted_rows:
        print("\nSample newly saved jobs:")
        for job_id, source, title, company, location in inserted_rows[:8]:
            comp_str = company or "Unknown company"
            loc_str = location or "Unknown location"
            print(f"  - #{job_id} [{source}] {title} — {comp_str} ({loc_str})")
    elif candidates:
        print("\nNo brand-new jobs inserted (all matching jobs already exist in Neon). Sample fetched:")
        for job in candidates[:5]:
            print(
                f"  - [{job['source']}] {job['title']} — "
                f"{job['company'] or 'Unknown company'} ({job['location'] or 'Unknown location'})"
            )
    print("=================================================\n")

    return summary


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Scrape IT Intern/Fresher jobs in HCMC and save to Neon Postgres."
    )
    parser.add_argument(
        "--results-wanted",
        type=int,
        default=None,
        help=f"Max results per search term per site (default from config.py: {config.RESULTS_WANTED}).",
    )
    parser.add_argument(
        "--hours-old",
        type=int,
        default=None,
        help=f"Max job posting age in hours (default from config.py: {config.HOURS_OLD}).",
    )
    args = parser.parse_args()
    run_scraper(results_wanted=args.results_wanted, hours_old=args.hours_old)


if __name__ == "__main__":
    main()
