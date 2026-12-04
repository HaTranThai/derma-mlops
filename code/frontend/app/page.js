"use client"

import Link from "next/link"
import { useEffect, useRef, useState } from "react"

import { apiFetch } from "../lib/api"
import { labelName } from "../lib/workspace"
import { useWorkspaceUser } from "./components/AuthGate"
import Lightbox from "./components/Lightbox"
import ReviewLabelForm, { ConfirmedLabel } from "./components/ReviewLabelForm"

const IMAGE_TYPES = ["image/jpeg", "image/png", "image/webp"]
const MAX_FILE_BYTES = 15 * 1024 * 1024

export default function Prediction() {
  const user = useWorkspaceUser()
  const isNurse = user?.role === "nurse"
  const isDoctor = user?.role === "doctor"
  const input = useRef(null)
  const [health, setHealth] = useState(null)
  const [file, setFile] = useState(null)
  const [preview, setPreview] = useState(null)
  const [loading, setLoading] = useState(false)
  const [result, setResult] = useState(null)
  const [confirmation, setConfirmation] = useState(null)
  const [error, setError] = useState("")
  const [lightbox, setLightbox] = useState(null)

  useEffect(() => {
    let active = true
    function check() {
      apiFetch("/api/health").then((status) => { if (active) setHealth(status) })
        .catch(() => { if (active) setHealth({ status: "offline" }) })
    }
    check()
    const interval = window.setInterval(check, 15000)
    return () => { active = false; window.clearInterval(interval) }
  }, [])

  useEffect(() => {
    if (!file) return
    const url = URL.createObjectURL(file)
    setPreview(url)
    return () => URL.revokeObjectURL(url)
  }, [file])

  function choose(selected) {
    if (loading) return
    setPreview(null)
    setResult(null)
    setConfirmation(null)
    setError("")
    if (!selected) {
      setFile(null)
      return
    }
    if (!IMAGE_TYPES.includes(selected.type) || selected.size > MAX_FILE_BYTES || selected.size === 0) {
      setFile(null)
      setError("Chọn ảnh JPEG, PNG hoặc WebP có dung lượng từ 1 byte đến 15 MB.")
      return
    }
    setFile(selected)
  }

  async function predict(event) {
    event.preventDefault()
    if (!file || loading) return
    setLoading(true)
    setError("")
    setResult(null)
    setConfirmation(null)
    try {
      const form = new FormData()
      form.append("file", file)
      setResult(await apiFetch("/api/predict", { method: "POST", body: form }))
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  async function readCurrentLabel(message) {
    try {
      const params = new URLSearchParams({ q: result.prediction_id, limit: 1 })
      const page = await apiFetch(`/api/predictions?${params}`)
      const saved = page.items.find((item) => item.prediction_id === result.prediction_id)
      if (saved?.review_status === "reviewed") setConfirmation(saved)
      else setError(message)
    } catch {
      setError(message)
    }
  }

  const online = health?.status === "ok"
  const heatmap = result?.gradcam_base64 ? `data:image/png;base64,${result.gradcam_base64}` : null

  return (
    <main className="workspace py-5 sm:py-7">
      <header className="page-heading">
        <div>
          <h1 className="page-title">{isNurse ? "Tiếp nhận ảnh" : "Dự đoán ảnh tổn thương"}</h1>
          <p className="mt-2 max-w-xl text-sm leading-relaxed text-slate-600">
            {isNurse ? "Tải ảnh soi da để tạo hồ sơ. Hồ sơ đã lưu sẽ tự xuất hiện trong danh sách duyệt của bác sĩ."
              : isDoctor ? "Phân tích ảnh soi da, đối chiếu ảnh gốc và xác nhận nhãn ngay trên kết quả."
              : "Kiểm tra mô hình đang phục vụ bằng ảnh soi da."}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <span role="status" className={`chip ${online ? "badge-success" : "badge-neutral"}`}>
            <span className={`h-2 w-2 rounded-full ${online ? "bg-emerald-600" : "bg-slate-500"}`} aria-hidden="true" />
            {health ? online ? "Mô hình sẵn sàng" : "Mô hình chưa sẵn sàng" : "Đang kiểm tra mô hình"}
          </span>
          <Link href={isDoctor ? "/review" : "/history"} className="btn-secondary text-sm">
            {isDoctor ? "Mở danh sách duyệt" : isNurse ? "Hồ sơ của tôi" : "Lịch sử dự đoán"}
          </Link>
        </div>
      </header>

      <div className="grid min-w-0 items-start gap-5 lg:grid-cols-[minmax(0,0.8fr)_minmax(0,1.2fr)]">
        <section className="panel min-w-0 p-4 sm:p-5" aria-labelledby="input-title">
          <h2 id="input-title" className="section-title">Ảnh đầu vào</h2>
          <form className="mt-4" onSubmit={predict}>
            <input ref={input} type="file" hidden accept={IMAGE_TYPES.join(",")} onChange={(event) => {
              if (event.target.files?.[0]) choose(event.target.files[0])
              event.target.value = ""
            }} />
            {preview ? (
              <button type="button" className="grid aspect-[4/3] w-full place-items-center overflow-hidden rounded-md border border-slate-200 bg-slate-100"
                      onClick={() => setLightbox({ src: preview, title: "Ảnh đầu vào" })} aria-label="Phóng to ảnh đầu vào">
                <img src={preview} alt="Ảnh soi da đã chọn" className="h-full max-h-72 w-full object-contain" />
              </button>
            ) : (
              <button type="button" onClick={() => input.current.click()}
                onDragOver={(event) => event.preventDefault()}
                onDrop={(event) => { event.preventDefault(); choose(event.dataTransfer.files[0]) }}
                className="flex min-h-44 w-full flex-col items-center justify-center gap-2 rounded-md border border-dashed border-slate-300 bg-slate-50 px-4 py-4 text-center hover:bg-accent-50">
                <span className="grid h-10 w-10 place-items-center rounded-lg bg-white text-accent-800" aria-hidden="true">
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" className="h-5 w-5"><path d="M12 16V4m-5 5 5-5 5 5M4 15v4a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-4" /></svg>
                </span>
                <span className="text-sm font-bold text-accent-800">Chọn hoặc kéo ảnh vào đây</span>
                <span className="text-xs text-slate-600">JPEG, PNG hoặc WebP · Tối đa 15 MB</span>
              </button>
            )}
            {file && <p title={file.name} className="mt-2 truncate text-xs text-slate-600">{file.name}</p>}
            <div className="mt-4 flex flex-wrap gap-2">
              <button type="submit" className="btn-primary flex-1 text-sm" disabled={!file || loading}>
                {loading ? "Đang phân tích và lưu…" : isNurse ? "Gửi ảnh để dự đoán" : "Chạy dự đoán"}
              </button>
              {file && <button type="button" className="btn-secondary text-sm" disabled={loading} onClick={() => input.current.click()}>Đổi ảnh</button>}
            </div>
          </form>
          {error && <p role="alert" className="mt-4 rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800">{error}</p>}
        </section>

        <section className="panel min-w-0 p-4 sm:p-5" aria-labelledby="result-title" aria-live="polite">
          <h2 id="result-title" className="section-title">{isNurse ? "Trạng thái hồ sơ" : "Kết quả phân tích"}</h2>
          {!result && <div className="mt-4 flex min-h-48 items-center justify-center rounded-md border border-slate-200 bg-slate-50 p-5 text-center text-sm text-slate-600">
            {loading ? "Đang xử lý ảnh và lưu hồ sơ…" : "Kết quả sẽ xuất hiện sau khi ảnh được xử lý."}
          </div>}
          {result && <div className="mt-4 space-y-4">
            <div className="flex flex-wrap items-start justify-between gap-3 rounded-md border border-slate-200 bg-slate-50 p-4">
              <div className="min-w-0">
                <p className="text-xs font-semibold text-slate-600">Mã dự đoán</p>
                <p className="mt-1 break-all font-mono text-sm font-bold text-slate-950">{result.prediction_id}</p>
              </div>
              <span className={`chip ${confirmation ? "badge-success" : "badge-warning"}`}>
                {confirmation ? "Đã xác nhận" : "Chờ bác sĩ xác nhận"}
              </span>
            </div>
            {isNurse ? (
              <div>
                <p className="text-sm text-slate-700">Ảnh đã được lưu và chuyển vào danh sách duyệt của bác sĩ. Bạn có thể xem nhãn đã xác nhận trong hồ sơ của mình.</p>
                <Link className="btn-secondary mt-3 text-sm" href="/history">Theo dõi hồ sơ</Link>
              </div>
            ) : (
              <>
                <div className="grid gap-4 sm:grid-cols-[minmax(0,1fr)_minmax(0,0.85fr)]">
                  <div>
                    <p className="text-sm font-semibold text-slate-600">Nhãn AI gợi ý</p>
                    <h3 className="mt-1 text-xl font-bold leading-tight text-slate-950">{labelName(result.predicted_class)}</h3>
                    <p className="mt-1 text-sm text-slate-600">Độ tin cậy {(result.confidence * 100).toFixed(1)}%</p>
                    {result.is_low_confidence && <span className="chip badge-warning mt-2">Tin cậy thấp</span>}
                    <div className="mt-4 space-y-2" aria-label="Các nhãn AI xếp hạng cao nhất">
                      {result.top_k.map((entry) => (
                        <div key={entry.class} className="flex items-center justify-between gap-3 text-sm">
                          <span className="text-slate-700">{labelName(entry.class)}</span>
                          <span className="shrink-0 font-semibold tabular-nums text-slate-900">{(entry.probability * 100).toFixed(1)}%</span>
                        </div>
                      ))}
                    </div>
                  </div>
                  {heatmap && <div>
                    <p className="mb-2 text-xs font-semibold text-slate-700">Vùng ảnh ảnh hưởng đến dự đoán</p>
                    <button type="button" onClick={() => setLightbox({ src: heatmap, title: "Bản đồ Grad-CAM" })}
                            className="block aspect-square max-h-44 w-full overflow-hidden rounded-md border border-slate-200 bg-slate-100"
                            aria-label="Phóng to vùng Grad-CAM">
                      <img alt="Bản đồ Grad-CAM" src={heatmap} className="h-full w-full object-contain" />
                    </button>
                  </div>}
                </div>
                {isDoctor && (confirmation
                  ? <ConfirmedLabel item={confirmation} />
                  : <ReviewLabelForm key={result.prediction_id} item={result} onConfirmed={setConfirmation} onConflict={readCurrentLabel} />)}
                <details className="rounded-lg border border-slate-200 px-3 py-2 text-sm text-slate-600">
                  <summary className="cursor-pointer font-semibold text-slate-800">Thông tin kỹ thuật</summary>
                  <dl className="mt-2 grid gap-1 text-xs">
                    <div><dt className="inline font-semibold">Mô hình </dt><dd className="inline break-all">{result.model_version}</dd></div>
                    <div><dt className="inline font-semibold">Dữ liệu </dt><dd className="inline break-all">{result.data_version}</dd></div>
                    <div><dt className="inline font-semibold">Suy luận </dt><dd className="inline">{result.latency_ms} ms</dd></div>
                  </dl>
                </details>
              </>
            )}
          </div>}
        </section>
      </div>

      <Lightbox src={lightbox?.src} title={lightbox?.title} onClose={() => setLightbox(null)} />
    </main>
  )
}
