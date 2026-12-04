const API_URL = process.env.INTERNAL_API_URL || "http://api:8000"

export const dynamic = "force-dynamic"

async function proxy(req, { params }) {
  const authorization = req.headers.get("authorization")
  if (!authorization) return Response.json({ detail: "Chưa đăng nhập" }, { status: 401 })
  const segments = params.path || []
  if (segments.some((part) => !/^[a-zA-Z0-9-]+$/.test(part))) {
    return new Response(null, { status: 404 })
  }
  const path = segments.map(encodeURIComponent).join("/")
  const search = new URL(req.url).search
  const headers = { Authorization: authorization }
  const revision = req.headers.get("x-case-revision")
  if (revision) headers["X-Case-Revision"] = revision
  const init = { method: req.method, headers, cache: "no-store" }
  if (req.method === "POST" && req.body) {
    const type = req.headers.get("content-type")
    if (type) headers["Content-Type"] = type
    init.body = req.body
    init.duplex = "half"
  }
  try {
    const url = `${API_URL}/cases${path ? "/" + path : ""}${search}`
    const res = await fetch(url, init)
    return new Response(res.body, {
      status: res.status,
      headers: {
        "Content-Type": res.headers.get("content-type") || "application/octet-stream",
        "Cache-Control": "private, no-store",
        "X-Content-Type-Options": "nosniff",
      },
    })
  } catch {
    return Response.json({ detail: "Không kết nối được API hồ sơ" }, { status: 502 })
  }
}

export { proxy as GET, proxy as POST }
