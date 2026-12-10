/**
 * The browser calls this app's /api/*; the Next.js server forwards to the FastAPI
 * backend named by ARAG_API_URL. The backend address is read at request time, so one
 * build runs locally and in Docker, and the browser never needs CORS.
 */

export const API_URL_ENV = "ARAG_API_URL";

/** The backend URL for a proxied path, or null when ARAG_API_URL is not set. */
export function backendUrl(base: string | undefined, path: string[], search: string): string | null {
  if (!base) return null;
  const root = base.replace(/\/+$/, "");
  const tail = path.map(encodeURIComponent).join("/");
  return `${root}/${tail}${search}`;
}

const HOP_BY_HOP = ["connection", "keep-alive", "transfer-encoding", "upgrade", "host", "content-length"];

/** Request headers worth forwarding: hop-by-hop headers are dropped. */
export function forwardHeaders(headers: Headers): Headers {
  const out = new Headers(headers);
  for (const name of HOP_BY_HOP) out.delete(name);
  return out;
}
