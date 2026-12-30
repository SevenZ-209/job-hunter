import { NextResponse } from "next/server";
import { getDb } from "@/lib/db";

interface RouteContext {
  params: Promise<{ id: string }>;
}

function parseId(rawId: string): number | null {
  if (!/^\d+$/.test(rawId)) return null;
  const num = Number.parseInt(rawId, 10);
  return Number.isSafeInteger(num) && num > 0 ? num : null;
}

export async function PATCH(request: Request, context: RouteContext) {
  try {
    const { id: rawId } = await context.params;
    const id = parseId(rawId);
    if (!id) {
      return NextResponse.json({ error: "Invalid CV id." }, { status: 400 });
    }

    const body = await request.json().catch(() => null);
    if (!body || typeof body !== "object") {
      return NextResponse.json(
        { error: "Invalid JSON request body." },
        { status: 400 }
      );
    }

    let nextLabel: string | null = null;
    let nextRawText: string | null = null;
    let nextIsActive: boolean | null = null;

    if ("label" in body) {
      if (typeof body.label !== "string" || !body.label.trim()) {
        return NextResponse.json(
          { error: "Tên CV (label) không được để trống." },
          { status: 400 }
        );
      }
      const trimmed = body.label.trim();
      if (trimmed.length > 100) {
        return NextResponse.json(
          { error: "Tên CV (label) tối đa 100 ký tự." },
          { status: 400 }
        );
      }
      nextLabel = trimmed;
    }

    if ("raw_text" in body) {
      if (typeof body.raw_text !== "string" || !body.raw_text.trim()) {
        return NextResponse.json(
          { error: "Nội dung CV (raw_text) không được để trống." },
          { status: 400 }
        );
      }
      nextRawText = body.raw_text.trim();
    }

    if ("is_active" in body) {
      if (typeof body.is_active !== "boolean") {
        return NextResponse.json(
          { error: "is_active phải là kiểu boolean." },
          { status: 400 }
        );
      }
      nextIsActive = body.is_active;
    }

    if (nextLabel === null && nextRawText === null && nextIsActive === null) {
      return NextResponse.json(
        { error: "Không có trường hợp lệ nào để cập nhật." },
        { status: 400 }
      );
    }

    const sql = getDb();
    const rows = await sql`
      UPDATE cv_profiles
      SET
        label = COALESCE(${nextLabel}, label),
        raw_text = COALESCE(${nextRawText}, raw_text),
        is_active = COALESCE(${nextIsActive}, is_active)
      WHERE id = ${id}
      RETURNING id, label, raw_text, is_active, created_at
    `;

    if (rows.length === 0) {
      return NextResponse.json(
        { error: "CV profile not found." },
        { status: 404 }
      );
    }

    return NextResponse.json({ cv: rows[0] });
  } catch (error) {
    console.error("PATCH /api/cvs/[id] error:", error);
    return NextResponse.json(
      { error: "Failed to update CV profile." },
      { status: 500 }
    );
  }
}

export async function DELETE(_request: Request, context: RouteContext) {
  try {
    const { id: rawId } = await context.params;
    const id = parseId(rawId);
    if (!id) {
      return NextResponse.json({ error: "Invalid CV id." }, { status: 400 });
    }

    const sql = getDb();
    const rows = await sql`
      DELETE FROM cv_profiles
      WHERE id = ${id}
      RETURNING id
    `;

    if (rows.length === 0) {
      return NextResponse.json(
        { error: "CV profile not found." },
        { status: 404 }
      );
    }

    return NextResponse.json({ deletedId: id });
  } catch (error) {
    console.error("DELETE /api/cvs/[id] error:", error);
    return NextResponse.json(
      { error: "Failed to delete CV profile." },
      { status: 500 }
    );
  }
}
