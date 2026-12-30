import { NextResponse } from "next/server";
import { getDb } from "@/lib/db";

export async function GET() {
  try {
    const sql = getDb();
    const rows = await sql`
      SELECT id, label, raw_text, is_active, created_at
      FROM cv_profiles
      ORDER BY created_at DESC, id DESC
    `;
    return NextResponse.json({ cvs: rows });
  } catch (error) {
    console.error("GET /api/cvs error:", error);
    return NextResponse.json(
      { error: "Failed to load CV profiles." },
      { status: 500 }
    );
  }
}

export async function POST(request: Request) {
  try {
    const body = await request.json().catch(() => null);
    if (!body || typeof body !== "object") {
      return NextResponse.json(
        { error: "Invalid JSON request body." },
        { status: 400 }
      );
    }

    const label = typeof body.label === "string" ? body.label.trim() : "";
    const rawText =
      typeof body.raw_text === "string" ? body.raw_text.trim() : "";
    const isActive =
      typeof body.is_active === "boolean" ? body.is_active : true;

    if (!label) {
      return NextResponse.json(
        { error: "Tên CV (label) không được để trống." },
        { status: 400 }
      );
    }
    if (label.length > 100) {
      return NextResponse.json(
        { error: "Tên CV (label) tối đa 100 ký tự." },
        { status: 400 }
      );
    }
    if (!rawText) {
      return NextResponse.json(
        { error: "Nội dung CV (raw_text) không được để trống." },
        { status: 400 }
      );
    }

    const sql = getDb();
    const rows = await sql`
      INSERT INTO cv_profiles (label, raw_text, is_active)
      VALUES (${label}, ${rawText}, ${isActive})
      RETURNING id, label, raw_text, is_active, created_at
    `;

    return NextResponse.json({ cv: rows[0] }, { status: 201 });
  } catch (error) {
    console.error("POST /api/cvs error:", error);
    return NextResponse.json(
      { error: "Failed to create CV profile." },
      { status: 500 }
    );
  }
}
