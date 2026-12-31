from __future__ import annotations

import argparse
import sys
from pathlib import Path

WORKER_DIR = Path(__file__).resolve().parent
ROOT_DIR = WORKER_DIR.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from worker import itviec_scraper, jobsgo_scraper, matcher, notifier, scraper


def _configure_stdio() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")


def run_pipeline(
    results_wanted: int | None = None,
    hours_old: int | None = None,
    extra_limit: int | None = None,
    match_limit: int | None = None,
    skip_scrape: bool = False,
    skip_match: bool = False,
    skip_notify: bool = False,
) -> dict:
    _configure_stdio()
    results: dict = {}

    if not skip_scrape:
        print("=== [1/3] Running Scrapers (LinkedIn/Indeed + JobsGO + ITviec) ===")
        scrape_results: dict = {}

        # Source group 1: LinkedIn & Indeed (python-jobspy)
        try:
            scrape_results["jobspy"] = scraper.run_scraper(
                results_wanted=results_wanted,
                hours_old=hours_old,
            )
        except Exception as exc:
            print(f"[WARN] LinkedIn/Indeed scraper failed (continuing): {exc}", file=sys.stderr)
            scrape_results["jobspy"] = {"status": "error", "error": str(exc)}

        # Source 2: JobsGO
        try:
            scrape_results["jobsgo"] = jobsgo_scraper.run_jobsgo_scraper(
                limit=extra_limit,
            )
        except Exception as exc:
            print(f"[WARN] JobsGO scraper failed (continuing): {exc}", file=sys.stderr)
            scrape_results["jobsgo"] = {"status": "error", "error": str(exc)}

        # Source 3: ITviec
        try:
            scrape_results["itviec"] = itviec_scraper.run_itviec_scraper(
                limit=extra_limit,
            )
        except Exception as exc:
            print(f"[WARN] ITviec scraper failed (continuing): {exc}", file=sys.stderr)
            scrape_results["itviec"] = {"status": "error", "error": str(exc)}

        results["scraper"] = scrape_results
    else:
        print("=== [1/3] Scraper skipped ===")

    if not skip_match:
        print("=== [2/3] Running Gemini Matcher ===")
        try:
            results["matcher"] = matcher.run_matcher(limit=match_limit)
        except Exception as exc:
            print(f"[WARN] Matcher failed (continuing to notifier): {exc}", file=sys.stderr)
            results["matcher"] = {"status": "error", "error": str(exc)}
    else:
        print("=== [2/3] Matcher skipped ===")

    if not skip_notify:
        print("=== [3/3] Running Telegram Notifier ===")
        try:
            results["notifier"] = notifier.run_notifier()
        except Exception as exc:
            print(f"[WARN] Notifier failed: {exc}", file=sys.stderr)
            results["notifier"] = {"status": "error", "error": str(exc)}
    else:
        print("=== [3/3] Notifier skipped ===")

    print("=== Pipeline Complete ===")
    return results


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run full AI Job Hunter pipeline: scrapers -> matcher -> notifier."
    )
    parser.add_argument("--results-wanted", type=int, default=None)
    parser.add_argument("--hours-old", type=int, default=None)
    parser.add_argument("--extra-limit", type=int, default=None)
    parser.add_argument("--match-limit", type=int, default=None)
    parser.add_argument("--skip-scrape", action="store_true")
    parser.add_argument("--skip-match", action="store_true")
    parser.add_argument("--skip-notify", action="store_true")
    args = parser.parse_args()

    run_pipeline(
        results_wanted=args.results_wanted,
        hours_old=args.hours_old,
        extra_limit=args.extra_limit,
        match_limit=args.match_limit,
        skip_scrape=args.skip_scrape,
        skip_match=args.skip_match,
        skip_notify=args.skip_notify,
    )


if __name__ == "__main__":
    main()
