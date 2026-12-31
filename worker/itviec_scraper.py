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


SOURCE_NAME = "itviec"
BASE_URL = "https://itviec.com"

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

# Extra non-IT / creative titles occasionally posted on ITviec
ITVIEC_EXTRA_EXCLUDED = (
    "artist",
    "designer",
    "content",
    "copywriter",
    "recruiter",
    "talent acquisition",
    "accountant",
    "business development",
    "sales",
    "marketing",
)


class BotBlockedError(RuntimeError):
    """Raised when ITviec responds with Cloudflare / CAPTCHA / anti-bot gate."""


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
    lower_head = resp.text[:15000].lower()

    if any(marker in page_title for marker in BLOCK_TITLE_MARKERS):
        return (
            f"HTTP {resp.status_code} Cloudflare/anti-bot challenge "
            f"(title='{page_title}')"
        )

    if resp.status_code in (403, 429, 503):
        server = resp.headers.get("server", "")
        return f"HTTP {resp.status_code} blocked by ITviec/Cloudflare (server='{server}')"

    if (
        len(resp.text) < 25000
        and any(m in lower_head for m in ("cf-browser-verification", "__cf_chl_opt", "challenges.cloudflare.com"))
    ):
        return "Cloudflare challenge page detected"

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


def _is_relevant_itviec_title(title: str) -> bool:
    excluded, _ = scraper.is_excluded_title(title)
    if excluded:
        return False
    lowered = title.lower()
    if any(kw in lowered for kw in ITVIEC_EXTRA_EXCLUDED):
        return False
    return True


def _parse_listing_cards(html: str) -> list[dict[str, str | None]]:
    soup = BeautifulSoup(html, "html.parser")
    results: list[dict[str, str | None]] = []
    seen_urls: set[str] = set()

    for h3 in soup.select('h3[data-search--job-selection-target="jobTitle"]'):
        raw_url = h3.get("data-url")
        if not raw_url:
            link = h3.find("a", href=True)
            raw_url = link["href"] if link else None
        if not raw_url:
            continue

        full_url = urljoin(BASE_URL, str(raw_url).strip())
        canonical_url = scraper.normalize_url_for_id(SOURCE_NAME, full_url)
        if canonical_url in seen_urls:
            continue

        title = scraper.clean_str(h3.get_text(" ", strip=True), max_len=255)
        if not title:
            continue

        card = h3.find_parent(class_="job-card")
        card_text = card.get_text(" | ", strip=True) if card else ""

        company: str | None = None
        if card:
            company_link = card.select_one('a[href*="/companies/"]')
            if company_link:
                company = scraper.clean_str(company_link.get_text(" ", strip=True), max_len=255)

        seen_urls.add(canonical_url)
        results.append(
            {
                "title": title,
                "url": canonical_url,
                "company": company,
                "card_text": card_text,
            }
        )

    return results


def _parse_detail_page(
    url: str,
    html: str,
    fallback_title: str,
    fallback_company: str | None,
) -> dict[str, Any] | None:
    soup = BeautifulSoup(html, "html.parser")
    ld = _extract_json_ld_job(soup)

    title = fallback_title
    company = fallback_company
    location: str | None = None
    description: str | None = None
    posted_at = None

    if ld:
        title = scraper.clean_str(ld.get("title"), max_len=255) or title

        org = ld.get("hiringOrganization")
        if isinstance(org, dict):
            company = scraper.clean_str(org.get("name"), max_len=255) or company
        elif isinstance(org, str):
            company = scraper.clean_str(org, max_len=255) or company

        job_loc = ld.get("jobLocation")
        locations_list = job_loc if isinstance(job_loc, list) else ([job_loc] if isinstance(job_loc, dict) else [])
        loc_strings: list[str] = []
        for entry in locations_list:
            if not isinstance(entry, dict):
                continue
            addr = entry.get("address")
            if isinstance(addr, dict):
                locality = scraper.clean_str(addr.get("addressLocality"))
                if locality and locality.lower() in {"not available", "n/a", "unknown"}:
                    locality = None
                region = scraper.clean_str(addr.get("addressRegion"))
                parts = [locality, region]
                joined = ", ".join(p for p in parts if p)
                if joined and joined not in loc_strings:
                    loc_strings.append(joined)
        if loc_strings:
            location = scraper.clean_str(" | ".join(loc_strings), max_len=255)

        desc_text = _html_to_text(ld.get("description"))
        skills = ld.get("skills")
        if isinstance(skills, list) and skills:
            skills_str = ", ".join(str(s).strip() for s in skills if str(s).strip())
            if skills_str and desc_text:
                desc_text = f"Skills: {skills_str}\n\n{desc_text}"
            elif skills_str:
                desc_text = f"Skills: {skills_str}"
        description = desc_text
        posted_at = scraper.clean_posted_at(ld.get("datePosted"))

    if not description:
        desc_el = soup.select_one(".job-details__paragraph, .job-details, main")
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


