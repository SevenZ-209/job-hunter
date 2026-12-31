"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import type {
  CvOption,
  JobMatchItem,
  MatchStatus,
  MatchSummaryStats,
} from "@/lib/db";

const INITIAL_STATS: MatchSummaryStats = {
  new_count: 0,
  high_match_count: 0,
  saved_count: 0,
  applied_count: 0,
  total_count: 0,
};

const STATUS_BADGE: Record<
  MatchStatus,
  { label: string; className: string }
> = {
  new: {
    label: "Mới",
    className: "bg-sky-50 text-sky-700 ring-1 ring-inset ring-sky-600/20",
  },
  saved: {
    label: "Đã lưu",
    className:
      "bg-indigo-50 text-indigo-700 ring-1 ring-inset ring-indigo-600/20",
  },
  applied: {
    label: "Đã nộp",
    className:
      "bg-emerald-50 text-emerald-700 ring-1 ring-inset ring-emerald-600/20",
  },
  dismissed: {
    label: "Đã ẩn",
    className:
      "bg-slate-100 text-slate-600 ring-1 ring-inset ring-slate-500/20",
  },
};

function getScoreStyle(score: number) {
  if (score >= 75) {
    return {
      badge:
        "bg-emerald-100 text-emerald-800 ring-1 ring-inset ring-emerald-600/25",
      label: "Khớp cao",
    };
  }
  if (score >= 50) {
    return {
      badge: "bg-amber-100 text-amber-800 ring-1 ring-inset ring-amber-600/25",
      label: "Tiềm năng",
    };
  }
  return {
    badge: "bg-slate-100 text-slate-700 ring-1 ring-inset ring-slate-500/20",
    label: "Thấp",
  };
}

function formatDateTime(iso: string | null) {
  if (!iso) return "—";
  try {
    return new Intl.DateTimeFormat("vi-VN", {
      day: "2-digit",
      month: "2-digit",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    }).format(new Date(iso));
  } catch {
    return iso;
  }
}

const SOURCE_BADGE: Record<string, { label: string; className: string }> = {
  linkedin: {
    label: "LinkedIn",
    className: "bg-blue-50 text-blue-700 ring-1 ring-inset ring-blue-600/20",
  },
  indeed: {
    label: "Indeed",
    className:
      "bg-indigo-50 text-indigo-700 ring-1 ring-inset ring-indigo-600/20",
  },
  jobsgo: {
    label: "JobsGO",
    className: "bg-teal-50 text-teal-700 ring-1 ring-inset ring-teal-600/20",
  },
  itviec: {
    label: "ITviec",
    className: "bg-rose-50 text-rose-700 ring-1 ring-inset ring-rose-600/20",
  },
};

function getSourceStyle(source: string) {
  const key = source.trim().toLowerCase();
  return (
    SOURCE_BADGE[key] ?? {
      label: source,
      className: "bg-slate-100 text-slate-700",
    }
  );
}

