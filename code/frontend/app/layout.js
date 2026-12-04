import "./globals.css"

import AuthGate from "./components/AuthGate"

export const metadata = {
  title: "DermaMLOps — Phân loại tổn thương da",
  description: "Hệ thống MLOps phân loại tổn thương da từ ảnh dermoscopy",
}

export default function RootLayout({ children }) {
  return (
    <html lang="vi">
      <body className="font-sans">
        <AuthGate>{children}</AuthGate>
        <footer className="workspace pb-6 pt-4 text-center text-xs text-slate-500">
          DermaMLOps · Kết quả AI dùng để tham khảo khi bác sĩ xem ảnh soi da
        </footer>
      </body>
    </html>
  )
}
