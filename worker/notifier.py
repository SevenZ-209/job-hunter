from __future__ import annotations

import argparse
import html
import sys
import time
from pathlib import Path
from typing import Any

import psycopg2
import requests

WORKER_DIR = Path(__file__).resolve().parent
ROOT_DIR = WORKER_DIR.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

try:
    from worker import config
except ImportError:
    import config


def _configure_stdio() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")


def format_telegram_html(
    score: int,
    title: str,
    company: str | None,
    cv_label: str,
    ai_note: str | None,
    url: str,
) -> str:
    safe_title = html.escape(title or "Untitled Role")
    safe_company = html.escape(company or "Unknown Company")
    safe_cv = html.escape(cv_label or "Default CV")
    safe_note = html.escape((ai_note or "").strip())
    safe_url = html.escape(url.strip(), quote=True)

    lines = [
        f"🎯 <b>Job Match mới: {score}/100</b>",
        f"<b>Vị trí:</b> {safe_title}",
        f"<b>Công ty:</b> {safe_company}",
        f"<b>CV khớp:</b> {safe_cv}",
    ]
    if safe_note:
        lines.append(f"<b>AI nhận xét:</b> {safe_note}")
    lines.append(f'🔗 <a href="{safe_url}">Xem JD gốc</a>')
    return "\n".join(lines)


def send_telegram_message(token: str, chat_id: str, html_text: str) -> None:
    endpoint = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": html_text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }
    resp = requests.post(endpoint, json=payload, timeout=15)
    try:
        data = resp.json()
    except ValueError:
        data = {}

    if resp.status_code != 200 or not data.get("ok"):
        desc = data.get("description") or resp.text[:200]
        raise RuntimeError(f"Telegram API error (HTTP {resp.status_code}): {desc}")


def run_notifier(threshold: int | None = None, dry_run: bool = False) -> dict[str, Any]:
    _configure_stdio()

    min_score = threshold if threshold is not None else config.MATCH_THRESHOLD
    token, chat_id = config.get_telegram_config()

    if not dry_run and (not token or not chat_id):
        print(
            "[Notifier] Bỏ qua gửi Telegram: thiếu TELEGRAM_BOT_TOKEN hoặc TELEGRAM_CHAT_ID trong .env."
        )
        return {
            "status": "skipped",
            "reason": "missing_telegram_config",
            "threshold": min_score,
            "candidates_count": 0,
            "sent_count": 0,
            "failed_count": 0,
        }

    db_url = config.get_database_url(prefer_unpooled=False)
    sent_count = 0
    failed_count = 0

    with psycopg2.connect(db_url) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    jm.id,
                    jm.score,
                    jm.ai_note,
                    j.title,
                    j.company,
                    j.url,
                    c.label AS cv_label
                FROM job_matches jm
                JOIN jobs j ON j.id = jm.job_id
                JOIN cv_profiles c ON c.id = jm.cv_id
                WHERE jm.score >= %s
                  AND jm.notified = FALSE
                ORDER BY jm.score DESC, jm.created_at DESC;
                """,
                (min_score,),
            )
            rows = cur.fetchall()

        if not rows:
            print(
                f"[Notifier] Không có job_matches mới nào đạt ngưỡng score >= {min_score} và chưa gửi."
            )
            return {
                "status": "ok",
                "reason": "no_unnotified_matches",
                "threshold": min_score,
                "candidates_count": 0,
                "sent_count": 0,
                "failed_count": 0,
            }

        print(
            f"[Notifier] Found {len(rows)} unnotified matches with score >= {min_score}"
            + (" (DRY RUN)" if dry_run else "")
        )

        for idx, (match_id, score, ai_note, title, company, url, cv_label) in enumerate(rows, start=1):
            message_html = format_telegram_html(
                score=int(score),
                title=title,
                company=company,
                cv_label=cv_label,
                ai_note=ai_note,
                url=url,
            )

            if dry_run:
                print(f"\n--- [DRY RUN {idx}/{len(rows)}] match_id={match_id} ---")
                print(message_html)
                sent_count += 1
                continue

            try:
                assert token is not None and chat_id is not None
                send_telegram_message(token=token, chat_id=chat_id, html_text=message_html)
                with conn.cursor() as cur:
                    cur.execute(
                        "UPDATE job_matches SET notified = TRUE WHERE id = %s;",
                        (match_id,),
                    )
                conn.commit()
                sent_count += 1
                print(f"  [OK] Sent match #{match_id} ({score}/100): {title}")
            except Exception as exc:
                conn.rollback()
                failed_count += 1
                print(f"  [WARN] Failed to notify match #{match_id}: {exc}", file=sys.stderr)

            if idx < len(rows):
                time.sleep(0.5)

    print("\n=============== NOTIFIER SUMMARY ================")
    print(f"Threshold:               score >= {min_score}")
    print(f"Eligible matches:        {len(rows)}")
    print(f"Sent successfully:       {sent_count}")
    print(f"Failed:                  {failed_count}")
    print("=================================================\n")

    return {
        "status": "ok",
        "threshold": min_score,
        "candidates_count": len(rows),
        "sent_count": sent_count,
        "failed_count": failed_count,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Send Telegram notifications for high-scoring unnotified job matches."
    )
    parser.add_argument(
        "--threshold",
        type=int,
        default=None,
        help=f"Minimum score to notify (default from config.py: {config.MATCH_THRESHOLD}).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Format and print notifications without sending to Telegram or updating DB.",
    )
    args = parser.parse_args()
    run_notifier(threshold=args.threshold, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
