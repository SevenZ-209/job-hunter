from __future__ import annotations

import argparse
import re
import sys
import time
from pathlib import Path
from typing import Any

import psycopg2
from psycopg2.extras import Json
from pydantic import BaseModel, Field

WORKER_DIR = Path(__file__).resolve().parent
ROOT_DIR = WORKER_DIR.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types

try:
    from worker import config
except ImportError:
    import config


SYSTEM_INSTRUCTION = """You are a realistic, strict-but-fair Vietnamese IT technical recruiter evaluating fit between a final-year IT university student / Intern / Fresher candidate's CV and a Job Description (JD) in Ho Chi Minh City, Vietnam.

Scoring rules (0-100):
- 85-100: Excellent fit — matches intern/fresher level, aligns strongly with the candidate's core stack & projects, no hidden seniority barrier.
- 70-84: Good fit — matches most core requirements, missing only 1-2 nice-to-have skills that an intern can learn quickly.
- 50-69: Partial fit — related IT domain, but missing several key required skills or partially misaligned role.
- 0-49: Poor fit — unrelated non-IT domain (e.g., Food Technology, Manufacturing, KCS, Sales) OR hidden requirement for 2+ years of professional experience.

Output requirements:
- matched_skills: concise list of concrete technical/domain skills present in BOTH the CV and JD.
- missing_skills: concise list of important skills required by the JD that are missing or weak in the CV.
- red_flags: concrete warnings if present, such as hidden 2+ years experience requirement, mandatory language certificate (IELTS/TOEIC/JLPT...), location far from central HCMC (Dong Nai, Binh Duong, Long An...), full-time only with no student flexibility, or non-IT role. Return [] if none.
- ai_note: EXACTLY 2 short, practical sentences in Vietnamese explaining clearly whether the candidate should apply or skip and why.
"""

MAX_RETRIES = 3
BASE_BACKOFF_SECONDS = 5
MAX_JD_CHARS = 8000
MAX_CV_CHARS = 8000


class MatchResult(BaseModel):
    score: int = Field(
        ...,
        ge=0,
        le=100,
        description="Realistic fit score from 0 to 100 for a final-year student or intern.",
    )
    matched_skills: list[str] = Field(
        default_factory=list,
        description="Skills present in both CV and JD.",
    )
    missing_skills: list[str] = Field(
        default_factory=list,
        description="Important JD skills missing from the CV.",
    )
    red_flags: list[str] = Field(
        default_factory=list,
        description="Hidden risks such as 2+ years exp, mandatory language cert, far location, or non-IT role.",
    )
    ai_note: str = Field(
        ...,
        description="2 short sentences in Vietnamese explaining whether to apply or skip.",
    )


class FatalModelError(RuntimeError):
    """Raised when the configured Gemini model or API key cannot be used."""


def _configure_stdio() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")


def _clean_str_list(items: list[str] | None) -> list[str]:
    if not items:
        return []
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        text = str(item).strip()
        if not text:
            continue
        key = text.lower()
        if key not in seen:
            seen.add(key)
            result.append(text)
    return result


def _extract_retry_delay(message: str, default_seconds: float) -> float:
    match = re.search(r"retry\s+(?:in|after)\s+(\d+(?:\.\d+)?)s", message, re.IGNORECASE)
    if match:
        return min(max(float(match.group(1)), 2.0), 60.0)
    return default_seconds


def _build_user_prompt(
    cv_label: str,
    cv_text: str,
    job_title: str,
    company: str | None,
    location: str | None,
    description: str | None,
) -> str:
    jd_body = (description or "(No detailed job description provided — evaluate conservatively from title/company/location.)").strip()
    return (
        f"=== CANDIDATE CV ({cv_label}) ===\n"
        f"{cv_text[:MAX_CV_CHARS]}\n\n"
        f"=== JOB POSTING ===\n"
        f"Title: {job_title}\n"
        f"Company: {company or 'Unknown'}\n"
        f"Location: {location or 'Unknown'}\n"
        f"Description:\n{jd_body[:MAX_JD_CHARS]}\n"
    )