def run_itviec_scraper(
    limit: int | None = None,
    max_pages: int | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    scraper._configure_stdio()

    max_jobs = limit if limit is not None else config.ITVIEC_MAX_RESULTS
    pages_limit = max_pages if max_pages is not None else config.ITVIEC_MAX_PAGES

    print(
        f"[ITviec] Start scanning slugs={config.ITVIEC_SEARCH_SLUGS} "
        f"(HCMC IT Intern/Fresher, max_jobs={max_jobs})..."
    )

    session = requests.Session()
    existing_ids: set[str] = set()
    if not dry_run:
        try:
            existing_ids = scraper.get_existing_external_ids(source=SOURCE_NAME)
        except Exception as exc:
            print(f"  [WARN] Could not preload existing ITviec IDs: {exc}", file=sys.stderr)

    total_fetched = 0
    filtered_out = 0
    duplicates_skipped = 0
    blocked_reason: str | None = None
    errors: list[str] = []

    candidates: list[dict[str, Any]] = []
    seen_external_ids: set[str] = set()
    first_request = True

    for slug in config.ITVIEC_SEARCH_SLUGS:
        if len(candidates) >= max_jobs or blocked_reason:
            break

        for page in range(1, pages_limit + 1):
            if len(candidates) >= max_jobs or blocked_reason:
                break

            listing_url = f"{BASE_URL}/it-jobs/{slug}/ho-chi-minh-hcm"
            if page > 1:
                listing_url = f"{listing_url}?page={page}"

            if not first_request:
                _polite_sleep()
            first_request = False

            try:
                listing_html = _fetch_html(session, listing_url)
            except BotBlockedError as exc:
                blocked_reason = str(exc)
                print(
                    f"  [BLOCKED] ITviec chặn bot/Cloudflare tại {listing_url}: {blocked_reason}. "
                    "Dừng nguồn ITviec ngay (không bypass).",
                    file=sys.stderr,
                )
                break
            except Exception as exc:
                msg = f"Failed fetching {listing_url}: {exc}"
                print(f"  [WARN] {msg}", file=sys.stderr)
                errors.append(msg)
                break

            cards = _parse_listing_cards(listing_html)
            total_fetched += len(cards)
            print(f"  [OK] slug='{slug}' page={page} -> found {len(cards)} cards")

            if not cards:
                break

            for card in cards:
                if len(candidates) >= max_jobs:
                    break

                title = card["title"] or ""
                url = card["url"] or ""
                company = card["company"]
                card_text = card["card_text"] or ""

                if not _is_relevant_itviec_title(title):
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
                        f"  [BLOCKED] ITviec chặn bot/Cloudflare tại {url}: {blocked_reason}. "
                        "Dừng nguồn ITviec ngay (không bypass).",
                        file=sys.stderr,
                    )
                    break
                except Exception as exc:
                    msg = f"Failed detail {url}: {exc}"
                    print(f"  [WARN] {msg}", file=sys.stderr)
                    errors.append(msg)
                    continue

                record = _parse_detail_page(
                    url=url,
                    html=detail_html,
                    fallback_title=title,
                    fallback_company=company,
                )
                if not record:
                    filtered_out += 1
                    continue

                if not scraper.is_hcmc_location(record["location"]):
                    filtered_out += 1
                    continue

                seen_external_ids.add(record["external_id"])
                candidates.append(record)

            # If fewer than 10 cards on page, no next page
            if len(cards) < 10:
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

    print("\n================ ITVIEC SUMMARY =================")
    print(f"Status:                          {summary['status']}")
    if blocked_reason:
        print(f"Block reason:                    {blocked_reason}")
    print(f"Listing cards fetched:           {summary['total_fetched']}")
    print(f"Excluded by filter:              {summary['filtered_out']}")
    print(f"Duplicates skipped:              {summary['duplicates_skipped']}")
    print(f"Valid jobs collected:            {summary['collected_count']}")
    print(f"New jobs saved to Neon:          {summary['inserted_count']}")
    if inserted_rows:
        print("\nSample newly saved ITviec jobs:")
        for job_id, source, title, company, location in inserted_rows[:5]:
            print(f"  - #{job_id} [{source}] {title} — {company or 'Unknown'} ({location or 'HCMC'})")
    print("=================================================\n")

    return summary


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Scrape IT Intern/Fresher jobs in HCMC from ITviec."
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help=f"Max jobs to collect (default: {config.ITVIEC_MAX_RESULTS}).",
    )
    parser.add_argument(
        "--max-pages",
        type=int,
        default=None,
        help=f"Max listing pages per slug (default: {config.ITVIEC_MAX_PAGES}).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Scrape and print results without writing to Neon.",
    )
    args = parser.parse_args()
    run_itviec_scraper(limit=args.limit, max_pages=args.max_pages, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
