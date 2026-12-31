from __future__ import annotations

import argparse
import json
import random
import re
import sys
import time
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

WORKER_DIR = Path(__file__).resolve().parent
ROOT_DIR = WORKER_DIR.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

try:
    from worker import config, scraper
except ImportError:
    import config
    import scraper


SOURCE_NAME = "jobsgo"
BASE_URL = "https://jobsgo.vn"

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "vi-VN,vi;q=0.9,en-US;q=0.8,en;q=0.7",
}

BLOCK_TITLE_MARKERS = (
    "just a moment",
    "attention required",
    "access denied",
    "verify you are human",
    "cloudflare",
)

BLOCK_BODY_MARKERS = (
    "cf-browser-verification",
    "challenges.cloudflare.com",
    "__cf_chl_opt",
    "cf-turnstile",
    "g-recaptcha",
    "h-captcha",
)


class BotBlockedError(RuntimeError):
    """Raised when JobsGO responds with Cloudflare / CAPTCHA / anti-bot gate."""


def _polite_sleep() -> None:
    time.sleep(
        random.uniform(
            config.SCRAPER_DELAY_MIN_SECONDS,
            config.SCRAPER_DELAY_MAX_SECONDS,
        )
    )


def _detect_bot_block(resp: requests.Response) -> str | None:
    soup = BeautifulSoup(resp.text[:8000], "html.parser")
    page_title = (soup.title.string.strip() if soup.title and soup.title.string else "").lower()
    lower_body = resp.text[:20000].lower()

    if any(marker in page_title for marker in BLOCK_TITLE_MARKERS):
        return (
            f"HTTP {resp.status_code} Cloudflare/anti-bot challenge "
            f"(title='{page_title}')"
        )

    if resp.status_code in (403, 429, 503):
        server = resp.headers.get("server", "")
        if "cloudflare" in server.lower() or any(m in lower_body for m in BLOCK_BODY_MARKERS):
            return (
                f"HTTP {resp.status_code} blocked by Cloudflare/bot protection "
                f"(server='{server}')"
            )
        return f"HTTP {resp.status_code} access blocked by JobsGO"

    if any(marker in lower_body for marker in BLOCK_BODY_MARKERS) and len(resp.text) < 30000:
        return "Cloudflare/CAPTCHA challenge page detected"

    return None


def _fetch_html(session: requests.Session, url: str) -> str:
    resp = session.get(url, headers=DEFAULT_HEADERS, timeout=20)
    block_reason = _detect_bot_block(resp)
    if block_reason:
        raise BotBlockedError(block_reason)
    resp.raise_for_status()
    return resp.text


def _extract_json_ld_job(soup: BeautifulSoup) -> dict[str, Any] | None:
    for script in soup.find_all("script", type="application/ld+json"):
        raw = (script.string or "").strip()
        if not raw:
            continue
        try:
            data = json.loads(raw)
        except ValueError:
            continue
        items = data if isinstance(data, list) else [data]
        for item in items:
            if isinstance(item, dict) and item.get("@type") == "JobPosting":
                return item
    return None


def _html_to_text(raw_html: str | None) -> str | None:
    if not raw_html:
        return None
    soup = BeautifulSoup(raw_html, "html.parser")
    text = soup.get_text("\n", strip=True)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return scraper.clean_str(text)


def _parse_listing_links(html: str) -> list[dict[str, str | None]]:
    soup = BeautifulSoup(html, "html.parser")
    items: list[dict[str, str | None]] = []
    seen_urls: set[str] = set()

    for a in soup.find_all("a", href=True):
        href = str(a["href"]).strip()
        if "/viec-lam/" not in href or not href.endswith(".html"):
            continue
        full_url = urljoin(BASE_URL, href)
        canonical = scraper.normalize_url_for_id(SOURCE_NAME, full_url)
        if canonical in seen_urls:
            continue

        title = scraper.clean_str(a.get_text(" ", strip=True), max_len=255)
        if not title or len(title) < 4:
            continue

        card = a.find_parent(["article", "div", "li"])
        card_text = card.get_text(" ", strip=True) if card else ""
        seen_urls.add(canonical)
        items.append(
            {
                "title": title,
                "url": canonical,
                "card_text": card_text,
            }
        )

    return items


def _parse_detail_page(url: str, html: str, fallback_title: str) -> dict[str, Any] | None:
    soup = BeautifulSoup(html, "html.parser")
    ld = _extract_json_ld_job(soup)

    title = fallback_title
    company: str | None = None
    location: str | None = None
    description: str | None = None
    posted_at = None

    if ld:
        title = scraper.clean_str(ld.get("title"), max_len=255) or title
        org = ld.get("hiringOrganization")
        if isinstance(org, dict):
            company = scraper.clean_str(org.get("name"), max_len=255)
        elif isinstance(org, str):
            company = scraper.clean_str(org, max_len=255)

        job_loc = ld.get("jobLocation")
        if isinstance(job_loc, list) and job_loc:
            job_loc = job_loc[0]
        if isinstance(job_loc, dict):
            addr = job_loc.get("address")
            if isinstance(addr, dict):
                parts = [
                    scraper.clean_str(addr.get("addressLocality")),
                    scraper.clean_str(addr.get("addressRegion")),
                ]
                location = scraper.clean_str(", ".join(p for p in parts if p), max_len=255)

        description = _html_to_text(ld.get("description"))
        posted_at = scraper.clean_posted_at(ld.get("datePosted"))

    if not description:
        desc_el = soup.select_one(".job-detail, .content-group, #job-description, main")
        if desc_el:
            description = scraper.clean_str(desc_el.get_text("\n", strip=True))

    external_id = scraper.build_external_id(SOURCE_NAME, url, None)
    if not title or not external_id:
        return None

    return {
        "site": SOURCE_NAME,
        "source": SOURCE_NAME,
        "external_id": external_id,
        "title": title,
        "company": company,
        "location": location or "Ho Chi Minh City, Vietnam",
        "url": url,
        "description": description,
        "posted_at": posted_at,
    }


