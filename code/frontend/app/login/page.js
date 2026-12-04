"use client"

import { useRouter } from "next/navigation"
import { useState } from "react"

import { apiFetch } from "../../lib/api"
import { setAuth } from "../../lib/auth"
import { WORKSPACE_LINKS } from "../../lib/workspace"
import { BrandMark } from "../components/NavBar"

export default function Login() {
  const [username, setUsername] = useState("")
  const [password, setPassword] = useState("")
  const [error, setError] = useState("")
  const [loading, setLoading] = useState(false)
  const router = useRouter()

  async function submit(event) {
    event.preventDefault()
    setError("")
    setLoading(true)
    try {
      const data = await apiFetch("/api/auth/login", { method: "POST", body: JSON.stringify({ username: username.trim(), password }) })
      const target = WORKSPACE_LINKS[data.role]?.[0].href
      if (!target) throw new Error("Tài khoản chưa được cấp vai trò.")
      setAuth(data.access_token, { username: data.username, role: data.role })
      router.replace(target)
    } catch (err) {
      setError(err.message)
      setLoading(false)
    }
  }

  return (
    <main className="workspace grid min-h-[72vh] place-items-center py-8">
      <section className="panel w-full max-w-sm" aria-label="Đăng nhập DermaMLOps">
        <div className="flex items-center gap-3 border-b border-slate-200 bg-slate-50 px-5 py-4">
          <BrandMark />
          <p className="text-base font-bold tracking-tight text-slate-950">DermaMLOps</p>
        </div>
        <form onSubmit={submit} className="p-5">
          <h1 className="mb-4 text-xl font-bold tracking-tight text-slate-950">Đăng nhập</h1>
          <label className="block text-sm font-semibold text-slate-700">
            Tài khoản
            <input value={username} onChange={(event) => setUsername(event.target.value)} className="field mt-1"
                   autoComplete="username" required />
          </label>
          <label className="mt-4 block text-sm font-semibold text-slate-700">
            Mật khẩu
            <input type="password" value={password} onChange={(event) => setPassword(event.target.value)}
                   className="field mt-1" autoComplete="current-password" required />
          </label>
          <button type="submit" disabled={loading || !username.trim() || !password} className="btn-primary mt-5 w-full">
            {loading ? "Đang đăng nhập…" : "Đăng nhập"}
          </button>
          {error && <p role="alert" className="mt-3 rounded-md border border-rose-200 bg-rose-50 p-2 text-sm text-rose-800">{error}</p>}
        </form>
      </section>
    </main>
  )
}
