import fs from "fs";
import path from "path";
import { neon, type NeonQueryFunction } from "@neondatabase/serverless";

export interface CvProfile {
  id: number;
  label: string;
  raw_text: string;
  is_active: boolean;
  created_at: string;
}

export interface CvOption {
  id: number;
  label: string;
  is_active: boolean;
}

export const ALLOWED_MATCH_STATUSES = [
  "new",
  "saved",
  "applied",
  "dismissed",
] as const;

export type MatchStatus = (typeof ALLOWED_MATCH_STATUSES)[number];

export const ALLOWED_JOB_SOURCES = [
  "linkedin",
  "indeed",
  "jobsgo",
  "itviec",
] as const;

export type JobSource = (typeof ALLOWED_JOB_SOURCES)[number];

export interface JobMatchItem {
  id: number;
  job_id: number;
  cv_id: number;
  cv_label: string;
  score: number;
  matched_skills: string[];
  missing_skills: string[];
  red_flags: string[];
  ai_note: string | null;
  status: MatchStatus;
  notified: boolean;
  created_at: string;
  source: string;
  title: string;
  company: string | null;
  location: string | null;
  url: string;
  posted_at: string | null;
  scraped_at: string;
}

export interface MatchSummaryStats {
  new_count: number;
  high_match_count: number;
  saved_count: number;
  applied_count: number;
  total_count: number;
}

function readDatabaseUrlFromRootEnv(): string | undefined {
  const candidates = [
    path.resolve(process.cwd(), "..", ".env"),
    path.resolve(process.cwd(), "..", ".env.local"),
  ];

  for (const filePath of candidates) {
    if (!fs.existsSync(/*turbopackIgnore: true*/ filePath)) continue;
    const content = fs.readFileSync(/*turbopackIgnore: true*/ filePath, "utf-8");
    for (const rawLine of content.split(/\r?\n/)) {
      const line = rawLine.trim();
      if (!line || line.startsWith("#")) continue;
      const eqIdx = line.indexOf("=");
      if (eqIdx === -1) continue;
      const key = line.slice(0, eqIdx).trim();
      if (key !== "DATABASE_URL") continue;
      let val = line.slice(eqIdx + 1).trim();
      if (
        (val.startsWith('"') && val.endsWith('"')) ||
        (val.startsWith("'") && val.endsWith("'"))
      ) {
        val = val.slice(1, -1);
      }
      if (val) return val;
    }
  }
  return undefined;
}

function getDatabaseUrl(): string {
  const url = process.env.DATABASE_URL || readDatabaseUrlFromRootEnv();
  if (!url) {
    throw new Error(
      "Missing DATABASE_URL environment variable. Check root .env or Vercel project settings."
    );
  }
  return url;
}

let cachedSql: NeonQueryFunction<false, false> | null = null;

export function getDb(): NeonQueryFunction<false, false> {
  if (!cachedSql) {
    cachedSql = neon(getDatabaseUrl());
  }
  return cachedSql;
}