export default function JobMatchesDashboardPage() {
  const [matches, setMatches] = useState<JobMatchItem[]>([]);
  const [stats, setStats] = useState<MatchSummaryStats>(INITIAL_STATS);
  const [cvs, setCvs] = useState<CvOption[]>([]);

  const [cvFilter, setCvFilter] = useState<string>("all");
  const [sourceFilter, setSourceFilter] = useState<string>("all");
  const [statusFilter, setStatusFilter] = useState<string>("active");
  const [minScore, setMinScore] = useState<string>("0");
  const [refreshTick, setRefreshTick] = useState(0);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [updatingId, setUpdatingId] = useState<number | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    const params = new URLSearchParams();
    if (cvFilter !== "all") params.set("cv_id", cvFilter);
    if (sourceFilter !== "all") params.set("source", sourceFilter);
    params.set("status", statusFilter);
    if (minScore !== "0") params.set("min_score", minScore);

    async function fetchMatches() {
      try {
        const res = await fetch(`/api/matches?${params.toString()}`, {
          cache: "no-store",
          signal: controller.signal,
        });
        const data = await res.json();
        if (!res.ok) {
          throw new Error(data.error || "Không thể tải danh sách việc làm.");
        }
        setMatches(data.matches ?? []);
        setStats(data.stats ?? INITIAL_STATS);
        setCvs(data.cvs ?? []);
        setError(null);
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") return;
        setError(err instanceof Error ? err.message : "Lỗi kết nối máy chủ.");
      } finally {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      }
    }

    fetchMatches();
    return () => controller.abort();
  }, [cvFilter, sourceFilter, statusFilter, minScore, refreshTick]);

  async function handleStatusChange(match: JobMatchItem, nextStatus: MatchStatus) {
    if (match.status === nextStatus) return;
    setUpdatingId(match.id);
    setError(null);

    try {
      const res = await fetch(`/api/matches/${match.id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status: nextStatus }),
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.error || "Không thể cập nhật trạng thái.");
      }
      setRefreshTick((t) => t + 1);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Lỗi khi cập nhật trạng thái."
      );
    } finally {
      setUpdatingId(null);
    }
  }

  function handleResetFilters() {
    setLoading(true);
    setCvFilter("all");
    setSourceFilter("all");
    setStatusFilter("active");
    setMinScore("0");
  }

  function handleRefresh() {
    setLoading(true);
    setRefreshTick((t) => t + 1);
  }

  const hasActiveFilter =
    cvFilter !== "all" ||
    sourceFilter !== "all" ||
    statusFilter !== "active" ||
    minScore !== "0";
  const activeCvCount = cvs.filter((c) => c.is_active).length;

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            Job Matches
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Việc làm IT Intern / Fresher tại TP.HCM được Gemini AI chấm điểm
            theo từng phiên bản CV của bạn.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={handleRefresh}
            disabled={loading}
            className="inline-flex items-center justify-center rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 shadow-xs transition-colors hover:bg-slate-50 disabled:opacity-50 cursor-pointer"
          >
            {loading ? "Đang tải..." : "Làm mới"}
          </button>
          <Link
            href="/cv"
            className="inline-flex items-center justify-center rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white shadow-xs transition-colors hover:bg-slate-800"
          >
            Quản lý CVs
          </Link>
        </div>
      </div>

      {/* Quick Stats */}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 sm:gap-4">
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
          <p className="text-xs font-medium uppercase tracking-wider text-slate-500">
            Tổng job mới
          </p>
          <p className="mt-1.5 text-2xl font-bold text-slate-900">
            {stats.new_count}
          </p>
        </div>
        <div className="rounded-xl border border-emerald-200/80 bg-emerald-50/40 p-4 shadow-xs">
          <p className="text-xs font-medium uppercase tracking-wider text-emerald-700">
            Job khớp ≥ 75%
          </p>
          <p className="mt-1.5 text-2xl font-bold text-emerald-700">
            {stats.high_match_count}
          </p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
          <p className="text-xs font-medium uppercase tracking-wider text-slate-500">
            Đã lưu
          </p>
          <p className="mt-1.5 text-2xl font-bold text-indigo-600">
            {stats.saved_count}
          </p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
          <p className="text-xs font-medium uppercase tracking-wider text-slate-500">
            Đã nộp
          </p>
          <p className="mt-1.5 text-2xl font-bold text-emerald-600">
            {stats.applied_count}
          </p>
        </div>
      </div>

      {/* Filter Bar */}
      <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
          <div>
            <label
              htmlFor="filter-cv"
              className="block text-xs font-medium text-slate-600"
            >
              CV Profile
            </label>
            <select
              id="filter-cv"
              value={cvFilter}
              onChange={(e) => {
                setLoading(true);
                setCvFilter(e.target.value);
              }}
              className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-slate-900 focus:outline-none focus:ring-2 focus:ring-slate-900/10"
            >
              <option value="all">Tất cả CV ({cvs.length})</option>
              {cvs.map((cv) => (
                <option key={cv.id} value={String(cv.id)}>
                  {cv.label}
                  {cv.is_active ? "" : " (Đang tắt)"}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label
              htmlFor="filter-source"
              className="block text-xs font-medium text-slate-600"
            >
              Nguồn tin
            </label>
            <select
              id="filter-source"
              value={sourceFilter}
              onChange={(e) => {
                setLoading(true);
                setSourceFilter(e.target.value);
              }}
              className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-slate-900 focus:outline-none focus:ring-2 focus:ring-slate-900/10"
            >
              <option value="all">Tất cả nguồn</option>
              <option value="linkedin">LinkedIn</option>
              <option value="indeed">Indeed</option>
              <option value="itviec">ITviec</option>
              <option value="jobsgo">JobsGO</option>
            </select>
          </div>

          <div>
            <label
              htmlFor="filter-status"
              className="block text-xs font-medium text-slate-600"
            >
              Trạng thái
            </label>
            <select
              id="filter-status"
              value={statusFilter}
              onChange={(e) => {
                setLoading(true);
                setStatusFilter(e.target.value);
              }}
              className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-slate-900 focus:outline-none focus:ring-2 focus:ring-slate-900/10"
            >
              <option value="active">Đang theo dõi (ẩn Dismissed)</option>
              <option value="all">Tất cả trạng thái</option>
              <option value="new">Mới (New)</option>
              <option value="saved">Đã lưu (Saved)</option>
              <option value="applied">Đã nộp (Applied)</option>
              <option value="dismissed">Đã ẩn (Dismissed)</option>
            </select>
          </div>

          <div>
            <label
              htmlFor="filter-score"
              className="block text-xs font-medium text-slate-600"
            >
              Điểm tối thiểu
            </label>
            <select
              id="filter-score"
              value={minScore}
              onChange={(e) => {
                setLoading(true);
                setMinScore(e.target.value);
              }}
              className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-slate-900 focus:outline-none focus:ring-2 focus:ring-slate-900/10"
            >
              <option value="0">Tất cả điểm (0+)</option>
              <option value="50">Từ 50% trở lên</option>
              <option value="65">Từ 65% trở lên</option>
              <option value="75">Từ 75% trở lên (Đề xuất)</option>
              <option value="85">Từ 85% trở lên (Rất khớp)</option>
            </select>
          </div>

          <div className="flex items-end justify-between gap-2 sm:col-span-2 lg:col-span-1">
            <p className="text-xs text-slate-500">
              Hiển thị <span className="font-semibold text-slate-900">{matches.length}</span> kết quả
            </p>
            {hasActiveFilter && (
              <button
                type="button"
                onClick={handleResetFilters}
                className="rounded-lg border border-slate-200 px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 cursor-pointer"
              >
                Đặt lại lọc
              </button>
            )}
          </div>
        </div>
      </section>

      {/* Error Banner */}
      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      )}

      {/* Results Area */}
      {loading ? (
        <div className="space-y-4">
          {[1, 2, 3].map((n) => (
            <div
              key={n}
              className="h-48 animate-pulse rounded-xl border border-slate-200 bg-white p-6"
            />
          ))}
        </div>
      ) : matches.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white p-10 text-center shadow-xs">
          {cvs.length === 0 || activeCvCount === 0 ? (
            <>
              <h2 className="text-lg font-semibold text-slate-900">
                {cvs.length === 0
                  ? "Chưa có CV profile nào"
                  : "Chưa có CV nào đang kích hoạt"}
              </h2>
              <p className="mx-auto mt-2 max-w-md text-sm text-slate-600">
                Hãy thêm hoặc bật ít nhất một CV tại trang <strong>My CVs</strong>{" "}
                để pipeline Gemini AI bắt đầu chấm điểm độ khớp với các tin tuyển
                dụng.
              </p>
              <Link
                href="/cv"
                className="mt-5 inline-flex items-center rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800"
              >
                Đi tới My CVs →
              </Link>
            </>
          ) : stats.total_count === 0 ? (
            <>
              <h2 className="text-lg font-semibold text-slate-900">
                Chưa có kết quả chấm điểm nào
              </h2>
              <p className="mx-auto mt-2 max-w-lg text-sm text-slate-600">
                Bạn đã có {activeCvCount} CV đang kích hoạt. Hãy điền{" "}
                <code className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-xs">
                  GEMINI_API_KEY
                </code>{" "}
                vào file{" "}
                <code className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-xs">
                  .env
                </code>{" "}
                rồi chạy{" "}
                <code className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-xs">
                  python worker/run_pipeline.py
                </code>{" "}
                (hoặc chạy thủ công trên GitHub Actions) để chấm điểm các job đã
                quét.
              </p>
            </>
          ) : (
            <>
              <h2 className="text-lg font-semibold text-slate-900">
                Không có job nào khớp bộ lọc hiện tại
              </h2>
              <p className="mx-auto mt-2 max-w-md text-sm text-slate-600">
                Thử giảm điểm tối thiểu hoặc đổi trạng thái lọc để xem thêm kết
                quả (hiện có {stats.total_count} kết quả đã chấm điểm).
              </p>
              {hasActiveFilter && (
                <button
                  type="button"
                  onClick={handleResetFilters}
                  className="mt-5 inline-flex items-center rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 cursor-pointer"
                >
                  Đặt lại bộ lọc
                </button>
              )}
            </>
          )}
        </div>
      ) : (
        <div className="space-y-4">
          {matches.map((match) => {
            const scoreStyle = getScoreStyle(match.score);
            const statusStyle = STATUS_BADGE[match.status];
            const sourceStyle = getSourceStyle(match.source);
            const isBusy = updatingId === match.id;

            return (
              <article
                key={match.id}
                className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs transition-shadow hover:shadow-sm sm:p-6"
              >
                {/* Card Top Row */}
                <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                  <div className="min-w-0 flex-1 space-y-1.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <span
                        className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-bold ${scoreStyle.badge}`}
                      >
                        {match.score}% · {scoreStyle.label}
                      </span>
                      <span
                        className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ${statusStyle.className}`}
                      >
                        {statusStyle.label}
                      </span>
                      <span
                        className={`inline-flex items-center rounded-md px-2 py-0.5 text-xs font-medium ${sourceStyle.className}`}
                      >
                        {sourceStyle.label}
                      </span>
                      <span className="inline-flex items-center rounded-md bg-violet-50 px-2 py-0.5 text-xs font-medium text-violet-700">
                        CV: {match.cv_label}
                      </span>
                    </div>

                    <h2 className="text-lg font-semibold leading-snug text-slate-900">
                      <a
                        href={match.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="hover:underline"
                      >
                        {match.title}
                      </a>
                    </h2>

                    <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-600">
                      <span className="font-medium text-slate-800">
                        {match.company || "Không rõ công ty"}
                      </span>
                      <span>•</span>
                      <span>{match.location || "TP.HCM"}</span>
                      <span>•</span>
                      <span>Quét lúc {formatDateTime(match.scraped_at)}</span>
                    </div>
                  </div>
                </div>

                {/* AI Note */}
                {match.ai_note && (
                  <div className="mt-4 rounded-lg border border-slate-200/80 bg-slate-50 px-4 py-3 text-sm leading-relaxed text-slate-700">
                    <span className="mr-1.5 font-semibold text-slate-900">
                      AI nhận xét:
                    </span>
                    {match.ai_note}
                  </div>
                )}

                {/* Skill & Red Flag Tags */}
                {(match.matched_skills.length > 0 ||
                  match.missing_skills.length > 0 ||
                  match.red_flags.length > 0) && (
                  <div className="mt-4 space-y-2.5">
                    {match.matched_skills.length > 0 && (
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="mr-1 text-xs font-medium text-slate-500">
                          Khớp:
                        </span>
                        {match.matched_skills.map((skill) => (
                          <span
                            key={`m-${skill}`}
                            className="inline-flex items-center rounded-md border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-xs font-medium text-emerald-800"
                          >
                            {skill}
                          </span>
                        ))}
                      </div>
                    )}

                    {match.missing_skills.length > 0 && (
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="mr-1 text-xs font-medium text-slate-500">
                          Thiếu:
                        </span>
                        {match.missing_skills.map((skill) => (
                          <span
                            key={`x-${skill}`}
                            className="inline-flex items-center rounded-md border border-orange-200 bg-orange-50 px-2 py-0.5 text-xs font-medium text-orange-800"
                          >
                            {skill}
                          </span>
                        ))}
                      </div>
                    )}

                    {match.red_flags.length > 0 && (
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="mr-1 text-xs font-medium text-red-600">
                          Lưu ý:
                        </span>
                        {match.red_flags.map((flag) => (
                          <span
                            key={`r-${flag}`}
                            className="inline-flex items-center rounded-md border border-red-200 bg-red-50 px-2 py-0.5 text-xs font-medium text-red-700"
                          >
                            ⚠ {flag}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                )}

                {/* Action Footer */}
                <div className="mt-5 flex flex-col gap-3 border-t border-slate-100 pt-4 sm:flex-row sm:items-center sm:justify-between">
                  <a
                    href={match.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center justify-center rounded-lg bg-slate-900 px-3.5 py-2 text-xs font-medium text-white shadow-xs transition-colors hover:bg-slate-800"
                  >
                    Mở JD gốc ↗
                  </a>

                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      disabled={isBusy}
                      onClick={() =>
                        handleStatusChange(
                          match,
                          match.status === "saved" ? "new" : "saved"
                        )
                      }
                      className={`rounded-lg px-3 py-1.5 text-xs font-medium transition-colors disabled:opacity-50 cursor-pointer ${
                        match.status === "saved"
                          ? "bg-indigo-600 text-white hover:bg-indigo-700"
                          : "border border-indigo-200 bg-indigo-50/50 text-indigo-700 hover:bg-indigo-100"
                      }`}
                    >
                      {match.status === "saved" ? "✓ Đã lưu" : "Save"}
                    </button>

                    <button
                      type="button"
                      disabled={isBusy}
                      onClick={() =>
                        handleStatusChange(
                          match,
                          match.status === "applied" ? "new" : "applied"
                        )
                      }
                      className={`rounded-lg px-3 py-1.5 text-xs font-medium transition-colors disabled:opacity-50 cursor-pointer ${
                        match.status === "applied"
                          ? "bg-emerald-600 text-white hover:bg-emerald-700"
                          : "border border-emerald-200 bg-emerald-50/50 text-emerald-700 hover:bg-emerald-100"
                      }`}
                    >
                      {match.status === "applied" ? "✓ Đã nộp" : "Applied"}
                    </button>

                    <button
                      type="button"
                      disabled={isBusy}
                      onClick={() =>
                        handleStatusChange(
                          match,
                          match.status === "dismissed" ? "new" : "dismissed"
                        )
                      }
                      className={`rounded-lg px-3 py-1.5 text-xs font-medium transition-colors disabled:opacity-50 cursor-pointer ${
                        match.status === "dismissed"
                          ? "bg-slate-700 text-white hover:bg-slate-800"
                          : "border border-slate-200 bg-white text-slate-600 hover:bg-slate-100"
                      }`}
                    >
                      {match.status === "dismissed" ? "Khôi phục" : "Dismiss"}
                    </button>
                  </div>
                </div>
              </article>
            );
          })}
        </div>
      )}
    </div>
  );
}
