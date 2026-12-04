"use client"

import { useId, useState } from "react"

import { apiFetch } from "../../lib/api"
import { labelName, LESION_LABELS } from "../../lib/workspace"

const reviewedTime = new Intl.DateTimeFormat("vi-VN", { dateStyle: "short", timeStyle: "short" })

export default function ReviewLabelForm({ item, onConfirmed, onConflict }) {
  const id = useId()
  const [label, setLabel] = useState("")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")

  async function submit(event) {
    event.preventDefault()
    if (!label || busy) return
    setBusy(true)
    setError("")
    try {
      const confirmed = await apiFetch("/api/reviews", {
        method: "POST",
        body: JSON.stringify({ prediction_id: item.prediction_id, review_label: label }),
      })
      onConfirmed(confirmed)
    } catch (err) {
      setError(err.message)
      if (err.status === 409) onConflict?.(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <form className="rounded-md border border-slate-200 bg-slate-50 p-3" onSubmit={submit}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <label htmlFor={id} className="text-sm font-bold text-slate-900">Nhãn bác sĩ xác nhận</label>
        {LESION_LABELS[item.predicted_class] && (
          <button type="button" disabled={busy} onClick={() => setLabel(item.predicted_class)}
                  className="text-sm font-semibold text-accent-800 underline decoration-accent-600 underline-offset-4">
            Dùng nhãn AI
          </button>
        )}
      </div>
      <div className="mt-2 grid gap-2 sm:grid-cols-[minmax(0,1fr)_auto]">
        <select id={id} value={label} onChange={(event) => setLabel(event.target.value)} required disabled={busy} className="field">
          <option value="" disabled>Chọn nhãn sau khi xem ảnh</option>
          {Object.entries(LESION_LABELS).map(([code, name]) => <option key={code} value={code}>{name} ({code})</option>)}
        </select>
        <button type="submit" disabled={!label || busy} className="btn-primary text-sm">
          {busy ? "Đang lưu…" : "Xác nhận nhãn"}
        </button>
      </div>
      {error && <p role="alert" className="mt-2 text-sm text-rose-800">{error}</p>}
    </form>
  )
}

export function ConfirmedLabel({ item }) {
  return (
    <div className="rounded-md border border-slate-200 bg-slate-50 px-3 py-2">
      <p className="text-xs font-semibold text-slate-700">Nhãn đã xác nhận</p>
      <p className="mt-0.5 text-sm font-bold text-slate-950">{labelName(item.review_label) || "—"}</p>
      {item.reviewer && <p className="mt-1 text-xs text-slate-600">
        Bác sĩ {item.reviewer}{item.reviewed_at && <> · {reviewedTime.format(new Date(item.reviewed_at))}</>}
      </p>}
    </div>
  )
}
