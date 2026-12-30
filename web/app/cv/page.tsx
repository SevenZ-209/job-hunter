"use client";

import { useEffect, useState } from "react";
import type { CvProfile } from "@/lib/db";

interface FormState {
  label: string;
  raw_text: string;
  is_active: boolean;
}

const EMPTY_FORM: FormState = {
  label: "",
  raw_text: "",
  is_active: true,
};

function formatDate(iso: string) {
  try {
    return new Intl.DateTimeFormat("vi-VN", {
      dateStyle: "medium",
      timeStyle: "short",
    }).format(new Date(iso));
  } catch {
    return iso;
  }
}

export default function CvManagerPage() {
  const [cvs, setCvs] = useState<CvProfile[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [isFormOpen, setIsFormOpen] = useState(false);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [form, setForm] = useState<FormState>(EMPTY_FORM);
  const [submitting, setSubmitting] = useState(false);

  const [togglingId, setTogglingId] = useState<number | null>(null);
  const [confirmDeleteId, setConfirmDeleteId] = useState<number | null>(null);
  const [deletingId, setDeletingId] = useState<number | null>(null);
  const [expandedIds, setExpandedIds] = useState<Record<number, boolean>>({});

  useEffect(() => {
    let ignore = false;

    async function loadCvs() {
      try {
        const res = await fetch("/api/cvs", { cache: "no-store" });
        const data = await res.json();
        if (!res.ok) {
          throw new Error(data.error || "Không thể tải danh sách CV.");
        }
        if (!ignore) {
          setCvs(data.cvs ?? []);
          setError(null);
        }
      } catch (err) {
        if (!ignore) {
          setError(err instanceof Error ? err.message : "Lỗi kết nối máy chủ.");
        }
      } finally {
        if (!ignore) {
          setLoading(false);
        }
      }
    }

    loadCvs();
    return () => {
      ignore = true;
    };
  }, []);

  function openCreateForm() {
    setEditingId(null);
    setForm(EMPTY_FORM);
    setError(null);
    setNotice(null);
    setIsFormOpen(true);
  }

  function openEditForm(cv: CvProfile) {
    setEditingId(cv.id);
    setForm({
      label: cv.label,
      raw_text: cv.raw_text,
      is_active: cv.is_active,
    });
    setError(null);
    setNotice(null);
    setIsFormOpen(true);
  }

  function closeForm() {
    setIsFormOpen(false);
    setEditingId(null);
    setForm(EMPTY_FORM);
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    setNotice(null);

    try {
      const url = editingId ? `/api/cvs/${editingId}` : "/api/cvs";
      const method = editingId ? "PATCH" : "POST";

      const res = await fetch(url, {
        method,
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(form),
      });
      const data = await res.json();

      if (!res.ok) {
        throw new Error(data.error || "Không thể lưu CV profile.");
      }

      if (editingId) {
        setCvs((prev) => prev.map((c) => (c.id === editingId ? data.cv : c)));
        setNotice(`Đã cập nhật CV "${data.cv.label}".`);
      } else {
        setCvs((prev) => [data.cv, ...prev]);
        setNotice(`Đã thêm CV "${data.cv.label}".`);
      }
      closeForm();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Đã xảy ra lỗi khi lưu.");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleToggleActive(cv: CvProfile) {
    setTogglingId(cv.id);
    setError(null);
    setNotice(null);
    try {
      const res = await fetch(`/api/cvs/${cv.id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ is_active: !cv.is_active }),
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.error || "Không thể đổi trạng thái CV.");
      }
      setCvs((prev) => prev.map((item) => (item.id === cv.id ? data.cv : item)));
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Lỗi cập nhật trạng thái CV."
      );
    } finally {
      setTogglingId(null);
    }
  }

  async function handleDelete(id: number, label: string) {
    setDeletingId(id);
    setError(null);
    setNotice(null);
    try {
      const res = await fetch(`/api/cvs/${id}`, { method: "DELETE" });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.error || "Không thể xóa CV profile.");
      }
      setCvs((prev) => prev.filter((item) => item.id !== id));
      setConfirmDeleteId(null);
      setNotice(`Đã xóa CV "${label}".`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Lỗi khi xóa CV.");
    } finally {
      setDeletingId(null);
    }
  }

  const activeCount = cvs.filter((c) => c.is_active).length;

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            My CVs
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Quản lý các phiên bản CV để Gemini AI đối chiếu và chấm điểm với
            từng tin tuyển dụng.
          </p>
        </div>

        <button
          type="button"
          onClick={openCreateForm}
          className="inline-flex items-center justify-center rounded-lg bg-slate-900 px-4 py-2.5 text-sm font-medium text-white shadow-xs transition-colors hover:bg-slate-800 cursor-pointer"
        >
          + Thêm CV mới
        </button>
      </div>

      {/* Quick Stats */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
          <p className="text-xs font-medium uppercase tracking-wider text-slate-500">
            Tổng CV Profiles
          </p>
          <p className="mt-1 text-2xl font-bold text-slate-900">{cvs.length}</p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
          <p className="text-xs font-medium uppercase tracking-wider text-slate-500">
            Đang kích hoạt (Active)
          </p>
          <p className="mt-1 text-2xl font-bold text-emerald-600">
            {activeCount}
          </p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
          <p className="text-xs font-medium uppercase tracking-wider text-slate-500">
            Đang tạm tắt
          </p>
          <p className="mt-1 text-2xl font-bold text-slate-500">
            {cvs.length - activeCount}
          </p>
        </div>
      </div>

      {/* Alerts */}
      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      )}
      {notice && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          {notice}
        </div>
      )}

      {/* Create / Edit Form */}
      {isFormOpen && (
        <form
          onSubmit={handleSubmit}
          className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm space-y-5"
        >
          <div className="flex items-center justify-between border-b border-slate-100 pb-4">
            <h2 className="text-lg font-semibold text-slate-900">
              {editingId ? "Chỉnh sửa CV Profile" : "Thêm CV Profile mới"}
            </h2>
            <button
              type="button"
              onClick={closeForm}
              className="rounded-md px-2.5 py-1 text-sm text-slate-500 hover:bg-slate-100 hover:text-slate-700 cursor-pointer"
            >
              Đóng
            </button>
          </div>

          <div className="space-y-2">
            <label
              htmlFor="cv-label"
              className="block text-sm font-medium text-slate-700"
            >
              Tên CV (Label) <span className="text-red-500">*</span>
            </label>
            <input
              id="cv-label"
              type="text"
              required
              maxLength={100}
              placeholder="VD: Backend Intern (Java / Spring Boot)"
              value={form.label}
              onChange={(e) => setForm({ ...form, label: e.target.value })}
              className="w-full rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-slate-900 focus:outline-none focus:ring-2 focus:ring-slate-900/10"
            />
            <p className="text-xs text-slate-500">
              {form.label.length}/100 ký tự
            </p>
          </div>

          <div className="space-y-2">
            <label
              htmlFor="cv-raw-text"
              className="block text-sm font-medium text-slate-700"
            >
              Nội dung CV (Plain Text / Markdown){" "}
              <span className="text-red-500">*</span>
            </label>
            <textarea
              id="cv-raw-text"
              required
              rows={12}
              placeholder="Dán toàn bộ nội dung CV của bạn (Skills, Projects, Experience, Education, GPA, Tiếng Anh...)"
              value={form.raw_text}
              onChange={(e) => setForm({ ...form, raw_text: e.target.value })}
              className="w-full rounded-lg border border-slate-300 bg-white px-3.5 py-2.5 font-mono text-sm leading-relaxed text-slate-900 placeholder:font-sans placeholder:text-slate-400 focus:border-slate-900 focus:outline-none focus:ring-2 focus:ring-slate-900/10"
            />
            <p className="text-xs text-slate-500">
              {form.raw_text.trim().length.toLocaleString("vi-VN")} ký tự
            </p>
          </div>

          <label className="flex items-center gap-3 cursor-pointer select-none">
            <input
              type="checkbox"
              checked={form.is_active}
              onChange={(e) =>
                setForm({ ...form, is_active: e.target.checked })
              }
              className="h-4 w-4 rounded border-slate-300 text-slate-900 focus:ring-slate-900"
            />
            <span className="text-sm text-slate-700">
              Kích hoạt CV này (<code className="font-mono text-xs">is_active = true</code>) để dùng khi chấm điểm job
            </span>
          </label>

          <div className="flex items-center justify-end gap-3 pt-2">
            <button
              type="button"
              onClick={closeForm}
              className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 cursor-pointer"
            >
              Hủy
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="rounded-lg bg-slate-900 px-5 py-2 text-sm font-medium text-white shadow-xs hover:bg-slate-800 disabled:opacity-50 cursor-pointer"
            >
              {submitting
                ? "Đang lưu..."
                : editingId
                  ? "Lưu thay đổi"
                  : "Tạo CV Profile"}
            </button>
          </div>
        </form>
      )}

      {/* CV List */}
      {loading ? (
        <div className="space-y-4">
          {[1, 2].map((n) => (
            <div
              key={n}
              className="h-36 animate-pulse rounded-xl border border-slate-200 bg-white p-6"
            />
          ))}
        </div>
      ) : cvs.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white p-12 text-center shadow-xs">
          <h3 className="text-base font-semibold text-slate-900">
            Chưa có CV profile nào
          </h3>
          <p className="mx-auto mt-1.5 max-w-md text-sm text-slate-600">
            Hãy thêm ít nhất một CV (ví dụ: Backend Intern, Full Stack Intern,
            QA/QC Intern) để hệ thống sẵn sàng chấm điểm độ khớp.
          </p>
          <button
            type="button"
            onClick={openCreateForm}
            className="mt-5 inline-flex items-center rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 cursor-pointer"
          >
            + Thêm CV đầu tiên
          </button>
        </div>
      ) : (
        <div className="space-y-4">
          {cvs.map((cv) => {
            const isExpanded = Boolean(expandedIds[cv.id]);
            const isLong = cv.raw_text.length > 320;
            const previewText =
              isExpanded || !isLong
                ? cv.raw_text
                : `${cv.raw_text.slice(0, 320).trimEnd()}...`;

            return (
              <article
                key={cv.id}
                className="rounded-xl border border-slate-200 bg-white p-6 shadow-xs transition-shadow hover:shadow-sm"
              >
                <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2.5">
                      <h2 className="text-lg font-semibold text-slate-900">
                        {cv.label}
                      </h2>
                      <span
                        className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ${
                          cv.is_active
                            ? "bg-emerald-50 text-emerald-700 ring-1 ring-inset ring-emerald-600/20"
                            : "bg-slate-100 text-slate-600 ring-1 ring-inset ring-slate-500/10"
                        }`}
                      >
                        {cv.is_active ? "Đang bật" : "Đang tắt"}
                      </span>
                    </div>
                    <p className="text-xs text-slate-500">
                      ID #{cv.id} · Tạo lúc {formatDate(cv.created_at)} ·{" "}
                      {cv.raw_text.length.toLocaleString("vi-VN")} ký tự
                    </p>
                  </div>

                  {/* Actions */}
                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      role="switch"
                      aria-checked={cv.is_active}
                      aria-label={`Bật/tắt ${cv.label}`}
                      disabled={togglingId === cv.id}
                      onClick={() => handleToggleActive(cv)}
                      className={`relative inline-flex h-6 w-11 shrink-0 items-center rounded-full transition-colors cursor-pointer disabled:opacity-50 ${
                        cv.is_active ? "bg-emerald-600" : "bg-slate-300"
                      }`}
                    >
                      <span
                        className={`inline-block h-4 w-4 transform rounded-full bg-white shadow-xs transition-transform ${
                          cv.is_active ? "translate-x-6" : "translate-x-1"
                        }`}
                      />
                    </button>

                    <button
                      type="button"
                      onClick={() => openEditForm(cv)}
                      className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 cursor-pointer"
                    >
                      Sửa
                    </button>

                    {confirmDeleteId === cv.id ? (
                      <div className="flex items-center gap-1.5">
                        <button
                          type="button"
                          disabled={deletingId === cv.id}
                          onClick={() => handleDelete(cv.id, cv.label)}
                          className="rounded-lg bg-red-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-red-700 disabled:opacity-50 cursor-pointer"
                        >
                          {deletingId === cv.id ? "Đang xóa..." : "Xác nhận"}
                        </button>
                        <button
                          type="button"
                          onClick={() => setConfirmDeleteId(null)}
                          className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-50 cursor-pointer"
                        >
                          Hủy
                        </button>
                      </div>
                    ) : (
                      <button
                        type="button"
                        onClick={() => setConfirmDeleteId(cv.id)}
                        className="rounded-lg border border-red-200 bg-white px-3 py-1.5 text-xs font-medium text-red-600 hover:bg-red-50 cursor-pointer"
                      >
                        Xóa
                      </button>
                    )}
                  </div>
                </div>

                {/* Raw text preview */}
                <div className="mt-4 rounded-lg border border-slate-100 bg-slate-50 p-4">
                  <pre className="whitespace-pre-wrap break-words font-mono text-xs leading-relaxed text-slate-700">
                    {previewText}
                  </pre>
                  {isLong && (
                    <button
                      type="button"
                      onClick={() =>
                        setExpandedIds((prev) => ({
                          ...prev,
                          [cv.id]: !prev[cv.id],
                        }))
                      }
                      className="mt-2.5 text-xs font-medium text-slate-900 underline underline-offset-2 hover:text-slate-700 cursor-pointer"
                    >
                      {isExpanded ? "Thu gọn" : "Xem đầy đủ nội dung CV"}
                    </button>
                  )}
                </div>
              </article>
            );
          })}
        </div>
      )}
    </div>
  );
}
