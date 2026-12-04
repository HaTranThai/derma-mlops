export const CASE_STATUSES = {
  draft: { label: "Nháp", tone: "badge-neutral" },
  submitted: { label: "Chờ bác sĩ", tone: "badge-info" },
  in_review: { label: "Đang xem", tone: "badge-info" },
  needs_info: { label: "Cần bổ sung", tone: "badge-warning" },
  completed: { label: "Hoàn tất", tone: "badge-success" },
}

export const IMAGE_TYPES = {
  locator: "Ảnh định vị",
  closeup: "Ảnh cận cảnh",
  dermoscopic: "Ảnh soi da",
}

export const ASSESSMENTS = {
  label: "Có thể xác định nhãn",
  inconclusive: "Chưa đủ thông tin để xác định",
  out_of_scope: "Ngoài nhóm nhãn của mô hình",
}

export const NEXT_ACTIONS = {
  follow_up: "Theo dõi hoặc tái khám",
  in_person: "Đề xuất khám trực tiếp",
  return_to_referrer: "Trả kết quả cho người gửi",
}

export const EVENT_LABELS = {
  draft: "Tạo hồ sơ",
  image_added: "Thêm ảnh",
  submitted: "Gửi bác sĩ",
  in_review: "Bắt đầu xem hồ sơ",
  needs_info: "Yêu cầu bổ sung",
  completed: "Hoàn tất nhận định",
}

const dateTime = new Intl.DateTimeFormat("vi-VN", { dateStyle: "short", timeStyle: "short" })

export function formatTime(value) {
  return value ? dateTime.format(new Date(value)) : ""
}