def run_jobsgo_scraper(
    limit: int | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    scraper._configure_stdio()

    max_jobs = limit if limit is not None else config.JOBSGO_MAX_RESULTS
    print(f"[JobsGO] Start scanning JobsGO (HCMC IT Intern/Fresher, max_jobs={max_jobs})...")

    session = requests.Session()
    existing_ids: set[str] = set()
    if not dry_run:
        try:
            existing_ids = scraper.get_existing_external_ids(source=SOURCE_NAME)
        except Exception as exc:
            print(f"  [WARN] Could not preload existing JobsGO IDs: {exc}", file=sys.stderr)

    total_fetched = 0
    filtered_out = 0
    duplicates_skipped = 0
    blocked_reason: str | None = None
    errors: list[str] = []

    candidates: list[dict[str, Any]] = []
    seen_external_ids: set[str] = set()

    for idx, search_url in enumerate(config.JOBSGO_SEARCH_URLS):
        if len(candidates) >= max_jobs:
            break
        if idx > 0:
            _polite_sleep()

        try:
            listing_html = _fetch_html(session, search_url)
        except BotBlockedError as exc:
            blocked_reason = str(exc)
            print(
                f"  [BLOCKED] JobsGO chặn bot/Cloudflare tại {search_url}: {blocked_reason}. "
                "Dừng nguồn JobsGO ngay (không bypass).",
                file=sys.stderr,
            )
            break
        except Exception as exc:
            msg = f"Failed fetching {search_url}: {exc}"
            print(f"  [WARN] {msg}", file=sys.stderr)
            errors.append(msg)
            continue

        links = _parse_listing_links(listing_html)
        total_fetched += len(links)
        print(f"  [OK] {search_url} -> found {len(links)} links")

        for item in links:
            if len(candidates) >= max_jobs:
                break

            title = item["title"] or ""
            url = item["url"] or ""
            card_text = item["card_text"] or ""

            excluded, _ = scraper.is_excluded_title(title)
            if excluded or not scraper.is_it_related(title, card_text):
                filtered_out += 1
                continue
            if not scraper.is_hcmc_location(card_text):
                filtered_out += 1
                continue

            ext_id = scraper.build_external_id(SOURCE_NAME, url, None)
            if not ext_id or ext_id in seen_external_ids or ext_id in existing_ids:
                duplicates_skipped += 1
                continue

            _polite_sleep()
            try:
                detail_html = _fetch_html(session, url)
            except BotBlockedError as exc:
                blocked_reason = str(exc)
                print(
                    f"  [BLOCKED] JobsGO chặn bot/Cloudflare tại {url}: {blocked_reason}. "
                    "Dừng nguồn JobsGO ngay (không bypass).",
                    file=sys.stderr,
                )
                break
            except Exception as exc:
                msg = f"Failed detail {url}: {exc}"
                print(f"  [WARN] {msg}", file=sys.stderr)
                errors.append(msg)
                continue

            record = _parse_detail_page(url, detail_html, fallback_title=title)
            if not record or not scraper.is_hcmc_location(record["location"]):
                filtered_out += 1
                continue

            seen_external_ids.add(record["external_id"])
            candidates.append(record)

        if blocked_reason:
            break

    inserted_rows: list[tuple[int, str, str, str | None, str | None]] = []
    db_duplicates = 0
    if not dry_run and candidates:
        inserted_rows, db_duplicates = scraper.save_jobs_to_db(candidates)

    summary = {
        "source": SOURCE_NAME,
        "status": "blocked" if blocked_reason else "ok",
        "blocked_reason": blocked_reason,
        "total_fetched": total_fetched,
        "filtered_out": filtered_out,
        "duplicates_skipped": duplicates_skipped + db_duplicates,
        "collected_count": len(candidates),
        "inserted_count": len(inserted_rows),
        "errors_count": len(errors),
        "sample_inserted": inserted_rows[:5],
    }

    print("\n================ JOBSGO SUMMARY =================")
    print(f"Status:                          {summary['status']}")
    if blocked_reason:
        print(f"Block reason:                    {blocked_reason}")
    print(f"Listing links fetched:           {summary['total_fetched']}")
    print(f"Excluded by filter:              {summary['filtered_out']}")
    print(f"Duplicates skipped:              {summary['duplicates_skipped']}")
    print(f"Valid jobs collected:            {summary['collected_count']}")
    print(f"New jobs saved to Neon:          {summary['inserted_count']}")
    if inserted_rows:
        print("\nSample newly saved JobsGO jobs:")
        for job_id, source, title, company, location in inserted_rows[:5]:
            print(f"  - #{job_id} [{source}] {title} — {company or 'Unknown'} ({location or 'HCMC'})")
    print("=================================================\n")

    return summary


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Scrape IT Intern/Fresher jobs in HCMC from JobsGO."
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help=f"Max jobs to collect (default: {config.JOBSGO_MAX_RESULTS}).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Scrape and print results without writing to Neon.",
    )
    args = parser.parse_args()
    run_jobsgo_scraper(limit=args.limit, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
