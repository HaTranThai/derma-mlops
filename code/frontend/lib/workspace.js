export const ROLES = {
  doctor: "Bác sĩ",
  nurse: "Điều dưỡng",
  admin: "Quản trị viên",
}

export const WORKSPACE_LINKS = {
  doctor: [
    { href: "/cases", label: "Hồ sơ" },
    { href: "/", label: "Dự đoán nhanh" },
    { href: "/review", label: "Duyệt ảnh" },
    { href: "/history", label: "Lịch sử" },
  ],
  nurse: [
    { href: "/cases", label: "Tiếp nhận hồ sơ" },
    { href: "/", label: "Dự đoán nhanh" },
    { href: "/history", label: "Lịch sử ảnh" },
  ],
  admin: [
    { href: "/admin", label: "Quản trị" },
    { href: "/monitoring", label: "Giám sát" },
    { href: "/", label: "Dự đoán" },
    { href: "/history", label: "Lịch sử" },
  ],
}

export const LESION_LABELS = {
  akiec: "Dày sừng ánh sáng",
  bcc: "Ung thư biểu mô tế bào đáy",
  bkl: "Dày sừng lành tính",
  df: "U xơ da",
  mel: "U hắc tố (Melanoma)",
  nv: "Nốt ruồi sắc tố",
  vasc: "Tổn thương mạch máu",
}

export function labelName(code) {
  return LESION_LABELS[code] || code
}