def score_cv_job_pair(
    client: genai.Client,
    model: str,
    cv_label: str,
    cv_text: str,
    job_title: str,
    company: str | None,
    location: str | None,
    description: str | None,
) -> MatchResult:
    prompt = _build_user_prompt(
        cv_label=cv_label,
        cv_text=cv_text,
        job_title=job_title,
        company=company,
        location=location,
        description=description,
    )
    gen_config = genai_types.GenerateContentConfig(
        system_instruction=SYSTEM_INSTRUCTION,
        temperature=0.2,
        response_mime_type="application/json",
        response_schema=MatchResult,
    )

    last_error: Exception | None = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            response = client.models.generate_content(
                model=model,
                contents=prompt,
                config=gen_config,
            )

            parsed = getattr(response, "parsed", None)
            if isinstance(parsed, MatchResult):
                result = parsed
            else:
                raw_text = (getattr(response, "text", None) or "").strip()
                if not raw_text:
                    raise ValueError("Gemini returned an empty response body.")
                result = MatchResult.model_validate_json(raw_text)

            return MatchResult(
                score=max(0, min(100, int(result.score))),
                matched_skills=_clean_str_list(result.matched_skills),
                missing_skills=_clean_str_list(result.missing_skills),
                red_flags=_clean_str_list(result.red_flags),
                ai_note=result.ai_note.strip(),
            )

        except genai_errors.APIError as exc:
            last_error = exc
            status_code = getattr(exc, "code", None)
            msg = str(exc)
            lowered = msg.lower()

            if status_code == 404 or "not found" in lowered or "deprecated" in lowered or "is not supported" in lowered:
                raise FatalModelError(
                    f"Model '{model}' không khả dụng hoặc đã ngừng hỗ trợ ({msg}). "
                    "Hãy cập nhật biến GEMINI_MODEL trong .env (ví dụ: gemini-2.5-flash hoặc gemini-2.5-flash-lite)."
                ) from exc

            if status_code in (401, 403) or "api key" in lowered and "invalid" in lowered:
                raise FatalModelError(
                    f"Lỗi xác thực GEMINI_API_KEY ({msg}). Hãy kiểm tra lại GEMINI_API_KEY trong .env."
                ) from exc

            if status_code in (429, 500, 502, 503, 504) or "resource_exhausted" in lowered or "rate" in lowered:
                if attempt < MAX_RETRIES:
                    delay = _extract_retry_delay(msg, BASE_BACKOFF_SECONDS * (2 ** (attempt - 1)))
                    print(
                        f"  [WARN] Gemini HTTP {status_code or 'transient'} (attempt {attempt}/{MAX_RETRIES}). "
                        f"Retrying in {delay:.1f}s...",
                        file=sys.stderr,
                    )
                    time.sleep(delay)
                    continue
                raise RuntimeError(
                    f"Gemini bị giới hạn rate limit / lỗi tạm thời sau {MAX_RETRIES} lần thử ({msg}). "
                    "Nếu liên tục gặp 429, bạn có thể thử đổi GEMINI_MODEL trong .env (ví dụ: gemini-2.5-flash-lite)."
                ) from exc

            raise

        except Exception as exc:
            last_error = exc
            if attempt < MAX_RETRIES:
                delay = BASE_BACKOFF_SECONDS * attempt
                print(
                    f"  [WARN] Parse/network error (attempt {attempt}/{MAX_RETRIES}): {exc}. "
                    f"Retrying in {delay}s...",
                    file=sys.stderr,
                )
                time.sleep(delay)
                continue
            raise

    assert last_error is not None
    raise last_error


def fetch_pending_pairs(conn: Any, limit: int | None = None) -> tuple[int, list[tuple[Any, ...]]]:
    with conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM cv_profiles WHERE is_active = TRUE;")
        active_cv_count = int(cur.fetchone()[0])
        if active_cv_count == 0:
            return 0, []

        query = """
            SELECT
                j.id AS job_id,
                j.title,
                j.company,
                j.location,
                j.description,
                c.id AS cv_id,
                c.label AS cv_label,
                c.raw_text AS cv_text
            FROM jobs j
            CROSS JOIN cv_profiles c
            LEFT JOIN job_matches jm
                ON jm.job_id = j.id AND jm.cv_id = c.id
            WHERE c.is_active = TRUE
              AND jm.id IS NULL
            ORDER BY j.scraped_at DESC, j.id DESC, c.id ASC
        """
        params: list[Any] = []
        if limit is not None and limit > 0:
            query += " LIMIT %s"
            params.append(limit)

        cur.execute(query, params)
        rows = cur.fetchall()
        return active_cv_count, rows


