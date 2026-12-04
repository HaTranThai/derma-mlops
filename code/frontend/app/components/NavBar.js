"use client"

import Link from "next/link"
import { usePathname, useRouter } from "next/navigation"

import { clearAuth } from "../../lib/auth"
import { ROLES, WORKSPACE_LINKS } from "../../lib/workspace"

export function BrandMark() {
  return (
    <span className="grid h-9 w-9 shrink-0 place-items-center rounded-md bg-accent-800 text-white">
      <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8"
           strokeLinecap="round" strokeLinejoin="round" className="h-6 w-6">
        <path d="M3 12h4l2.5-6 4 12 2.5-6h5" />
      </svg>
    </span>
  )
}

export default function NavBar({ user }) {
  const path = usePathname()
  const router = useRouter()
  const links = WORKSPACE_LINKS[user.role]

  function logout() {
    clearAuth()
    router.replace("/login")
  }

  return (
    <header className="border-b border-slate-200 bg-white sm:sticky sm:top-0 sm:z-40">
      <div className="workspace grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 gap-y-2 py-2.5 lg:grid-cols-[auto_minmax(0,1fr)_auto]">
        <Link href={links[0].href} className="col-start-1 row-start-1 flex min-w-0 items-center gap-2.5">
          <BrandMark />
          <span className="min-w-0">
            <span className="block truncate text-sm font-bold tracking-tight text-slate-950 sm:text-base">DermaMLOps</span>
            <span className="block text-xs text-slate-600">{ROLES[user.role]}</span>
          </span>
        </Link>

        <nav aria-label="Điều hướng chính" className="col-span-2 row-start-2 flex min-w-0 flex-wrap gap-1 lg:col-span-1 lg:col-start-2 lg:row-start-1 lg:justify-center">
          {links.map(({ href, label }) => (
            <Link key={href} href={href} aria-current={path === href || (href === "/cases" && path.startsWith("/cases/")) ? "page" : undefined}
                  className="workspace-nav whitespace-nowrap">
              {label}
            </Link>
          ))}
        </nav>

        <div className="col-start-2 row-start-1 flex items-center gap-2 justify-self-end lg:col-start-3 lg:gap-4">
          <span title={user.username} className="hidden max-w-32 truncate text-sm font-semibold text-slate-700 sm:inline">{user.username}</span>
          <button type="button" onClick={logout} className="btn-secondary text-xs sm:text-sm">Đăng xuất</button>
        </div>
      </div>
    </header>
  )
}
