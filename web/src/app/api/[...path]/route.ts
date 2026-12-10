import { API_URL_ENV, backendUrl, forwardHeaders } from "@/lib/proxy";

export const dynamic = "force-dynamic";

async function forward(request: Request, ctx: { params: Promise<{ path: string[] }> }) {
  const { path } = await ctx.params;
  const url = backendUrl(process.env[API_URL_ENV], path, new URL(request.url).search);
  if (url === null) {
    return Response.json(
      { detail: `${API_URL_ENV} is not set; point it at the FastAPI backend (see web/.env.example)` },
      { status: 503 },
    );
  }
  const hasBody = request.method !== "GET" && request.method !== "HEAD";
  try {
    const upstream = await fetch(url, {
      method: request.method,
      headers: forwardHeaders(request.headers),
      body: hasBody ? request.body : undefined,
      // Streams request bodies (PDF uploads) instead of buffering them.
      ...(hasBody ? { duplex: "half" } : {}),
      cache: "no-store",
      redirect: "manual",
    } as RequestInit);
    const headers = new Headers(upstream.headers);
    headers.delete("content-encoding");
    headers.delete("content-length");
    return new Response(upstream.body, { status: upstream.status, headers });
  } catch (err) {
    return Response.json(
      { detail: `The backend at ${process.env[API_URL_ENV]} did not answer: ${String(err)}` },
      { status: 502 },
    );
  }
}

export { forward as GET, forward as POST, forward as PUT, forward as PATCH, forward as DELETE };
