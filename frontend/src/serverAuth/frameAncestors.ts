const GENERATE_PATH_RE = /^\/generate(?:\/|$)/

/**
 * Computes the `Content-Security-Policy` `frame-ancestors` directive at
 * request time from `SCHEMA_VIZ_FRAME_ANCESTORS`.
 *
 * Embedding is opt-in and strictly scoped to `/generate` routes; every other
 * route (builder, freedraw, settings, auth) always stays `frame-ancestors 'none'`.
 */
export function resolveFrameAncestorsPolicy(
  pathname: string,
  envValue: string | undefined = process.env.SCHEMA_VIZ_FRAME_ANCESTORS,
): string {
  if (!GENERATE_PATH_RE.test(pathname)) {
    return "frame-ancestors 'none'"
  }
  const configured = envValue?.trim()
  return `frame-ancestors ${configured || "'none'"}`
}

/**
 * Returns a response carrying the runtime `Content-Security-Policy`
 * `frame-ancestors` header, preserving any other headers already present.
 */
export function applyFrameAncestorsHeader(
  request: Request,
  response: Response,
  envValue: string | undefined = process.env.SCHEMA_VIZ_FRAME_ANCESTORS,
): Response {
  const { pathname } = new URL(request.url)
  const directive = resolveFrameAncestorsPolicy(pathname, envValue)
  const headers = new Headers(response.headers)
  headers.set('content-security-policy', directive)
  return new Response(response.body, {
    status: response.status,
    statusText: response.statusText,
    headers,
  })
}
