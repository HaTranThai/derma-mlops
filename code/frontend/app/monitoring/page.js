"use client"

import { useEffect, useState } from "react"

import { apiFetch } from "../../lib/api"

const GRAFANA_URL = "http://localhost:3001"
const LEVEL_LABELS = {
  none: "Chưa phát hiện",
  moderate: "Trung bình",
  significant: "Cao",
}

function percent(value) {
  return `${(value * 100).toFixed(1)}%`
}

function MetricRows({ rows }) {
  return (
    <dl className="divide-y divide-slate-200">
      {rows.map(([label, value]) => (
        <div key={label} className="flex items-baseline justify-between gap-3 px-3.5 py-2.5">
          <dt className="text-sm text-slate-700">{label}</dt>
          <dd className="shrink-0 text-right text-sm font-semibold tabular-nums text-slate-950">{value}</dd>
        </div>
      ))}
    </dl>
  )
}

export default function Monitoring() {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)

  useEffect(() => {
    let active = true
    function load() {
      apiFetch("/api/monitoring?window=200")
        .then((result) => {
          if (active) {
            setData(result)
            setError(null)
          }
        })
        .catch((err) => { if (active) setError(err.message) })
    }
    load()
    const timer = setInterval(load, 5000)
    return () => {
      active = false
      clearInterval(timer)
    }
  }, [])

  const driftLevel = data?.population_drift_level
  const classCounts = data?.class_distribution || []

  return (
    <main className="workspace py-5 sm:py-7">
      <header className="page-heading">
        <div>
          <h1 className="page-title">Giám sát hệ thống</h1>
          <p className="mt-1.5 text-sm text-slate-600">Cập nhật mỗi 5 giây · cửa sổ {data?.window ?? 200} dự đoán gần nhất</p>
        </div>
        <a href={GRAFANA_URL} target="_blank" rel="noreferrer" className="btn-secondary">Mở Grafana ↗</a>
      </header>

      {error && <p role="alert" className="mb-4 rounded-md border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800">{error}</p>}
      {!data && !error && <p role="status" className="text-sm text-slate-600">Đang tải số liệu…</p>}

      {data && (
        <div className="grid min-w-0 items-start gap-4 lg:grid-cols-2">
          <div className="space-y-4">
            <section className="panel">
              <h2 className="section-title border-b border-slate-200 bg-slate-50 px-3.5 py-2">Dự đoán</h2>
              <MetricRows rows={[
                ["Ảnh trong cửa sổ", data.total],
                ["Ảnh nhanh chờ xác nhận", data.review_queue],
                ["Thời gian suy luận trung bình", `${data.avg_latency_ms.toFixed(0)} ms`],
                ["Độ tin cậy trung bình", percent(data.avg_confidence)],
                ["Biên độ tin cậy trung bình", percent(data.avg_confidence_margin)],
              ]} />
            </section>
            <section className="panel">
              <h2 className="section-title border-b border-slate-200 bg-slate-50 px-3.5 py-2">Chất lượng ảnh và dữ liệu</h2>
              <MetricRows rows={[
                ["Ảnh có độ tin cậy thấp", percent(data.low_confidence_rate)],
                ["Bất thường về độ sáng hoặc độ nét", percent(data.input_quality_anomaly_rate ?? data.drift_rate)],
                ["Entropy trung bình", data.avg_prediction_entropy.toFixed(3)],
                ["Thay đổi phân bố (PSI)", `${(data.population_drift_psi ?? 0).toFixed(3)} · ${LEVEL_LABELS[driftLevel] || "—"}`],
              ]} />
            </section>
          </div>

          <section className="panel">
            <h2 className="section-title border-b border-slate-200 bg-slate-50 px-3.5 py-2">Phân bố lớp dự đoán</h2>
            {classCounts.length === 0 && <p className="px-3.5 py-4 text-sm text-slate-600">Chưa có dữ liệu trong cửa sổ.</p>}
            <ul className="divide-y divide-slate-200">
              {classCounts.map(({ label, count }) => {
                const share = data.total ? count / data.total : 0
                return (
                  <li key={label} className="grid grid-cols-[3rem_minmax(0,1fr)_auto] items-center gap-3 px-3.5 py-3 text-sm">
                    <span className="font-semibold text-slate-800">{label}</span>
                    <span className="h-2 overflow-hidden rounded-sm bg-slate-100" aria-hidden="true">
                      <span className="block h-full bg-accent-600" style={{ width: percent(share) }} />
                    </span>
                    <span className="tabular-nums text-slate-600">{count} · {percent(share)}</span>
                  </li>
                )
              })}
            </ul>
          </section>
        </div>
      )}
    </main>
  )
}
