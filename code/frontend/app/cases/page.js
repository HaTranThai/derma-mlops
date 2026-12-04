"use client"

import Link from "next/link"
import { useRouter } from "next/navigation"
import { useEffect, useState } from "react"

import { apiFetch } from "../../lib/api"
import { CASE_STATUSES, formatTime } from "../../lib/cases"
import { useWorkspaceUser } from "../components/AuthGate"

const EMPTY_FORM = { patient_code: "", lesion_location: "", referral_reason: "" }
const LIMIT = 15

export default function Cases() {
  const user = useWorkspaceUser()
  const nurse = user?.role === "nurse"
  const router = useRouter()
  const [data, setData] = useState(null)
  const [status, setStatus] = useState("all")
  const [search, setSearch] = useState("")
  const [query, setQuery] = useState("")
  const [page, setPage] = useState(1)
  const [revision, setRevision] = useState(0)
  const [error, setError] = useState("")
  const [creating, setCreating] = useState(false)
  const [busy, setBusy] = useState(false)
  const [form, setForm] = useState(EMPTY_FORM)
  const [formError, setFormError] = useState("")

  useEffect(() => {
    const controller = new AbortController()
    setData(null)
    setError("")
    const params = new URLSearchParams({ status, q: query, page, limit: LIMIT })
    apiFetch(`/api/cases?${params}`, { signal: controller.signal }).then((value) => {
      if (!controller.signal.aborted) setData(value)
    }).catch((err) => {
      if (!controller.signal.aborted) setError(err.message)
    })
    return () => controller.abort()
  }, [status, query, page, revision])

  function fillSample() {
    const suffix = Date.now().toString(36).slice(-6).toUpperCase()
    setForm({
      patient_code: `BN-DEMO-${suffix}`,
      lesion_location: "Cẳng tay trái",
      referral_reason: "Mô phỏng tiếp nhận ảnh soi da để bác sĩ xem xét.",
    })
  }

  function field(name, value) {
    setForm((previous) => ({ ...previous, [name]: value }))
  }

  async function create(event) {
    event.preventDefault()
    if (busy) return
    setBusy(true)
    setFormError("")
    try {
      const item = await apiFetch("/api/cases", {
        method: "POST",
        body: JSON.stringify({ ...form, patient_code: form.patient_code.trim().toUpperCase() }),
      })
      router.push(`/cases/${item.id}`)
    } catch (err) {
      setFormError(err.message)
      setBusy(false)
    }
  }

  const lastPage = Math.max(1, Math.ceil((data?.total || 0) / LIMIT))

  return (
    <main className="workspace py-5 sm:py-7">
      <header className="page-heading">
        <div>
          <h1 className="page-title">{nurse ? "Tiếp nhận hồ sơ" : "Hồ sơ tổn thương"}</h1>
          <p className="mt-2 text-sm text-slate-600">
            {nurse ? "Tạo hồ sơ mô phỏng, đính kèm ảnh và theo dõi yêu cầu bổ sung."
              : "Xem ảnh và thông tin đi kèm, yêu cầu bổ sung hoặc lưu nhận định."}
          </p>
        </div>
        {nurse && <button type="button" className="btn-primary text-sm" aria-expanded={creating}
          onClick={() => setCreating(!creating)}>{creating ? "Đóng biểu mẫu" : "Tạo hồ sơ"}</button>}
      </header>

      {nurse && creating && (
        <form onSubmit={create} className="panel mb-6 max-w-3xl space-y-4 p-4 sm:p-5">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="font-bold text-slate-950">Thông tin hồ sơ mô phỏng</h2>
              <p className="mt-1 text-sm text-slate-600">Dùng mã giả và mô tả mô phỏng cho hồ sơ demo.</p>
            </div>
            <button type="button" className="btn-secondary text-sm" onClick={fillSample}>Điền thông tin mẫu</button>
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="text-sm font-semibold text-slate-700">Mã bệnh nhân giả
              <input required pattern="BN-DEMO-[A-Z0-9]{1,20}" placeholder="BN-DEMO-001" maxLength={28}
                     className="field mt-1" value={form.patient_code} onChange={(event) => field("patient_code", event.target.value.toUpperCase())} />
            </label>
            <label className="text-sm font-semibold text-slate-700">Vị trí tổn thương
              <input required maxLength={100} placeholder="Ví dụ Cẳng tay trái" className="field mt-1"
                     value={form.lesion_location} onChange={(event) => field("lesion_location", event.target.value)} />
            </label>
          </div>
          <label className="block text-sm font-semibold text-slate-700">Lý do gửi
            <textarea required maxLength={500} rows={3} className="field mt-1"
                      value={form.referral_reason} onChange={(event) => field("referral_reason", event.target.value)} />
          </label>
          <button type="submit" className="btn-primary text-sm" disabled={busy}>{busy ? "Đang tạo…" : "Tạo hồ sơ nháp"}</button>
          {formError && <p role="alert" className="text-sm text-rose-800">{formError}</p>}
        </form>
      )}

      <section className="panel mb-5 flex flex-wrap items-end gap-3 p-3 sm:p-4" aria-label="Tra cứu hồ sơ">
        <label className="w-full text-sm font-semibold text-slate-700 sm:w-auto">Trạng thái
          <select className="field mt-1" value={status} onChange={(event) => { setPage(1); setStatus(event.target.value) }}>
            <option value="all">Tất cả</option>
            {Object.entries(CASE_STATUSES).filter(([key]) => nurse || key !== "draft").map(([key, item]) => <option key={key} value={key}>{item.label}</option>)}
          </select>
        </label>
        <form className="flex min-w-0 flex-1 flex-wrap items-end gap-2" onSubmit={(event) => {
          event.preventDefault()
          setPage(1)
          setQuery(search.trim())
          setRevision((value) => value + 1)
        }}>
          <label className="min-w-0 flex-1 text-sm font-semibold text-slate-700">Mã hồ sơ hoặc mã bệnh nhân
            <input type="search" className="field mt-1" value={search} maxLength={40}
                   onChange={(event) => setSearch(event.target.value)} placeholder="Tìm mã…" />
          </label>
          <button type="submit" className="btn-secondary text-sm">Tìm</button>
        </form>
      </section>
      {error && <div role="alert" className="mb-4 flex items-center justify-between gap-3 rounded-lg bg-rose-50 p-3 text-sm text-rose-800">
        {error}<button className="btn-secondary text-sm" type="button" onClick={() => setRevision((value) => value + 1)}>Tải lại</button>
      </div>}
      {!data && !error && <p role="status" className="text-sm text-slate-600">Đang tải hồ sơ…</p>}
      {data?.items.length === 0 && <div className="panel p-6">
        <h2 className="font-bold text-slate-950">Không có hồ sơ phù hợp</h2>
        <p className="mt-1 text-sm text-slate-600">{nurse ? "Tạo hồ sơ mới hoặc đổi bộ lọc để tìm lại hồ sơ đã gửi." : "Hồ sơ sẽ xuất hiện sau khi điều dưỡng gửi cho bác sĩ."}</p>
      </div>}
      <div className={data?.items.length ? "panel divide-y divide-slate-200" : ""}>
        {data?.items.map((item) => {
          const state = CASE_STATUSES[item.status]
          return (
            <article key={item.id} className="flex flex-wrap items-center justify-between gap-3 px-3 py-2.5 sm:px-4">
              <div className="min-w-0">
                <h2 className="break-all font-mono text-sm font-bold text-slate-950">{item.case_code}</h2>
                <p className="mt-1 text-sm text-slate-700">{item.patient_code} · {item.lesion_location}</p>
                <p className="mt-1 text-xs text-slate-600">Cập nhật {formatTime(item.updated_at)}</p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <span className={`chip ${state.tone}`}>{state.label}</span>
                <Link className="btn-secondary text-sm" href={`/cases/${item.id}`} aria-label={`Mở hồ sơ ${item.case_code}`}>Mở hồ sơ</Link>
              </div>
            </article>
          )
        })}
      </div>
      {lastPage > 1 && <nav aria-label="Phân trang" className="mt-5 flex items-center justify-center gap-3">
        <button className="btn-secondary text-sm" type="button" disabled={page === 1} onClick={() => setPage(page - 1)}>Trang trước</button>
        <span className="text-sm">Trang {page} / {lastPage}</span>
        <button className="btn-secondary text-sm" type="button" disabled={page === lastPage} onClick={() => setPage(page + 1)}>Trang sau</button>
      </nav>}
    </main>
  )
}