def run_matcher(limit: int | None = None) -> dict[str, Any]:
    _configure_stdio()

    api_key = config.get_gemini_api_key()
    if not api_key:
        print(
            "[Matcher] Bỏ qua chấm điểm: GEMINI_API_KEY đang trống trong .env. "
            "Hãy điền GEMINI_API_KEY rồi chạy lại worker/matcher.py."
        )
        return {
            "status": "skipped",
            "reason": "missing_gemini_api_key",
            "model": config.GEMINI_MODEL,
            "scored_count": 0,
            "failed_count": 0,
            "samples": [],
        }

    db_url = config.get_database_url(prefer_unpooled=False)
    model = config.GEMINI_MODEL

    with psycopg2.connect(db_url) as conn:
        active_cv_count, pending_pairs = fetch_pending_pairs(conn, limit=limit)

        if active_cv_count == 0:
            print(
                "[Matcher] Bỏ qua chấm điểm: chưa có CV profile nào đang kích hoạt (is_active = TRUE). "
                "Hãy vào http://localhost:3000/cv để thêm hoặc bật ít nhất 1 CV."
            )
            return {
                "status": "skipped",
                "reason": "no_active_cvs",
                "model": model,
                "scored_count": 0,
                "failed_count": 0,
                "samples": [],
            }

        if not pending_pairs:
            print(
                f"[Matcher] Tất cả cặp (job, active CV) đều đã được chấm điểm (active CVs: {active_cv_count})."
            )
            return {
                "status": "ok",
                "reason": "no_pending_pairs",
                "model": model,
                "scored_count": 0,
                "failed_count": 0,
                "samples": [],
            }

        print(
            f"[Matcher] Start scoring {len(pending_pairs)} pending (job, CV) pairs "
            f"using model='{model}' (active CVs: {active_cv_count})..."
        )

        client = genai.Client(api_key=api_key)
        scored_samples: list[dict[str, Any]] = []
        scored_count = 0
        failed_count = 0
        fatal_error: str | None = None

        for idx, row in enumerate(pending_pairs, start=1):
            job_id, title, company, location, description, cv_id, cv_label, cv_text = row
            try:
                match = score_cv_job_pair(
                    client=client,
                    model=model,
                    cv_label=cv_label,
                    cv_text=cv_text,
                    job_title=title,
                    company=company,
                    location=location,
                    description=description,
                )
            except FatalModelError as exc:
                fatal_error = str(exc)
                print(f"  [ERROR] {fatal_error}", file=sys.stderr)
                break
            except Exception as exc:
                failed_count += 1
                print(
                    f"  [WARN] ({idx}/{len(pending_pairs)}) Failed job #{job_id} x CV '{cv_label}': {exc}",
                    file=sys.stderr,
                )
                if idx < len(pending_pairs):
                    time.sleep(config.MATCH_REQUEST_DELAY_SECONDS)
                continue

            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO job_matches (
                        job_id, cv_id, score,
                        matched_skills, missing_skills, red_flags, ai_note
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (job_id, cv_id) DO NOTHING
                    RETURNING id;
                    """,
                    (
                        job_id,
                        cv_id,
                        match.score,
                        Json(match.matched_skills),
                        Json(match.missing_skills),
                        Json(match.red_flags),
                        match.ai_note,
                    ),
                )
                inserted = cur.fetchone()
            conn.commit()

            if inserted:
                scored_count += 1
                item = {
                    "match_id": inserted[0],
                    "job_id": job_id,
                    "title": title,
                    "company": company or "Unknown",
                    "cv_label": cv_label,
                    "score": match.score,
                    "matched_skills": match.matched_skills,
                    "missing_skills": match.missing_skills,
                    "red_flags": match.red_flags,
                    "ai_note": match.ai_note,
                }
                if len(scored_samples) < 3:
                    scored_samples.append(item)
                print(
                    f"  [OK] ({idx}/{len(pending_pairs)}) score={match.score:3d} | "
                    f"CV='{cv_label}' | {title} — {company or 'Unknown'}"
                )

            if idx < len(pending_pairs):
                time.sleep(config.MATCH_REQUEST_DELAY_SECONDS)

    print("\n================ MATCHER SUMMARY ================")
    print(f"Model used:              {model}")
    print(f"Pending pairs checked:   {len(pending_pairs)}")
    print(f"New matches saved:       {scored_count}")
    print(f"Failed pairs:            {failed_count}")
    if fatal_error:
        print(f"Stopped early (fatal):   {fatal_error}")

    if scored_samples:
        print("\nSample match results:")
        for sample in scored_samples:
            print(f"  - [{sample['score']}/100] {sample['title']} — {sample['company']} (CV: {sample['cv_label']})")
            print(f"    matched_skills: {sample['matched_skills']}")
            print(f"    missing_skills: {sample['missing_skills']}")
            print(f"    red_flags:      {sample['red_flags']}")
            print(f"    ai_note:        {sample['ai_note']}")
    print("=================================================\n")

    return {
        "status": "error" if fatal_error else "ok",
        "reason": fatal_error,
        "model": model,
        "pending_count": len(pending_pairs),
        "scored_count": scored_count,
        "failed_count": failed_count,
        "samples": scored_samples,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Score unscored (job, active CV) pairs using Gemini Structured Output."
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Optional max number of unscored (job, CV) pairs to process (useful for quick tests).",
    )
    args = parser.parse_args()
    run_matcher(limit=args.limit)


if __name__ == "__main__":
    main()
