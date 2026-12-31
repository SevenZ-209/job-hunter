import { NextResponse, type NextRequest } from "next/server";
import {
  ALLOWED_JOB_SOURCES,
  ALLOWED_MATCH_STATUSES,
  getDb,
  type JobMatchItem,
  type MatchStatus,
} from "@/lib/db";

const ALLOWED_STATUS_FILTERS = new Set<string>([
  "active",
  "all",
  ...ALLOWED_MATCH_STATUSES,
]);

const ALLOWED_SOURCE_FILTERS = new Set<string>([
  "all",
  ...ALLOWED_JOB_SOURCES,
]);

function normalizeStringArray(value: unknown): string[] {
  if (!Array.isArray(value)) return [];
  return value
    .map((item) => (typeof item === "string" ? item.trim() : String(item ?? "").trim()))
    .filter((item) => item.length > 0);
}

function normalizeStatus(value: unknown): MatchStatus {
  if (
    typeof value === "string" &&
    (ALLOWED_MATCH_STATUSES as readonly string[]).includes(value)
  ) {
    return value as MatchStatus;
  }
  return "new";
}

export async function GET(request: NextRequest) {
  const { searchParams } = request.nextUrl;

  try {
    // Validate cv_id (optional positive integer)
    const rawCvId = searchParams.get("cv_id")?.trim() ?? "";
    let cvId: number | null = null;
    if (rawCvId !== "" && rawCvId !== "all") {
      if (!/^\d+$/.test(rawCvId)) {
        return NextResponse.json(
          { error: "cv_id phải là số nguyên dương hợp lệ." },
          { status: 400 }
        );
      }
      const parsed = Number.parseInt(rawCvId, 10);
      if (!Number.isSafeInteger(parsed) || parsed <= 0) {
        return NextResponse.json(
          { error: "cv_id phải là số nguyên dương hợp lệ." },
          { status: 400 }
        );
      }
      cvId = parsed;
    }

    // Validate status filter (default: 'active' = exclude dismissed)
    const rawStatus = (searchParams.get("status") ?? "active").trim().toLowerCase();
    if (!ALLOWED_STATUS_FILTERS.has(rawStatus)) {
      return NextResponse.json(
        {
          error:
            "status không hợp lệ. Chỉ chấp nhận: active, all, new, saved, applied, dismissed.",
        },
        { status: 400 }
      );
    }

    // Validate min_score (optional integer 0..100, default 0)
    const rawMinScore = searchParams.get("min_score")?.trim() ?? "";
    let minScore = 0;
    if (rawMinScore !== "") {
      if (!/^\d+$/.test(rawMinScore)) {
        return NextResponse.json(
          { error: "min_score phải là số nguyên từ 0 đến 100." },
          { status: 400 }
        );
      }
      const parsed = Number.parseInt(rawMinScore, 10);
      if (!Number.isSafeInteger(parsed) || parsed < 0 || parsed > 100) {
        return NextResponse.json(
          { error: "min_score phải nằm trong khoảng 0 đến 100." },
          { status: 400 }
        );
      }
      minScore = parsed;
    }

    // Validate source filter (optional: all | linkedin | indeed | jobsgo | itviec)
    const rawSource = (searchParams.get("source") ?? "all").trim().toLowerCase();
    if (!ALLOWED_SOURCE_FILTERS.has(rawSource)) {
      return NextResponse.json(
        {
          error:
            "source không hợp lệ. Chỉ chấp nhận: all, linkedin, indeed, jobsgo, itviec.",
        },
        { status: 400 }
      );
    }

    const sql = getDb();

    const [matchRows, statsRows, cvRows] = await Promise.all([
      sql`
        SELECT
          jm.id,
          jm.job_id,
          jm.cv_id,
          c.label AS cv_label,
          jm.score,
          jm.matched_skills,
          jm.missing_skills,
          jm.red_flags,
          jm.ai_note,
          jm.status,
          jm.notified,
          jm.created_at,
          j.source,
          j.title,
          j.company,
          j.location,
          j.url,
          j.posted_at,
          j.scraped_at
        FROM job_matches jm
        JOIN jobs j ON j.id = jm.job_id
        JOIN cv_profiles c ON c.id = jm.cv_id
        WHERE (${cvId}::int IS NULL OR jm.cv_id = ${cvId})
          AND jm.score >= ${minScore}
          AND (
            ${rawSource}::text = 'all'
            OR LOWER(j.source) = ${rawSource}::text
          )
          AND (
            ${rawStatus}::text = 'all'
            OR (${rawStatus}::text = 'active' AND jm.status <> 'dismissed')
            OR jm.status = ${rawStatus}::text
          )
        ORDER BY jm.score DESC, j.scraped_at DESC, jm.id DESC
        LIMIT 200
      `,
      sql`
        SELECT
          COUNT(*) FILTER (WHERE jm.status = 'new')::int AS new_count,
          COUNT(*) FILTER (WHERE jm.score >= 75 AND jm.status <> 'dismissed')::int AS high_match_count,
          COUNT(*) FILTER (WHERE jm.status = 'saved')::int AS saved_count,
          COUNT(*) FILTER (WHERE jm.status = 'applied')::int AS applied_count,
          COUNT(*)::int AS total_count
        FROM job_matches jm
        JOIN jobs j ON j.id = jm.job_id
        WHERE (${cvId}::int IS NULL OR jm.cv_id = ${cvId})
          AND (
            ${rawSource}::text = 'all'
            OR LOWER(j.source) = ${rawSource}::text
          )
      `,
      sql`
        SELECT id, label, is_active
        FROM cv_profiles
        ORDER BY is_active DESC, created_at DESC, id DESC
      `,
    ]);

    const matches: JobMatchItem[] = matchRows.map((row) => ({
      id: Number(row.id),
      job_id: Number(row.job_id),
      cv_id: Number(row.cv_id),
      cv_label: String(row.cv_label),
      score: Number(row.score),
      matched_skills: normalizeStringArray(row.matched_skills),
      missing_skills: normalizeStringArray(row.missing_skills),
      red_flags: normalizeStringArray(row.red_flags),
      ai_note: row.ai_note ? String(row.ai_note) : null,
      status: normalizeStatus(row.status),
      notified: Boolean(row.notified),
      created_at: String(row.created_at),
      source: String(row.source),
      title: String(row.title),
      company: row.company ? String(row.company) : null,
      location: row.location ? String(row.location) : null,
      url: String(row.url),
      posted_at: row.posted_at ? String(row.posted_at) : null,
      scraped_at: String(row.scraped_at),
    }));

    const statsRow = statsRows[0] ?? {};
    const stats = {
      new_count: Number(statsRow.new_count ?? 0),
      high_match_count: Number(statsRow.high_match_count ?? 0),
      saved_count: Number(statsRow.saved_count ?? 0),
      applied_count: Number(statsRow.applied_count ?? 0),
      total_count: Number(statsRow.total_count ?? 0),
    };

    const cvs = cvRows.map((row) => ({
      id: Number(row.id),
      label: String(row.label),
      is_active: Boolean(row.is_active),
    }));

    return NextResponse.json({
      matches,
      stats,
      cvs,
    });
  } catch (error) {
    console.error("GET /api/matches error:", error);
    return NextResponse.json(
      { error: "Failed to load job matches." },
      { status: 500 }
    );
  }
}
