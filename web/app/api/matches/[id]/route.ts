import { NextResponse } from "next/server";
import { ALLOWED_MATCH_STATUSES, getDb, type MatchStatus } from "@/lib/db";

interface RouteContext {
  params: Promise<{ id: string }>;
}

function parsePositiveInt(raw: string): number | null {
  if (!/^\d+$/.test(raw)) return null;
  const num = Number.parseInt(raw, 10);
  return Number.isSafeInteger(num) && num > 0 ? num : null;
}

function isValidStatus(value: unknown): value is MatchStatus {
  return (
    typeof value === "string" &&
    (ALLOWED_MATCH_STATUSES as readonly string[]).includes(value)
  );
}

export async function PATCH(request: Request, context: RouteContext) {
  try {
    const { id: rawId } = await context.params;
    const id = parsePositiveInt(rawId);
    if (!id) {
      return NextResponse.json(
        { error: "ID job match phải là số nguyên dương hợp lệ." },
        { status: 400 }
      );
    }

    const body = await request.json().catch(() => null);
    if (!body || typeof body !== "object") {
      return NextResponse.json(
        { error: "Invalid JSON request body." },
        { status: 400 }
      );
    }

    const status =
      typeof body.status === "string" ? body.status.trim().toLowerCase() : "";
    if (!isValidStatus(status)) {
      return NextResponse.json(
        {
          error:
            "Trạng thái không hợp lệ. Chỉ chấp nhận: new, saved, applied, dismissed.",
        },
        { status: 400 }
      );
    }

    const sql = getDb();
    const rows = await sql`
      UPDATE job_matches
      SET status = ${status}
      WHERE id = ${id}
      RETURNING id, job_id, cv_id, status
    `;

    if (rows.length === 0) {
      return NextResponse.json(
        { error: "Không tìm thấy job match tương ứng." },
        { status: 404 }
      );
    }

    return NextResponse.json({ match: rows[0] });
  } catch (error) {
    console.error("PATCH /api/matches/[id] error:", error);
    return NextResponse.json(
      { error: "Failed to update match status." },
      { status: 500 }
    );
  }
}
