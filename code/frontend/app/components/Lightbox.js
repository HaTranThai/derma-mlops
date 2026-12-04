"use client"

import { useEffect, useRef } from "react"

export default function Lightbox({ src, onClose, title = "Xem ảnh" }) {
  const ref = useRef(null)

  useEffect(() => {
    const dialog = ref.current
    if (src && !dialog.open) dialog.showModal()
    if (!src && dialog.open) dialog.close()
  }, [src])

  return (
    <dialog
      ref={ref}
      aria-label={title}
      onCancel={(event) => { event.preventDefault(); onClose() }}
      onClick={(event) => { if (event.target === event.currentTarget) onClose() }}
      className="m-auto max-h-[94dvh] w-[min(94vw,860px)] max-w-none overflow-y-auto rounded-md bg-white p-0 backdrop:bg-slate-950/70"
    >
      {src && <div className="p-3 sm:p-4">
        <div className="mb-3 flex items-center justify-between gap-3">
          <h2 className="px-1 text-sm font-bold text-slate-900">{title}</h2>
          <button type="button" onClick={onClose} className="btn-secondary text-sm" autoFocus>Đóng</button>
        </div>
        <img src={src} alt={title} className="mx-auto max-h-[77dvh] max-w-full rounded-lg object-contain" />
      </div>}
    </dialog>
  )
}
