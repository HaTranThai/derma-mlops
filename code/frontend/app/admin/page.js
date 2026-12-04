"use client"

import { useEffect, useState } from "react"

import { apiFetch } from "../../lib/api"
import { getUser } from "../../lib/auth"

function StageBadge({ stage }) {
  const tone = stage === "Production" ? "badge-success" : stage === "Staging" ? "badge-info" : "badge-neutral"
  return <span className={`chip ${tone}`}>{stage}</span>
}

const ARCHS = ["dermalitenet", "mobilenet_v3_small", "shufflenet_v2_x0_5", "squeezenet1_1"]
const FIELD = "field mt-1"
const GATE_METRICS = {
  macro_f1: "Macro-F1",
  melanoma_recall: "Recall melanoma",
  accuracy: "Accuracy",
}
const formatPercent = new Intl.NumberFormat("vi-VN", { style: "percent", maximumFractionDigits: 2 })

function Num({ label, value, onChange, step, hint }) {
  return (
    <label className="block">
      <span className="text-xs font-semibold text-slate-500">{label}</span>
      <input
        type="number"
        step={step || "any"}
        value={value ?? ""}
        onChange={(e) => onChange(e.target.value === "" ? null : Number(e.target.value))}
        className={FIELD}
      />
      {hint && <span className="text-[11px] text-slate-400">{hint}</span>}
    </label>
  )
}

function Txt({ label, value, onChange, hint }) {
  return (
    <label className="block">
      <span className="text-xs font-semibold text-slate-500">{label}</span>
      <input value={value ?? ""} onChange={(e) => onChange(e.target.value)} className={FIELD} />
      {hint && <span className="text-[11px] text-slate-400">{hint}</span>}
    </label>
  )
}

function Toggle({ label, value, onChange }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={Boolean(value)}
      onClick={() => onChange(!value)}
      className="flex items-center gap-2 text-sm font-medium text-slate-600"
    >
      <span
        className={`relative h-6 w-11 rounded-full transition ${
          value ? "bg-accent-700" : "bg-slate-200"
        }`}
      >
        <span
          className={`absolute top-0.5 h-5 w-5 rounded-full bg-white shadow transition-all ${
            value ? "left-[22px]" : "left-0.5"
          }`}
        />
      </span>
      {label}
    </button>
  )
}

function fmtTime(ms) {
  if (!ms) return "—"
  const d = new Date(ms)
  const p = (n) => String(n).padStart(2, "0")
  return `${p(d.getDate())}/${p(d.getMonth() + 1)} ${p(d.getHours())}:${p(d.getMinutes())}`
}

function StatusPill({ label, value, tone = "slate" }) {
  const badge = tone === "green" ? "badge-info" : tone === "amber" ? "badge-warning" : "badge-neutral"
  return (
    <span className={`chip min-w-0 flex-wrap ${badge}`}>
      <span className="text-slate-600">{label}</span>
      <b className="break-all">{value}</b>
    </span>
  )
}

function ComparisonModel({ stage, model }) {
  return (
    <div className="min-w-0 rounded-md border border-slate-200 p-3.5">
      <div className="flex flex-wrap items-center gap-2">
        <StageBadge stage={stage} />
        <span className="font-bold text-slate-950">{model ? `v${model.version}` : "Chưa có phiên bản"}</span>
      </div>
      {model && <p className="mt-2 break-words text-slate-900">{model.arch || "—"} · Tag {model.tag || "—"}</p>}
    </div>
  )
}

function groupGateChecks(checks) {
  const byMetric = new Map()
  for (const check of checks) {
    const previous = byMetric.get(check.metric)
    byMetric.set(check.metric, previous ? { ...previous, passed: previous.passed && check.passed } : check)
  }
  return Array.from(byMetric.values())
}

function triggerDetail(code, check) {
  if (!check) return "Chưa có số liệu"
  if (code === "S1") return `${check.uningested_reviews} / ${check.threshold} review chờ đưa vào tập train`
  if (code === "S2") {
    if (check.note === "not_enough_samples") return `${check.total} / ${check.min_samples} ảnh được yêu cầu`
    return `Ảnh bất thường ${formatPercent.format(check.drift_rate)} (ngưỡng ${formatPercent.format(check.drift_threshold)}) · `
      + `Độ tin cậy thấp ${formatPercent.format(check.low_confidence_rate)} (ngưỡng ${formatPercent.format(check.low_confidence_threshold)})`
  }
  if (check.note === "not_enough_reviews") return `${check.reviewed} / ${check.min_reviews} review để tính accuracy`
  return `Accuracy ${formatPercent.format(check.online_accuracy)} trên ${check.reviewed} review · Ngưỡng ${formatPercent.format(check.min_accuracy)}`
}

function SectionHead({ title, desc, right }) {
  return (
    <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
      <div className="min-w-0 flex-1 basis-52">
        <h2 className="section-title">{title}</h2>
        {desc && (
          <details className="mt-1 text-sm text-slate-600">
            <summary className="w-fit cursor-pointer font-semibold text-accent-800">Hướng dẫn</summary>
            <div className="mt-2 break-words leading-relaxed">{desc}</div>
          </details>
        )}
      </div>
      {right && <div>{right}</div>}
    </div>
  )
}

