"use client"

import Link from "next/link"
import { useCallback, useEffect, useRef, useState } from "react"

import { apiFetch } from "../../../lib/api"
import { ASSESSMENTS, CASE_STATUSES, EVENT_LABELS, formatTime, IMAGE_TYPES, NEXT_ACTIONS } from "../../../lib/cases"
import { labelName, LESION_LABELS } from "../../../lib/workspace"
import { useWorkspaceUser } from "../../components/AuthGate"
import CaseImage from "../../components/CaseImage"
import Lightbox from "../../components/Lightbox"

const MAX_IMAGE_SIZE = 15 * 1024 * 1024
const ACCEPTED = ["image/jpeg", "image/png", "image/webp"]

export default function CaseDetail({ params }) {
  const path = `/api/cases/${params.id}`
  const doctor = useWorkspaceUser()?.role === "doctor"
  const [record, setRecord] = useState(null)
  const [error, setError] = useState("")
  const [success, setSuccess] = useState("")
  const [busy, setBusy] = useState("")
  const [photo, setPhoto] = useState(null)
  const [imageType, setImageType] = useState("dermoscopic")
  const [supplement, setSupplement] = useState("")
  const [requestNote, setRequestNote] = useState("")
  const [assessment, setAssessment] = useState("")
  const [label, setLabel] = useState("")
  const [note, setNote] = useState("")
  const [nextAction, setNextAction] = useState("")
  const [heatmaps, setHeatmaps] = useState({})
  const [lightbox, setLightbox] = useState(null)
  const fileInput = useRef(null)

  const load = useCallback(async (signal) => {
    try {
      const data = await apiFetch(path, { signal })
      if (!signal?.aborted) setRecord(data)
    } catch (err) {
      if (!signal?.aborted) setError(err.message)
    }
  }, [path])

  useEffect(() => {
    const controller = new AbortController()
    load(controller.signal)
    return () => controller.abort()
  }, [load])

  async function action(key, body, message, onSaved) {
    if (busy) return
    setBusy(key)
    setError("")
    setSuccess("")
    try {
      const result = await apiFetch(`${path}/${key}`, { method: "POST", body, headers: { "X-Case-Revision": record.updated_at } })
      onSaved?.(result)
      setSuccess(message)
      await load()
    } catch (err) {
      setError(err.message)
      if (err.status === 409) await load()
    } finally {
      setBusy("")
    }
  }

  function attach(event) {
    event.preventDefault()
    if (!photo || busy) return
    if (!ACCEPTED.includes(photo.type) || photo.size > MAX_IMAGE_SIZE || photo.size === 0) {
      setError("Chọn ảnh JPEG, PNG hoặc WebP có dung lượng tối đa 15 MB.")
      return
    }
    const body = new FormData()
    body.append("image_type", imageType)
    body.append("file", photo)
    action("images", body, "Đã thêm ảnh vào hồ sơ.", () => {
      setPhoto(null)
      if (fileInput.current) fileInput.current.value = ""
    })
  }

  function complete(event) {
    event.preventDefault()
    action("complete", JSON.stringify({
      assessment, label: assessment === "label" ? label : null, note: note.trim(), next_action: nextAction,
    }), "Đã hoàn tất kết quả.")
  }

  if (!record) {
    return <main className="workspace py-8">
      <Link href="/cases" className="btn-secondary text-sm">Về danh sách hồ sơ</Link>
      {error ? <div role="alert" className="mt-5 rounded-md bg-rose-50 p-4 text-sm text-rose-800">
        {error} <button className="btn-secondary ml-2 text-sm" type="button" onClick={() => { setError(""); load() }}>Thử lại</button>
      </div> : <p role="status" className="mt-5 text-sm text-slate-600">Đang tải hồ sơ…</p>}
    </main>
  }

  const caseStatus = CASE_STATUSES[record.status]
  const needsInfo = record.status === "needs_info"
  const reviewable = doctor && ["submitted", "in_review"].includes(record.status)
  const hasNewPhoto = record.images.some((item) => new Date(item.created_at) >= new Date(record.updated_at))

  return (
    <main className="workspace py-5 sm:py-7">
      <Link href="/cases" className="text-sm font-semibold text-accent-800 hover:underline">← Danh sách hồ sơ</Link>
      <header className="page-heading mt-3">
        <div>
          <h1 className="page-title break-all">{record.case_code}</h1>
          <p className="mt-1 text-sm text-slate-600">Hồ sơ mô phỏng · {record.patient_code}</p>
        </div>
        <span className={`chip ${caseStatus.tone}`}>{caseStatus.label}</span>
      </header>

      {success && <p role="status" className="mb-4 rounded-lg bg-accent-50 p-3 text-sm font-semibold text-accent-800">{success}</p>}
      {error && <p role="alert" className="mb-4 rounded-lg bg-rose-50 p-3 text-sm text-rose-800">{error}</p>}
      {needsInfo && <section className="mb-5 rounded-md border border-amber-200 bg-amber-50 p-4 text-amber-950">
        <h2 className="font-bold">Yêu cầu bổ sung</h2>
        <p className="mt-1 whitespace-pre-wrap break-words text-sm">{record.supplement_request}</p>
      </section>}

      <div className="grid min-w-0 items-start gap-5 lg:grid-cols-[minmax(0,1.1fr)_minmax(0,0.9fr)]">
        <div className="min-w-0 space-y-5">
          <section className="panel p-4 sm:p-5">
            <h2 className="section-title">Thông tin tiếp nhận</h2>
            <dl className="mt-3 space-y-3 text-sm">
              <div><dt className="font-semibold text-slate-700">Vị trí tổn thương</dt><dd className="break-words text-slate-900">{record.lesion_location}</dd></div>
              <div><dt className="font-semibold text-slate-700">Lý do gửi</dt><dd className="whitespace-pre-wrap break-words text-slate-900">{record.referral_reason}</dd></div>
              <div><dt className="font-semibold text-slate-700">Người tiếp nhận</dt><dd className="break-words text-slate-900">{record.submitted_by_name}</dd></div>
            </dl>
          </section>

          <section className="panel p-4 sm:p-5">
            <h2 className="section-title">Ảnh đính kèm <span className="text-sm font-medium text-slate-600">· {record.images.length}</span></h2>
            {record.images.length === 0 && <p className="mt-3 text-sm text-slate-600">Thêm ít nhất một ảnh trước khi gửi bác sĩ.</p>}
            <div className="mt-3 grid gap-3 sm:grid-cols-2">
              {record.images.map((item) => {
                const imageLabel = IMAGE_TYPES[item.image_type]
                const predictionPath = `images/${item.id}/predict`
                return (
                  <article key={item.id} className="min-w-0 rounded-md border border-slate-200 p-3">
                    <div className="mb-2 flex items-start gap-3">
                      <CaseImage url={item.url} onOpen={(src) => setLightbox({ src, title: imageLabel })} />
                      <div>
                        <h3 className="text-sm font-bold text-slate-950">{imageLabel}</h3>
                        <p className="mt-1 text-xs text-slate-600">{formatTime(item.created_at)}</p>
                      </div>
                    </div>
                    {doctor && item.predicted_class && <p className="mb-2 text-sm text-slate-700">
                      AI gợi ý <strong>{labelName(item.predicted_class)}</strong> · {(item.confidence * 100).toFixed(1)}%
                    </p>}
                    <div className="flex flex-wrap gap-2">
                      {reviewable && item.image_type === "dermoscopic" && !item.prediction_id && !heatmaps[item.id] && (
                        <button type="button" className="btn-secondary text-sm" disabled={Boolean(busy)}
                          onClick={() => action(predictionPath, undefined, "Đã lưu kết quả AI tham khảo.", (result) => {
                            if (result.gradcam_base64) setHeatmaps((old) => ({ ...old, [item.id]: `data:image/png;base64,${result.gradcam_base64}` }))
                          })}>
                          {busy === predictionPath ? "Đang phân tích…" : "Chạy dự đoán AI"}
                        </button>
                      )}
                      {heatmaps[item.id] && <button type="button" className="btn-secondary text-sm"
                        onClick={() => setLightbox({ src: heatmaps[item.id], title: "Bản đồ Grad-CAM" })}>Xem Grad-CAM</button>}
                    </div>
                  </article>
                )
              })}
            </div>
            {record.can_edit && record.images.length < 12 && <form className="mt-4 space-y-3 border-t border-slate-200 pt-4" onSubmit={attach}>
              <h3 className="font-bold text-slate-950">Thêm ảnh</h3>
              <label className="block text-sm font-semibold text-slate-700">Loại ảnh
                <select value={imageType} onChange={(e) => setImageType(e.target.value)} className="field mt-1">
                  {Object.entries(IMAGE_TYPES).map(([key, text]) => <option key={key} value={key}>{text}</option>)}
                </select>
              </label>
              <label className="block text-sm font-semibold text-slate-700">Tệp ảnh
                <input ref={fileInput} type="file" accept={ACCEPTED.join(",")} onChange={(event) => setPhoto(event.target.files?.[0] || null)}
                  className="field mt-1 file:mr-2 file:rounded file:border-0 file:bg-accent-50 file:px-2 file:py-0.5 file:text-accent-800" />
              </label>
              <button type="submit" className="btn-secondary text-sm" disabled={!photo || Boolean(busy)}>
                {busy === "images" ? "Đang lưu ảnh…" : "Lưu ảnh vào hồ sơ"}
              </button>
            </form>}
          </section>
        </div>

        <aside aria-label="Xử lý hồ sơ" className="min-w-0 space-y-5">
          {record.can_edit && <form className="panel space-y-3 p-4 sm:p-5" onSubmit={(event) => {
            event.preventDefault()
            action("submit", JSON.stringify({ note: supplement.trim() }), "Đã gửi hồ sơ cho bác sĩ.", () => setSupplement(""))
          }}>
            <h2 className="section-title">{needsInfo ? "Gửi lại hồ sơ" : "Gửi bác sĩ"}</h2>
            {needsInfo && <label className="block text-sm font-semibold text-slate-700">Thông tin bổ sung
              <textarea maxLength={500} rows={3} className="field mt-1" value={supplement} onChange={(e) => setSupplement(e.target.value)} />
            </label>}
            {needsInfo && !hasNewPhoto && !supplement.trim() && <p className="text-sm text-slate-600">Đính kèm ảnh mới hoặc điền thông tin bổ sung để gửi lại.</p>}
            <button type="submit" className="btn-primary text-sm"
              disabled={Boolean(busy) || !record.images.length || (needsInfo && !hasNewPhoto && !supplement.trim())}>
              {busy === "submit" ? "Đang gửi…" : needsInfo ? "Gửi lại cho bác sĩ" : "Gửi hồ sơ cho bác sĩ"}
            </button>
          </form>}

          {reviewable && <section className="panel p-4 sm:p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="section-title">Xử lý hồ sơ</h2>
              {record.status === "submitted" && <button type="button" disabled={Boolean(busy)} className="btn-secondary text-sm"
                onClick={() => action("start-review", undefined, "Đã chuyển hồ sơ sang Đang xem.")}>Bắt đầu xem</button>}
            </div>
            <details className="mt-4 rounded-md border border-amber-200 bg-amber-50 p-3">
              <summary className="cursor-pointer text-sm font-bold text-amber-950">Yêu cầu bổ sung</summary>
              <form className="mt-3 space-y-2" onSubmit={(event) => {
                event.preventDefault()
                action("request-supplement", JSON.stringify({ note: requestNote.trim() }), "Đã gửi yêu cầu bổ sung.", () => setRequestNote(""))
              }}>
                <label className="block text-sm font-semibold text-slate-700">Thông tin hoặc ảnh cần bổ sung
                  <textarea rows={3} className="field mt-1" required maxLength={500} value={requestNote} onChange={(e) => setRequestNote(e.target.value)} />
                </label>
                <button type="submit" className="btn-secondary text-sm" disabled={Boolean(busy) || !requestNote.trim()}>Gửi yêu cầu bổ sung</button>
              </form>
            </details>

            <form onSubmit={complete} className="mt-4 space-y-3">
              <h3 className="font-bold text-slate-950">Nhận định của bác sĩ</h3>
              <label className="block text-sm font-semibold text-slate-700">Kết quả đánh giá
                <select required className="field mt-1" value={assessment} onChange={(e) => setAssessment(e.target.value)}>
                  <option value="">Chọn kết quả</option>
                  {Object.entries(ASSESSMENTS).map(([key, text]) => <option key={key} value={key}>{text}</option>)}
                </select>
              </label>
              {assessment === "label" && <label className="block text-sm font-semibold text-slate-700">Nhãn xác nhận
                <select required className="field mt-1" value={label} onChange={(e) => setLabel(e.target.value)}>
                  <option value="">Chọn nhãn</option>
                  {Object.entries(LESION_LABELS).map(([key, text]) => <option key={key} value={key}>{text}</option>)}
                </select>
              </label>}
              <label className="block text-sm font-semibold text-slate-700">Ghi chú nhận định
                <textarea required rows={3} maxLength={1000} className="field mt-1" value={note} onChange={(e) => setNote(e.target.value)} />
              </label>
              <label className="block text-sm font-semibold text-slate-700">Bước tiếp theo
                <select required className="field mt-1" value={nextAction} onChange={(e) => setNextAction(e.target.value)}>
                  <option value="">Chọn bước tiếp theo</option>
                  {Object.entries(NEXT_ACTIONS).map(([key, text]) => <option key={key} value={key}>{text}</option>)}
                </select>
              </label>
              <button type="submit" className="btn-primary text-sm"
                disabled={Boolean(busy) || !assessment || (assessment === "label" && !label) || !note.trim() || !nextAction}>Hoàn tất hồ sơ</button>
            </form>
          </section>}

          {record.status === "completed" && <section className="panel border-emerald-200 p-4 sm:p-5">
            <h2 className="section-title">Kết quả của bác sĩ</h2>
            <p className="mt-2 text-sm font-bold text-emerald-900">{record.clinical_label ? labelName(record.clinical_label) : ASSESSMENTS[record.clinical_assessment]}</p>
            <p className="mt-2 whitespace-pre-wrap break-words text-sm text-slate-700">{record.clinical_note}</p>
            <p className="mt-3 text-sm text-slate-700"><strong>Bước tiếp theo</strong> · {NEXT_ACTIONS[record.next_action]}</p>
            <p className="mt-2 break-words text-xs text-slate-600">{record.reviewed_by} · {formatTime(record.reviewed_at)}</p>
          </section>}
          {!doctor && ["submitted", "in_review"].includes(record.status) && <p className="panel p-4 text-sm text-slate-700">
            Hồ sơ đã được gửi. Yêu cầu bổ sung và kết quả sẽ hiển thị tại đây.
          </p>}

          <details className="panel p-4 sm:p-5">
            <summary className="cursor-pointer font-bold text-slate-950">Lịch sử xử lý</summary>
            <ol className="mt-3 divide-y divide-slate-200">
              {record.events.map((entry, index) => <li key={index} className="py-2 text-sm">
                <p className="font-semibold text-slate-900">{EVENT_LABELS[entry.event]}</p>
                <p className="break-words text-xs text-slate-600">{entry.actor} · {formatTime(entry.created_at)}</p>
                {entry.note && <p className="mt-1 whitespace-pre-wrap break-words text-slate-700">{entry.note}</p>}
              </li>)}
            </ol>
          </details>
        </aside>
      </div>
      <Lightbox src={lightbox?.src} title={lightbox?.title} onClose={() => setLightbox(null)} />
    </main>
  )
}
