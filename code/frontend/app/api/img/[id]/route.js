const API_URL = process.env.INTERNAL_API_URL || "http://api:8000"

export const dynamic = "force-dynamic"

export async function GET(req, { params }) {
  const auth = req.headers.get("authorization")
  if (!auth) return new Response(null, { status: 401 })
  try {
    const id = encodeURIComponent(params.id)
    const res = await fetch(`${API_URL}/predictions/${id}/image`, {
      cache: "no-store",
      headers: { Authorization: auth },
    })
    if (!res.ok) return new Response(null, { status: res.status })
    return new Response(res.body, {
      headers: {
        "Content-Type": res.headers.get("content-type") || "application/octet-stream",
        "Cache-Control": "private, no-store",
        "X-Content-Type-Options": "nosniff",
      },
    })
  } catch {
    return new Response(null, { status: 502 })
  }
}
