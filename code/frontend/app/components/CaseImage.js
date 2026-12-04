"use client"

import { useEffect, useState } from "react"

import { getToken } from "../../lib/auth"

export default function CaseImage({ url, onOpen, large = false }) {
  const [photo, setPhoto] = useState({ url: null, src: null, failed: false })

  useEffect(() => {
    if (!url) return
    const controller = new AbortController()
    let objectUrl
    const token = getToken()
    fetch(url, {
      cache: "no-store",
      signal: controller.signal,
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    }).then((response) => {
      if (!response.ok) throw new Error("Ảnh không sẵn sàng")
      return response.blob()
    }).then((blob) => {
      if (controller.signal.aborted) return
      objectUrl = URL.createObjectURL(blob)
      setPhoto({ url, src: objectUrl, failed: false })
    }).catch(() => {
      if (!controller.signal.aborted) setPhoto({ url, src: null, failed: true })
    })
    return () => {
      controller.abort()
      if (objectUrl) URL.revokeObjectURL(objectUrl)
    }
  }, [url])

  const src = photo.url === url ? photo.src : null
  const frame = `grid shrink-0 place-items-center overflow-hidden rounded-md border border-slate-200 bg-slate-100 ${large ? "aspect-square w-full sm:w-44" : "h-20 w-20 sm:h-24 sm:w-24"}`
  if (!src) {
    const unavailable = !url || (photo.url === url && photo.failed)
    return <div className={frame}><span className="px-2 text-center text-xs text-slate-600">{unavailable ? "Ảnh không sẵn sàng" : "Đang tải ảnh…"}</span></div>
  }

  return (
    <button type="button" className={frame} aria-label="Phóng to ảnh gốc" onClick={() => onOpen(src)}>
      <img src={src} alt="Ảnh tổn thương đã gửi" className="h-full w-full object-contain" onError={() => setPhoto({ url, src: null, failed: true })} />
    </button>
  )
}
