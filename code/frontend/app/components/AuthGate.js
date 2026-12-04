"use client"

import Link from "next/link"
import { usePathname, useRouter } from "next/navigation"
import { createContext, useContext, useEffect, useState } from "react"

import { clearAuth, getToken, getUser } from "../../lib/auth"
import { WORKSPACE_LINKS } from "../../lib/workspace"
import NavBar from "./NavBar"

const WorkspaceUser = createContext(null)

export function useWorkspaceUser() {
  return useContext(WorkspaceUser)
}

export default function AuthGate({ children }) {
  const pathname = usePathname()
  const router = useRouter()
  const [user, setUser] = useState(null)

  useEffect(() => {
    if (pathname === "/login") {
      setUser(null)
      return
    }
    const account = getUser()
    if (!getToken() || !Object.hasOwn(WORKSPACE_LINKS, account?.role)) {
      clearAuth()
      setUser(null)
      router.replace("/login")
      return
    }
    setUser(account)
  }, [pathname, router])

  if (pathname === "/login") return children
  if (!user) return <main className="workspace py-16"><p role="status" className="text-sm text-slate-600">Đang mở phiên làm việc…</p></main>

  const allowed = WORKSPACE_LINKS[user.role].some(({ href }) => href === pathname || (href === "/cases" && pathname.startsWith("/cases/")))
  return (
    <WorkspaceUser.Provider value={user}>
      <a className="skip-link" href="#workspace-content">Đến nội dung</a>
      <NavBar user={user} />
      <div id="workspace-content">
        {allowed ? children : (
          <main className="workspace py-16">
            <section className="panel max-w-lg p-7">
              <h1 className="text-xl font-bold text-slate-950">Trang này cần quyền khác</h1>
              <p className="mt-2 text-sm text-slate-600">Thông tin và thao tác hiển thị theo vai trò đã được cấp.</p>
              <Link href={WORKSPACE_LINKS[user.role][0].href} className="btn-secondary mt-5">Về trang làm việc</Link>
            </section>
          </main>
        )}
      </div>
    </WorkspaceUser.Provider>
  )
}
