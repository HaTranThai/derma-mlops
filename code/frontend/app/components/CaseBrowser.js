"use client"

import Link from "next/link"
import { useEffect, useState } from "react"

import { apiFetch } from "../../lib/api"
import { labelName } from "../../lib/workspace"
import { useWorkspaceUser } from "./AuthGate"
import CaseImage from "./CaseImage"
import Lightbox from "./Lightbox"
import ReviewLabelForm, { ConfirmedLabel } from "./ReviewLabelForm"

const PAGE_SIZE = 12
const FILTERS = [
  { id: "all", label: "Tất cả" },
  { id: "pending", label: "Chờ xác nhận" },
  { id: "reviewed", label: "Đã xác nhận" },
]
const timeFormat = new Intl.DateTimeFormat("vi-VN", { dateStyle: "short", timeStyle: "short" })

export default function CaseBrowser({ review = false }) {
  const user = useWorkspaceUser()
  const nurse = user?.role === "nurse"
  const [query, setQuery] = useState({ page: 1, status: "all", q: "" })
  const [searchInput, setSearchInput] = useState("")
  const [data, setData] = useState(null)
  const [error, setError] = useState("")
  const [notice, setNotice] = useState("")
  const [revision, setRevision] = useState(0)
  const [editing, setEditing] = useState(null)
  const [lightbox, setLightbox] = useState(null)
  const { page, status, q } = query
  const endpoint = review ? "/api/reviews/queue" : "/api/predictions"

  useEffect(() => {
    const controller = new AbortController()
    setError("")
    const params = new URLSearchParams({ page, limit: PAGE_SIZE, status, q })
    apiFetch(`${endpoint}?${params}`, { signal: controller.signal }).then((result) => {
      if (controller.signal.aborted) return
      const lastPage = Math.max(1, Math.ceil(result.total / PAGE_SIZE))
      if (page > lastPage) {
        setQuery((old) => ({ ...old, page: lastPage }))
        return
      }
      setData(result)
    }).catch((err) => {
      if (!controller.signal.aborted) setError(err.message)
    })
    return () => controller.abort()
  }, [endpoint, page, q, status, revision])

  function changeQuery(update) {
    setEditing(null)
    setNotice("")
    setData(null)
    setQuery((old) => ({ ...old, ...update }))
    setRevision((old) => old + 1)
  }

  function refreshed(message) {
    setNotice(message)
    setEditing(null)
    setRevision((old) => old + 1)
  }

  function confirmed(record) {
    setData((old) => old && ({
      ...old,
      items: status === "pending"
        ? old.items.filter((item) => item.prediction_id !== record.prediction_id)
        : old.items.map((item) => item.prediction_id === record.prediction_id
          ? { ...item, ...record, review_status: "reviewed" }
          : item),
    }))
    refreshed("Đã lưu nhãn xác nhận.")
  }

  const lastPage = Math.max(1, Math.ceil((data?.total || 0) / PAGE_SIZE))
  const title = review ? "Duyệt ảnh" : nurse ? "Hồ sơ của tôi" : "Lịch sử dự đoán"
  const description = review ? "Xem ảnh gốc và xác nhận nhãn cho các hồ sơ đã dự đoán."
    : nurse ? "Theo dõi các ảnh bạn đã tiếp nhận và nhãn đã được bác sĩ xác nhận."
    : "Tra cứu hồ sơ đã gửi, phiên bản mô hình và kết quả xác nhận."

  return (
    <main className="workspace py-5 sm:py-7">
      <header className="page-heading">
        <div>
          <h1 className="page-title">{title}</h1>
          <p className="mt-2 text-sm leading-relaxed text-slate-600">{description}</p>
        </div>
        <Link href="/" className="btn-secondary text-sm">{nurse ? "Tiếp nhận ảnh mới" : "Dự đoán ảnh mới"}</Link>
      </header>

      <section aria-label="Lọc hồ sơ" className="panel mb-5 flex flex-wrap items-center justify-between gap-3 p-3 sm:p-4">
        <div role="group" aria-label="Trạng thái xác nhận" className="flex flex-wrap gap-1">
          {FILTERS.map((filter) => (
            <button type="button" key={filter.id} aria-pressed={status === filter.id}
                    onClick={() => changeQuery({ page: 1, status: filter.id })}
                    className="workspace-nav">
              {filter.label}
            </button>
          ))}
        </div>
        <form className="flex w-full gap-2 sm:w-auto" onSubmit={(event) => {
          event.preventDefault()
          changeQuery({ page: 1, q: searchInput.trim() })
        }}>
          <input type="search" aria-label="Mã dự đoán" maxLength={40} className="field sm:w-52"
                 placeholder="Tìm theo mã dự đoán" value={searchInput} onChange={(event) => setSearchInput(event.target.value)} />
          <button type="submit" className="btn-secondary shrink-0 text-sm">Tìm</button>
          {q && <button type="button" className="btn-secondary shrink-0 text-sm" onClick={() => {
            setSearchInput("")
            changeQuery({ page: 1, q: "" })
          }}>Xóa lọc</button>}
        </form>
      </section>

      {notice && <p role="status" className="mb-4 rounded-lg bg-accent-50 px-4 py-2.5 text-sm font-semibold text-accent-800">{notice}</p>}
      {error && <div role="alert" className="mb-4 flex flex-wrap items-center justify-between gap-2 rounded-lg bg-rose-50 p-3 text-sm text-rose-800">
        <span>{error}</span>
        <button type="button" className="btn-secondary text-sm" onClick={() => setRevision((old) => old + 1)}>Tải lại</button>
      </div>}
      {!data && !error && <p role="status" className="rounded-md border border-slate-200 bg-white p-5 text-sm text-slate-600">Đang tải hồ sơ…</p>}
      {data && <p className="mb-3 text-sm text-slate-600">{data.total.toLocaleString("vi-VN")} hồ sơ</p>}
      {data?.items.length === 0 && (
        <div className="panel p-8">
          <h2 className="font-bold text-slate-950">Không có hồ sơ phù hợp</h2>
          <p className="mt-1 text-sm text-slate-600">{status === "all" && !q ? "Hồ sơ mới sẽ xuất hiện sau khi ảnh được xử lý và lưu." : "Thử chọn trạng thái khác hoặc xóa từ khóa tìm kiếm."}</p>
        </div>
      )}

      <div className={data?.items.length ? "panel divide-y divide-slate-200" : ""}>
        {data?.items.map((item) => {
          const done = item.review_status === "reviewed"
          const active = editing === item.prediction_id
          return (
            <article key={item.prediction_id} className="p-3 sm:px-4">
              <div className="flex min-w-0 flex-col gap-3 sm:flex-row sm:items-center">
                <div className="flex min-w-0 flex-1 items-center gap-3.5">
                  <CaseImage url={item.image_url} onOpen={setLightbox} />
                  <div className="min-w-0">
                    <h2 className="break-all font-mono text-xs font-bold text-slate-900 sm:text-sm">{item.prediction_id}</h2>
                    <p className="mt-1 text-xs text-slate-600">{timeFormat.format(new Date(item.created_at))}</p>
                    {!nurse && <p className="mt-1.5 text-sm text-slate-600">
                      AI <strong className="text-slate-900">{labelName(item.predicted_class)}</strong> · {(item.confidence * 100).toFixed(1)}%
                    </p>}
                    {!review && !nurse && <p className="mt-1 break-all text-xs text-slate-600">{item.model_version}</p>}
                  </div>
                </div>
                <div className="flex flex-wrap items-center gap-2 sm:w-56 sm:shrink-0 sm:justify-end">
                  {done ? <div className="w-full"><ConfirmedLabel item={item} /></div> : <>
                    <span className="chip bg-amber-50 text-amber-900">Chờ xác nhận</span>
                    {item.is_low_confidence && !nurse && <span className="chip border border-amber-200 text-amber-900">Tin cậy thấp</span>}
                    {review && <button type="button" aria-expanded={active} onClick={() => setEditing(active ? null : item.prediction_id)}
                      className="btn-secondary text-sm">{active ? "Thu lại" : "Duyệt ảnh"}</button>}
                  </>}
                </div>
              </div>
              {review && active && !done && <div className="mt-4">
                <ReviewLabelForm item={item} onConfirmed={confirmed} onConflict={refreshed} />
              </div>}
            </article>
          )
        })}
      </div>

      {data && lastPage > 1 && <nav aria-label="Phân trang hồ sơ" className="mt-6 flex flex-wrap items-center justify-center gap-3">
        <button type="button" className="btn-secondary text-sm" disabled={page <= 1} onClick={() => changeQuery({ page: page - 1 })}>Trang trước</button>
        <span className="text-sm text-slate-600">Trang {page} / {lastPage}</span>
        <button type="button" className="btn-secondary text-sm" disabled={page >= lastPage} onClick={() => changeQuery({ page: page + 1 })}>Trang sau</button>
      </nav>}
      <Lightbox src={lightbox} onClose={() => setLightbox(null)} title="Ảnh gốc" />
    </main>
  )
}