export default function Admin() {
  const [models, setModels] = useState(null)
  const [gate, setGate] = useState(null)
  const [gateError, setGateError] = useState(null)
  const [comparisonVersion, setComparisonVersion] = useState("")
  const [runs, setRuns] = useState([])
  const [trigger, setTrigger] = useState(null)
  const [config, setConfig] = useState(null)
  const [message, setMessage] = useState(null)
  const [error, setError] = useState(null)
  const [user, setUser] = useState(null)
  const [users, setUsers] = useState([])
  const [newUser, setNewUser] = useState({ username: "", password: "", role: "doctor" })
  const [checkpoint, setCheckpoint] = useState({ model_key: "staging/dermalitenet_candidate.pt", version_tag: "dermalitenet" })
  const [promotion, setPromotion] = useState(null)

  useEffect(() => {
    setUser(getUser())
  }, [])

  async function loadAll() {
    setError(null)
    try {
      const [m, r, c, t, u] = await Promise.all([
        apiFetch("/api/admin/models"),
        apiFetch("/api/admin/runs"),
        apiFetch("/api/admin/config"),
        apiFetch("/api/admin/trigger-status"),
        apiFetch("/api/admin/users"),
      ])
      const versions = m.versions || []
      setModels(versions)
      setComparisonVersion((current) => versions.some((model) =>
        model.stage !== "Production" && String(model.version) === current) ? current : "")
      setRuns(r.runs || [])
      setConfig(c)
      setTrigger(t)
      setUsers(u.users || [])
    } catch (e) {
      setError(e.message)
    }
  }

  useEffect(() => {
    if (user?.role === "admin") loadAll()
  }, [user])

  useEffect(() => {
    if (user?.role !== "admin" || !models) return
    const controller = new AbortController()
    const query = comparisonVersion ? `?version=${encodeURIComponent(comparisonVersion)}` : ""
    setGate(null)
    setGateError(null)
    apiFetch(`/api/admin/gate${query}`, { signal: controller.signal })
      .then((data) => { if (!controller.signal.aborted) setGate(data) })
      .catch((err) => { if (!controller.signal.aborted) setGateError(err.message) })
    return () => controller.abort()
  }, [user, models, comparisonVersion])

  async function action(path, method = "POST") {
    setMessage(null)
    setError(null)
    try {
      const result = await apiFetch(`/api/admin/${path}`, { method })
      if (result.status === "pending_reload") setMessage("Đã phát hành. API đang chờ nạp phiên bản mới.")
      else if (result.status === "triggered") setMessage("Prefect đã nhận yêu cầu retrain. Xem tiến độ ở Lịch sử retrain.")
      else setMessage("Đã hoàn thành thao tác.")
    } catch (e) {
      setError(e.message)
    }
    loadAll()
  }

  async function promoteModel(model) {
    if (model.stage !== "Staging" || promotion?.status === "running") return
    const version = model.version
    setPromotion({ status: "running", version, text: `Đang phát hành v${version} lên Production…` })
    try {
      const result = await apiFetch(`/api/admin/promote/${version}`, { method: "POST" })
      const text = result.status === "pending_reload"
        ? `Đã phát hành v${version}. API đang chờ nạp phiên bản mới.`
        : `Đã phát hành v${version} lên Production.`
      setPromotion({ status: "success", version, text })
      await loadAll()
    } catch (err) {
      setPromotion({ status: "error", version, text: `Promote v${version} bị từ chối. ${err.message}` })
    }
  }

  async function ingestReviews() {
    setError(null)
    setMessage("Đang đưa ảnh review vào tập train + DVC (có thể mất vài chục giây)...")
    try {
      const data = await apiFetch("/api/admin/ingest-reviews", { method: "POST" })
      if (data.note === "khong co review moi") {
        setMessage("Không có review mới để đưa vào tập train.")
      } else {
        if (data.blocked) {
          setMessage(null)
          setError(data.dvc === "busy" ? "Đang có lượt dùng dữ liệu. Thử ingest lại sau."
            : `Dữ liệu chưa sẵn sàng để retrain. Còn ${data.pending ?? 0} ảnh chờ xử lý (${data.dvc}).`)
          return
        }
        const dv = data.data_version ? data.data_version.slice(0, 12) : "—"
        const extra = []
        if (data.leaked) extra.push(`${data.leaked} bị loại (trùng val/test)`)
        if (data.invalid) extra.push(`${data.invalid} ảnh lỗi/sai nhãn`)
        setMessage(`Đã đưa ${data.ingested} ảnh vào train${extra.length ? " | " + extra.join(", ") : ""} | dvc: ${data.dvc} | data version: ${dv}`)
      }
    } catch (e) {
      setError(e.message)
    }
    loadAll()
  }

  async function registerCheckpoint(e) {
    e.preventDefault()
    setError(null)
    setMessage("Đang kiểm tra checkpoint và chấm trên data/val...")
    try {
      const data = await apiFetch("/api/admin/register-checkpoint", {
        method: "POST",
        body: JSON.stringify(checkpoint),
      })
      setMessage(`Đã đăng ký ${data.tag} (${data.arch}) vào Staging`)
      loadAll()
    } catch (err) {
      setError(err.message)
      setMessage(null)
    }
  }

  async function saveConfig() {
    setMessage(null)
    setError(null)
    try {
      await apiFetch("/api/admin/config", {
        method: "PUT",
        body: JSON.stringify(config),
      })
      setMessage("Đã lưu config")
      await loadAll()
    } catch (e) {
      setError(e.message)
    }
  }

  async function createUser(e) {
    e.preventDefault()
    setMessage(null)
    setError(null)
    try {
      await apiFetch("/api/admin/users", { method: "POST", body: JSON.stringify(newUser) })
      setMessage(`Đã tạo tài khoản ${newUser.username} (${newUser.role})`)
      setNewUser({ username: "", password: "", role: "doctor" })
      loadAll()
    } catch (err) {
      setError(err.message)
    }
  }

  async function resetPassword(username) {
    const pw = window.prompt(`Mật khẩu mới cho "${username}" (≥ 6 ký tự):`)
    if (!pw) return
    setMessage(null)
    setError(null)
    try {
      await apiFetch(`/api/admin/users/${encodeURIComponent(username)}/password`, {
        method: "PUT",
        body: JSON.stringify({ password: pw }),
      })
      setMessage(`Đã đặt lại mật khẩu cho ${username}`)
    } catch (err) {
      setError(err.message)
    }
  }

  async function deleteUser(username) {
    if (!window.confirm(`Xoá tài khoản "${username}"?`)) return
    setMessage(null)
    setError(null)
    try {
      await apiFetch(`/api/admin/users/${encodeURIComponent(username)}`, { method: "DELETE" })
      setMessage(`Đã xoá tài khoản ${username}`)
      loadAll()
    } catch (err) {
      setError(err.message)
    }
  }

  const setRoot = (k, v) => setConfig((c) => ({ ...c, [k]: v }))
  const setTrig = (k, v) => setConfig((c) => ({ ...c, trigger: { ...c.trigger, [k]: v } }))
  const setSmoke = (k, v) => setConfig((c) => ({ ...c, smoke: { ...c.smoke, [k]: v } }))
  function toggleArch(a) {
    setConfig((c) => {
      const cur = c.smoke.archs || []
      const next = cur.includes(a) ? cur.filter((x) => x !== a) : [...cur, a]
      return { ...c, smoke: { ...c.smoke, archs: next.length ? next : null } }
    })
  }

  if (user && user.role !== "admin") {
    return (
      <main className="mx-auto max-w-md px-4 py-20">
        <div className="panel p-8 text-center">
          <span className="mx-auto mb-3 grid h-12 w-12 place-items-center rounded-md bg-rose-50 text-rose-500">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="h-6 w-6"><rect x="3" y="11" width="18" height="11" rx="2" /><path d="M7 11V7a5 5 0 0 1 10 0v4" /></svg>
          </span>
          <h1 className="text-xl font-extrabold text-slate-900">Cần quyền Admin</h1>
          <p className="mt-2 text-sm text-slate-500">Tài khoản <b>{user.username}</b> ({user.role}) không có quyền truy cập trang quản trị.</p>
          <a href="/" className="btn-secondary mt-5 inline-flex text-sm">Về trang chính</a>
        </div>
      </main>
    )
  }

  return (
    <main className="workspace py-5 sm:py-7">
      <header className="page-heading">
        <h1 className="page-title">Quản trị hệ thống</h1>
      </header>

      {(() => {
        const prod = models?.find((m) => m.stage === "Production")
        return (
          <div className="mb-4 flex flex-wrap items-center gap-2">
            <StatusPill label="Production" value={prod ? `v${prod.version} · ${prod.arch || "—"}` : "chưa có"} tone={prod ? "green" : "slate"} />
            <StatusPill label="Auto-trigger" value={config?.auto_trigger_enabled ? "BẬT" : "TẮT"} tone={config?.auto_trigger_enabled ? "green" : "slate"} />
            <StatusPill label="Chế độ" value={config?.mode || "—"} tone="indigo" />
            <StatusPill label="Tổng version" value={models?.length ?? "—"} tone="slate" />
          </div>
        )
      })()}

      <nav aria-label="Mục quản trị" className="mb-5 flex flex-wrap gap-2">
        <a className="btn-secondary text-sm" href="#model-registry">Mô hình</a>
        <a className="btn-secondary text-sm" href="#tai-khoan">Tài khoản</a>
        <a className="btn-secondary text-sm" href="#van-hanh">Retrain</a>
        <a className="btn-secondary text-sm" href="#lich-su-retrain">Lịch sử retrain</a>
        <a className="btn-secondary text-sm" href="#cau-hinh">Cấu hình</a>
      </nav>

      {message && (
        <div className="mb-4 rounded-lg border border-green-200 bg-green-50 px-4 py-2 text-sm text-green-700">
          {message}
        </div>
      )}
      {error && (
        <div className="mb-4 rounded-lg border border-red-200 bg-red-50 px-4 py-2 text-sm text-red-700">
          {error}
        </div>
      )}

      <section id="model-registry" className="panel mb-5 p-3.5 sm:p-4 scroll-mt-24">
        <SectionHead
          title="Model Registry"
          desc={<><b>Promote</b> cho phép admin phát hành trực tiếp checkpoint từ Staging lên Production. API xác minh có thể nạp checkpoint trước khi phát hành.</>}
          right={<button onClick={() => action("seed-models")} className="btn-secondary text-sm">Đăng ký checkpoint cục bộ</button>}
        />
        <form onSubmit={registerCheckpoint} className="mb-5 grid gap-3 rounded-md border border-slate-100 bg-slate-50/60 p-4 md:grid-cols-[1fr_14rem_auto] md:items-end">
          <Txt
            label="MinIO model key"
            value={checkpoint.model_key}
            onChange={(value) => setCheckpoint((current) => ({ ...current, model_key: value }))}
            hint="Bucket models, ví dụ staging/dermalitenet_candidate.pt"
          />
          <Txt
            label="Version tag"
            value={checkpoint.version_tag}
            onChange={(value) => setCheckpoint((current) => ({ ...current, version_tag: value }))}
          />
          <button type="submit" className="btn-secondary text-sm">Đăng ký checkpoint</button>
        </form>
        <p className="mb-3 text-sm text-slate-600">Chỉ phiên bản ở Staging mới có thể Promote.</p>
        {promotion && (
          <p role={promotion.status === "error" ? "alert" : "status"}
             className={`mb-3 rounded-md border px-3 py-2 text-sm ${promotion.status === "error"
               ? "border-rose-200 bg-rose-50 text-rose-800" : "border-slate-200 bg-slate-50 text-slate-800"}`}>
            {promotion.text}
          </p>
        )}
        <div className="max-w-full overflow-x-auto" tabIndex={0} role="region" aria-label="Phiên bản mô hình">
          <table className="data-table w-full min-w-max text-sm">
            <thead>
              <tr className="text-left text-slate-400">
                <th className="pb-2">Version</th>
                <th>Tag</th>
                <th>Kiến trúc</th>
                <th>Stage</th>
                <th>Tín hiệu</th>
                <th>Thời gian</th>
                <th>macro_f1</th>
                <th>mel_recall</th>
                <th>accuracy</th>
                <th>Params</th>
                <th>P95 (ms)</th>
                <th>Train (s)</th>
                <th>CKPT (MB)</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {models?.map((m) => (
                <tr key={m.version} className="border-t border-slate-100">
                  <td className="py-2">{m.version}</td>
                  <td>{m.tag}</td>
                  <td className="font-mono text-xs text-slate-500">{m.arch || "—"}</td>
                  <td>
                    <StageBadge stage={m.stage} />
                  </td>
                  <td>
                    <span className="rounded bg-slate-100 px-2 py-0.5 font-mono text-xs text-slate-600">
                      {m.trigger || "—"}
                    </span>
                  </td>
                  <td className="whitespace-nowrap text-xs text-slate-500">{fmtTime(m.created)}</td>
                  <td>{(m.metrics.macro_f1 ?? 0).toFixed(3)}</td>
                  <td>{(m.metrics.melanoma_recall ?? 0).toFixed(3)}</td>
                  <td>{(m.metrics.accuracy ?? 0).toFixed(3)}</td>
                  <td>{m.metrics.parameter_count ? Number(m.metrics.parameter_count).toLocaleString() : "—"}</td>
                  <td>{m.metrics.latency_p95_ms != null ? Number(m.metrics.latency_p95_ms).toFixed(2) : "—"}</td>
                  <td>{m.metrics.train_seconds != null ? Number(m.metrics.train_seconds).toFixed(1) : "—"}</td>
                  <td>{m.metrics.checkpoint_size_mb != null ? Number(m.metrics.checkpoint_size_mb).toFixed(2) : "—"}</td>
                  <td className="text-right">
                    {m.stage === "Staging" && (
                      <button
                        type="button"
                        onClick={() => promoteModel(m)}
                        disabled={promotion?.status === "running"}
                        aria-label={`Promote v${m.version}`}
                        className="rounded border border-slate-300 px-2 py-1 text-xs hover:bg-slate-100 disabled:cursor-wait disabled:opacity-60"
                      >
                        {promotion?.status === "running" && promotion.version === m.version ? "Đang phát hành…" : "Promote"}
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section id="tai-khoan" className="panel mb-5 p-3.5 sm:p-4 scroll-mt-24">
        <SectionHead
          title="Quản lý người dùng"
          desc={<><b>Bác sĩ</b> dự đoán và xác nhận nhãn. <b>Điều dưỡng</b> tiếp nhận ảnh và theo dõi hồ sơ của mình. <b>Quản trị viên</b> quản lý tài khoản, mô hình và vận hành.</>}
        />
        <form onSubmit={createUser} className="mb-5 flex flex-wrap items-end gap-3">
          <label className="block">
            <span className="text-xs font-semibold text-slate-500">Tài khoản</span>
            <input
              value={newUser.username}
              onChange={(e) => setNewUser((u) => ({ ...u, username: e.target.value }))}
              className={`${FIELD} w-44`}
              placeholder="vd: bs.an"
              autoComplete="off"
            />
          </label>
          <label className="block">
            <span className="text-xs font-semibold text-slate-500">Mật khẩu</span>
            <input
              type="password"
              value={newUser.password}
              onChange={(e) => setNewUser((u) => ({ ...u, password: e.target.value }))}
              className={`${FIELD} w-44`}
              placeholder="≥ 6 ký tự"
              autoComplete="new-password"
            />
          </label>
          <label className="block">
            <span className="text-xs font-semibold text-slate-500">Vai trò</span>
            <select
              value={newUser.role}
              onChange={(e) => setNewUser((u) => ({ ...u, role: e.target.value }))}
              className={`${FIELD} w-40`}
            >
              <option value="doctor">Bác sĩ (doctor)</option>
              <option value="nurse">Điều dưỡng (nurse)</option>
              <option value="admin">Quản trị (admin)</option>
            </select>
          </label>
          <button type="submit" className="btn-primary px-4 py-2 text-sm">Thêm tài khoản</button>
        </form>
        <div className="max-w-full overflow-x-auto" tabIndex={0} role="region" aria-label="Danh sách tài khoản">
          <table className="data-table w-full min-w-max text-sm">
            <thead>
              <tr className="text-left text-slate-400">
                <th className="pb-2">Tài khoản</th>
                <th>Vai trò</th>
                <th>Tạo lúc</th>
                <th className="text-right">Thao tác</th>
              </tr>
            </thead>
            <tbody>
              {users.map((u) => (
                <tr key={u.username} className="border-t border-slate-100">
                  <td className="py-2 font-medium">
                    {u.username}
                    {u.username === user?.username && <span className="ml-2 text-xs text-slate-400">(bạn)</span>}
                  </td>
                  <td>
                    <span
                      className={`rounded-full px-2 py-0.5 text-xs ${
                        u.role === "admin"
                          ? "bg-accent-50 text-accent-800"
                          : u.role === "nurse"
                            ? "bg-accent-50 text-accent-700"
                            : "bg-slate-100 text-slate-600"
                      }`}
                    >
                      {u.role}
                    </span>
                  </td>
                  <td className="whitespace-nowrap text-xs text-slate-500">
                    {u.created_at ? new Date(u.created_at).toLocaleString() : "—"}
                  </td>
                  <td className="text-right">
                    <button
                      onClick={() => resetPassword(u.username)}
                      className="mr-2 rounded border border-slate-300 px-2 py-1 text-xs hover:bg-slate-100"
                    >
                      Đổi mật khẩu
                    </button>
                    <button
                      onClick={() => deleteUser(u.username)}
                      disabled={u.username === user?.username}
                      className="rounded border border-rose-200 px-2 py-1 text-xs text-rose-600 hover:bg-rose-50 disabled:cursor-not-allowed disabled:opacity-40"
                    >
                      Xoá
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section id="van-hanh" className="panel mb-5 p-3.5 sm:p-4 scroll-mt-24">
        <SectionHead
          title="Retrain và so sánh mô hình"
          desc={<><b>Chạy retrain</b> sử dụng cấu hình đã lưu. Chế độ <code>smoke</code> huấn luyện ứng viên mới. Chế độ <code>artifact</code> dùng phiên bản Staging có số phiên bản cao nhất. Prefect chấm ứng viên qua gate trước khi tự phát hành.</>}
          right={<a href="#model-registry" className="btn-secondary text-sm">Promote thủ công</a>}
        />
        <div className="mb-5 flex flex-wrap gap-2.5">
          <button onClick={() => action("retrain")} className="btn-primary px-4 py-2 text-sm" title="Chạy Prefect theo cấu hình đã lưu">Chạy retrain</button>
          <button onClick={ingestReviews} className="btn-secondary text-sm" title="Tải ảnh đã review từ MinIO vào data/subset + dvc push">Đưa review vào tập train</button>
          <button onClick={() => action("eval-production-val")} className="btn-secondary text-sm" title="Tính lại chỉ số của Production trên tập validation">Chấm lại Production</button>
          <button onClick={() => action("reload-model")} className="btn-secondary text-sm" title="Đọc lại checkpoint Production đã công bố trên MinIO">Nạp lại Production</button>
        </div>
        <div className="mb-4 max-w-sm">
          <label htmlFor="comparison-version" className="font-semibold text-slate-950">Phiên bản để xem so sánh</label>
          <select id="comparison-version" className={FIELD} value={comparisonVersion} disabled={!models}
            onChange={(event) => {
              setComparisonVersion(event.target.value)
              setGate(null)
              setGateError(null)
            }}>
            <option value="">Staging mới nhất (mặc định)</option>
            {models?.filter((model) => model.stage !== "Production").reverse().map((model) => (
              <option key={model.version} value={model.version}>
                v{model.version} · {model.arch || "—"} · {model.stage}
              </option>
            ))}
          </select>
        </div>
        {gate ? (
          <>
            <div className="mb-4 grid gap-3 sm:grid-cols-2">
              <ComparisonModel stage="Production" model={gate.production} />
              <ComparisonModel stage={gate.candidate?.stage || "Staging"} model={gate.candidate} />
            </div>
            {gate.gate ? (
              <div>
                <div className="mb-2 flex flex-wrap items-baseline justify-between gap-2">
                  <h3 className="font-semibold text-slate-950">Đối chiếu chỉ số đã lưu</h3>
                  <span className={`chip ${gate.gate.passed ? "badge-success" : "badge-warning"}`}>
                    {gate.gate.passed ? "Đạt theo số liệu đã lưu" : "Chưa đạt theo số liệu đã lưu"}
                  </span>
                </div>
                <div className="max-w-full overflow-x-auto" tabIndex={0} role="region" aria-label="Đối chiếu Production với phiên bản đã chọn">
                  <table className="data-table w-full min-w-max text-sm">
                    <thead>
                      <tr className="text-left">
                        <th scope="col">Chỉ số</th>
                        <th scope="col">Production v{gate.production.version}</th>
                        <th scope="col">{gate.candidate.stage} v{gate.candidate.version}</th>
                        <th scope="col">Kết quả tham khảo</th>
                      </tr>
                    </thead>
                    <tbody>
                      {groupGateChecks(gate.gate.checks).map((c) => (
                        <tr key={c.metric} className="border-t border-slate-100">
                          <th scope="row" className="text-left font-semibold">
                            {GATE_METRICS[c.metric] || c.metric}
                          </th>
                          <td>{c.production == null ? "—" : formatPercent.format(c.production)}</td>
                          <td>{c.candidate == null ? "—" : formatPercent.format(c.candidate)}</td>
                          <td className={c.passed ? "text-green-700" : "text-red-700"}>{c.passed ? "Đạt" : "Chưa đạt"}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            ) : (
              <p className="rounded-md bg-slate-50 p-3 text-slate-800">
                {gate.production && gate.candidate ? "Chưa có kết quả đối chiếu từ các chỉ số đã lưu."
                  : "Cần một bản Production và một phiên bản khác để đối chiếu."}
              </p>
            )}
          </>
        ) : (
          <p role="status" className="rounded-md bg-slate-50 p-3 text-slate-800">
            {gateError || (error && !models ? "Chưa tải được thông tin đối chiếu." : "Đang tải thông tin đối chiếu…")}
          </p>
        )}
      </section>

      <section className="panel mb-5 p-3.5 sm:p-4">
        <SectionHead
          title="Tín hiệu retrain"
          desc={<>Công tắc <b>Tự động kích hoạt S1–S3</b> điều khiển việc gửi yêu cầu đến Prefect. Bảng bên dưới hiển thị kết quả kiểm tra ngưỡng của từng tín hiệu.</>}
          right={<div className="flex flex-wrap gap-2">
            <a href="#cau-hinh" className="btn-secondary text-sm">Cấu hình bật/tắt</a>
            <button type="button" onClick={loadAll} className="btn-secondary text-sm">Làm mới</button>
          </div>}
        />
        {trigger ? (
          <div>
            <div className="mb-3 flex flex-wrap gap-x-5 gap-y-2 text-sm text-slate-800">
              <span>Tự động S1–S3 <b>{trigger.enabled ? "Đang bật" : "Đang tắt"}</b></span>
              <span>Thời gian chờ <b>{trigger.cooldown_ok ? "Đã qua" : "Chưa qua"}</b></span>
              {trigger.would_trigger && <b className="text-amber-900">Đủ điều kiện gửi yêu cầu retrain</b>}
            </div>
            {Boolean(trigger.waiting_for_reset?.length) && (
              <p className="mb-3 text-sm text-slate-800">
                Đã ghi nhận <b>{trigger.waiting_for_reset.join(", ")}</b>. Tín hiệu cần về Chưa đạt ngưỡng trước khi kích hoạt lại.
              </p>
            )}
            <div className="max-w-full overflow-x-auto" tabIndex={0} role="region" aria-label="Tín hiệu retrain">
              <table className="data-table w-full min-w-max text-sm">
                <thead>
                  <tr className="text-left text-slate-400">
                    <th className="pb-2">Tín hiệu</th>
                    <th>Mô tả</th>
                    <th>Điều kiện</th>
                    <th>Chi tiết</th>
                  </tr>
                </thead>
                <tbody>
                  {[
                    ["S1", "Review mới"],
                    ["S2", "Chất lượng ảnh / độ tin cậy"],
                    ["S3", "Accuracy trên ảnh đã duyệt"],
                  ].map(([code, label]) => {
                    const check = trigger.checks?.[code]
                    return (
                      <tr key={code} className="border-t border-slate-100 align-top">
                        <td className="py-2 font-medium">{code}</td>
                        <td>{label}</td>
                        <td>
                          <span className={`chip ${check?.fired ? "badge-warning" : "badge-neutral"}`}>
                            {check?.fired ? "Đạt ngưỡng" : check ? "Chưa đạt ngưỡng" : "Chưa có số liệu"}
                          </span>
                        </td>
                        <td className="text-slate-800">{triggerDetail(code, check)}</td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
            <p className="mt-3 text-sm text-slate-800">
              <b>S4 · Lịch định kỳ</b> được bật hoặc tạm dừng trong Prefect. Khởi động lại worker sau khi đổi lịch cron.
            </p>
          </div>
        ) : (
          <p className="text-sm text-slate-500">Đang tải…</p>
        )}
      </section>

      <section id="lich-su-retrain" className="panel mb-5 p-3.5 sm:p-4 scroll-mt-24">
        <SectionHead
          title="Lịch sử retrain và phát hành"
          desc={<>Xem kết quả gate của các lượt retrain và các lần admin phát hành trực tiếp. <code>skip_no_new_data</code> cho biết snapshot đã được xử lý ở lượt trước.</>}
        />
        {runs.length === 0 ? (
          <p className="text-sm text-slate-500">Chưa có lần retrain nào.</p>
        ) : (
          <div className="max-w-full overflow-x-auto" tabIndex={0} role="region" aria-label="Các lượt retrain">
            <table className="data-table w-full min-w-max text-sm">
              <thead>
                <tr className="text-left text-slate-400">
                  <th className="pb-2">#</th>
                  <th>Thời gian</th>
                  <th>Trigger</th>
                  <th>Mode</th>
                  <th>Gate</th>
                  <th>Promoted</th>
                  <th>Chuyển</th>
                  <th>So sánh</th>
                </tr>
              </thead>
              <tbody>
                {runs.map((r) => (
                  <tr key={r.id} className="border-t border-slate-100">
                    <td className="py-1">{r.id}</td>
                    <td className="text-slate-500">{new Date(r.triggered_at).toLocaleString()}</td>
                    <td>{r.trigger_reason}</td>
                    <td>{r.mode === "direct" ? "Phát hành trực tiếp" : r.mode}</td>
                    <td>{r.gate_passed === null ? "—" : r.gate_passed ? "pass" : "fail"}</td>
                    <td>{r.promoted ? "✓" : "—"}</td>
                    <td className="text-slate-500">
                      {r.production_tag} → {r.candidate_tag}
                    </td>
                    <td>
                      {r.detail?.trained?.candidates?.length ? (
                        <details className="min-w-80 text-xs">
                          <summary className="cursor-pointer text-cyan-700">
                            {r.detail.trained.candidates.length} model · {r.detail.trained.comparison_mode}
                          </summary>
                          <div className="mt-2 rounded-lg bg-slate-50 p-2">
                            <div className="mb-1 text-slate-500">
                              CPU: {r.detail.trained.system?.cpu_model || "—"} · RAM {r.detail.trained.system?.ram_total_mb || 0} MB
                            </div>
                            {r.detail.production?.metrics && (
                              <div className="grid grid-cols-5 gap-2 border-t border-slate-200 py-1 font-mono text-slate-800">
                                <span>Production cũ</span>
                                <span>F1 {Number(r.detail.production.metrics.macro_f1 || 0).toFixed(3)}</span>
                                <span>P95 {Number(r.detail.production.metrics.latency_p95_ms || 0).toFixed(2)}ms</span>
                                <span>checkpoint</span>
                                <span>{Number(r.detail.production.metrics.parameter_count || 0).toLocaleString()} params</span>
                              </div>
                            )}
                            {r.detail.trained.candidates.map((candidate) => (
                              <div key={candidate.version} className="border-t border-slate-200 py-1.5 font-mono">
                                <div className="font-semibold text-slate-700">
                                  {candidate.arch} · F1 {Number(candidate.metrics?.macro_f1 || 0).toFixed(3)} · accuracy {Number(candidate.metrics?.accuracy || 0).toFixed(3)}
                                </div>
                                <div className="text-slate-500">
                                  Train {Number(candidate.metrics?.train_seconds || 0).toFixed(1)}s · eval {Number(candidate.metrics?.eval_seconds || 0).toFixed(1)}s · {Number(candidate.metrics?.train_images_per_sec || 0).toFixed(1)} ảnh/s
                                </div>
                                <div className="text-slate-500">
                                  Latency P50/P95 {Number(candidate.metrics?.latency_p50_ms || 0).toFixed(2)}/{Number(candidate.metrics?.latency_p95_ms || 0).toFixed(2)}ms · inference {Number(candidate.metrics?.throughput_images_per_sec || 0).toFixed(1)} ảnh/s
                                </div>
                                <div className="text-slate-500">
                                  {Number(candidate.metrics?.parameter_count || 0).toLocaleString()} params · FP32 {Number(candidate.metrics?.fp32_size_mb || 0).toFixed(2)}MB · checkpoint {Number(candidate.metrics?.checkpoint_size_mb || 0).toFixed(2)}MB
                                </div>
                                <div className="text-slate-500">
                                  RSS {Number(candidate.metrics?.process_rss_after_mb || 0).toFixed(1)}MB · peak {Number(candidate.metrics?.process_peak_rss_mb || 0).toFixed(1)}MB · CPU {Number(candidate.metrics?.process_cpu_percent_capacity || 0).toFixed(1)}%
                                </div>
                              </div>
                            ))}
                          </div>
                        </details>
                      ) : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section id="cau-hinh" className="panel p-5 scroll-mt-24">
        <SectionHead
          title="Cấu hình retrain"
          desc={<>Áp dụng khi bấm <b>Chạy retrain</b> và khi tín hiệu tự động kích hoạt. Lưu cấu hình để áp dụng thay đổi cho lượt tiếp theo.</>}
          right={<button onClick={saveConfig} className="btn-primary px-4 py-2 text-sm">Lưu config</button>}
        />

        {!config ? (
          <p className="text-sm text-slate-500">Đang tải…</p>
        ) : (
          <div className="space-y-6">
            <div className="flex flex-wrap items-end gap-6">
              <label className="block">
                <span className="text-xs font-semibold text-slate-500">Chế độ retrain</span>
                <select value={config.mode} onChange={(e) => setRoot("mode", e.target.value)} className={`${FIELD} w-60`}>
                  <option value="smoke">smoke (train model mới)</option>
                  <option value="artifact">artifact (chỉ duyệt model có sẵn)</option>
                </select>
              </label>
              <div className="pb-2">
                <Toggle label="Tự động kích hoạt S1–S3" value={config.auto_trigger_enabled} onChange={(v) => setRoot("auto_trigger_enabled", v)} />
              </div>
            </div>

            <div>
              <h3 className="mb-2 text-sm font-bold text-slate-700">Tín hiệu trigger</h3>
              <div className="grid grid-cols-2 gap-3 md:grid-cols-3">
                <Num label="S1 · review tối thiểu" value={config.trigger.min_reviewed_images} onChange={(v) => setTrig("min_reviewed_images", v)} />
                <Num label="S2 · ngưỡng drift" value={config.trigger.drift_rate_threshold} onChange={(v) => setTrig("drift_rate_threshold", v)} step="0.05" />
                <Num label="S2 · ngưỡng low-conf" value={config.trigger.low_confidence_rate_threshold} onChange={(v) => setTrig("low_confidence_rate_threshold", v)} step="0.05" />
                <Num label="S2 · mẫu tối thiểu" value={config.trigger.min_samples} onChange={(v) => setTrig("min_samples", v)} />
                <Num label="S2 · cửa sổ" value={config.trigger.auto_window} onChange={(v) => setTrig("auto_window", v)} />
                <Num label="S3 · accuracy tối thiểu" value={config.trigger.perf_min_accuracy} onChange={(v) => setTrig("perf_min_accuracy", v)} step="0.05" />
                <Num label="S3 · review tối thiểu" value={config.trigger.perf_min_reviews} onChange={(v) => setTrig("perf_min_reviews", v)} />
                <Num label="S3 · cửa sổ" value={config.trigger.perf_window} onChange={(v) => setTrig("perf_window", v)} />
                <Num label="Cooldown (phút)" value={config.trigger.cooldown_minutes} onChange={(v) => setTrig("cooldown_minutes", v)} />
                <Num label="Chu kỳ kiểm tra (giây)" value={config.trigger.auto_check_interval_seconds} onChange={(v) => setTrig("auto_check_interval_seconds", v)} />
                <Txt label="S4 · lịch cron" value={config.trigger.schedule_cron} onChange={(v) => setTrig("schedule_cron", v)} hint="đổi xong restart prefect-worker" />
              </div>
            </div>

            <div>
              <h3 className="mb-2 text-sm font-bold text-slate-700">Smoke retrain (train thật)</h3>
              <div className="mb-3 grid gap-3 md:grid-cols-[18rem_1fr] md:items-end">
                <label className="block">
                  <span className="text-xs font-semibold text-slate-500">Cách chạy model</span>
                  <select
                    value={config.smoke.comparison_mode || "single"}
                    onChange={(e) => setSmoke("comparison_mode", e.target.value)}
                    className={FIELD}
                  >
                    <option value="single">Một model chính</option>
                    <option value="selected">Các model được chọn</option>
                    <option value="all">Tất cả model nhẹ</option>
                  </select>
                </label>
                <p className="rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-700">
                  <b>single:</b> chỉ train “Model đơn”. <b>selected:</b> train các nút đã chọn. <b>all:</b> train cả 4 model,
                  chọn Macro-F1 cao nhất rồi mới so với checkpoint Production cũ qua Gate.
                </p>
              </div>
              <div className="mb-3">
                <span className="text-xs font-semibold text-slate-500">
                  Kiến trúc train để so sánh <span className="font-normal text-slate-400">(chọn ≥1; bỏ trống = dùng model đơn bên dưới)</span>
                </span>
                <div className="mt-1.5 flex flex-wrap gap-2">
                  {ARCHS.map((a) => {
                    const on = (config.smoke.archs || []).includes(a)
                    return (
                      <button
                        key={a}
                        type="button"
                        onClick={() => toggleArch(a)}
                        className={`rounded-md px-3 py-1.5 text-sm font-medium transition ${
                          on
                            ? "border border-accent-100 bg-accent-50 text-accent-800"
                            : "border border-slate-200 text-slate-500 hover:bg-slate-100"
                        }`}
                      >
                        {on ? "✓ " : ""}{a}
                      </button>
                    )
                  })}
                </div>
              </div>
              <div className="grid grid-cols-2 gap-3 md:grid-cols-3">
                <label className="block">
                  <span className="text-xs font-semibold text-slate-500">Model đơn</span>
                  <select value={config.smoke.arch} onChange={(e) => setSmoke("arch", e.target.value)} className={FIELD}>
                    {ARCHS.map((a) => (
                      <option key={a} value={a}>{a}</option>
                    ))}
                  </select>
                </label>
                <Num label="Ảnh/lớp (trống = tất cả)" value={config.smoke.subset_per_class} onChange={(v) => setSmoke("subset_per_class", v)} />
                <Num label="Epochs" value={config.smoke.epochs} onChange={(v) => setSmoke("epochs", v)} />
                <Num label="Batch size" value={config.smoke.batch_size} onChange={(v) => setSmoke("batch_size", v)} />
                <Num label="Learning rate" value={config.smoke.learning_rate} onChange={(v) => setSmoke("learning_rate", v)} step="0.0001" />
                <Num label="Val fraction" value={config.smoke.val_fraction} onChange={(v) => setSmoke("val_fraction", v)} step="0.05" />
                <Num label="Seed" value={config.smoke.seed} onChange={(v) => setSmoke("seed", v)} />
                <Num label="Benchmark warmup" value={config.smoke.benchmark_warmup ?? 5} onChange={(v) => setSmoke("benchmark_warmup", v)} />
                <Num label="Benchmark số lượt" value={config.smoke.benchmark_runs ?? 30} onChange={(v) => setSmoke("benchmark_runs", v)} />
                <Txt label="Tag phiên bản" value={config.smoke.version_tag} onChange={(v) => setSmoke("version_tag", v)} />
              </div>
              <div className="mt-3">
                <Toggle label="Freeze backbone (chỉ train head)" value={config.smoke.freeze_backbone} onChange={(v) => setSmoke("freeze_backbone", v)} />
                <div className="mt-2">
                  <Toggle label="Warm-start từ Production (tắt khi benchmark công bằng)" value={config.smoke.warm_start_production || false} onChange={(v) => setSmoke("warm_start_production", v)} />
                </div>
              </div>
            </div>

            <details className="rounded-md border border-slate-200 bg-slate-50/60 p-3">
              <summary className="cursor-pointer text-xs font-semibold text-slate-500">Nâng cao — JSON đầy đủ (gồm promote_rules)</summary>
              <pre className="mt-2 overflow-auto rounded-lg bg-white p-3 text-[11px] text-slate-600">{JSON.stringify(config, null, 2)}</pre>
            </details>
          </div>
        )}
      </section>
    </main>
  )
}
