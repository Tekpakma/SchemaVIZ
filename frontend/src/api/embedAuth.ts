import { isFramedContext } from './sourceAuth'

export const EMBED_READY_MESSAGE_TYPE = 'schemaviz:embed-ready'
export const EMBED_AUTH_MESSAGE_TYPE = 'schemaviz:embed-auth'
export const EMBED_AUTH_NEEDED_MESSAGE_TYPE = 'schemaviz:embed-auth-needed'

const DEFAULT_HANDSHAKE_TIMEOUT_MS = 2_500

type EmbedSessionInfo = {
  authRequired?: boolean
  user?: unknown
  embedAllowedOrigins?: Array<string>
}

let embedToken: string | null = null
let embedSource: string | null = null
let allowedParentOrigins: Set<string> = new Set()
let verifiedParentOrigin: string | null = null
let listenerAttached = false
let pendingWaiters: Array<(received: boolean) => void> = []
let readyPromise: Promise<boolean> | null = null

export function getEmbedAccessToken(): string | null {
  return embedToken
}

export function getEmbedSource(): string | null {
  return embedSource
}

export function clearEmbedAccessToken(): void {
  embedToken = null
}

function referrerOrigin(): string | null {
  if (typeof document === 'undefined' || !document.referrer) return null
  try {
    return new URL(document.referrer).origin
  } catch {
    return null
  }
}

function targetParentOrigins(): Array<string> {
  if (verifiedParentOrigin) return [verifiedParentOrigin]
  const ref = referrerOrigin()
  if (ref && allowedParentOrigins.has(ref)) return [ref]
  return Array.from(allowedParentOrigins)
}

function notifyParent(type: string): void {
  if (typeof window === 'undefined' || !isFramedContext()) return
  const payload = { type, version: 1 }
  for (const origin of targetParentOrigins()) {
    try {
      window.parent.postMessage(payload, origin)
    } catch {
      // Cross-origin postMessage may fail if an allowed origin does not match.
    }
  }
}

function handleParentMessage(event: MessageEvent): void {
  if (typeof window === 'undefined') return
  if (event.source !== window.parent) return
  if (!allowedParentOrigins.has(event.origin)) return

  const data = event.data
  if (!data || typeof data !== 'object') return
  if ((data as { type?: unknown }).type !== EMBED_AUTH_MESSAGE_TYPE) return

  const token = (data as { token?: unknown }).token
  if (typeof token !== 'string' || !token.trim()) return

  verifiedParentOrigin = event.origin
  embedToken = token.trim()

  const source = (data as { source?: unknown }).source
  if (typeof source === 'string' && source.trim()) {
    embedSource = source.trim()
  }

  const waiters = pendingWaiters
  pendingWaiters = []
  for (const resolve of waiters) resolve(true)
}

function attachMessageListener(): void {
  if (listenerAttached || typeof window === 'undefined') return
  window.addEventListener('message', handleParentMessage)
  listenerAttached = true
}

export function requestEmbedAuthRefresh(): void {
  if (allowedParentOrigins.size === 0) return
  notifyParent(EMBED_AUTH_NEEDED_MESSAGE_TYPE)
}

/**
 * Coordinates an in-memory OIDC bearer token handshake with the embedding host
 * (e.g. COSMOS) when running inside an iframe without a SchemaVIZ session.
 * Never reads tokens from URL parameters or stores them in web storage.
 */
export async function ensureEmbedAuthReady(
  options: { source?: string; timeoutMs?: number } = {},
): Promise<boolean> {
  if (options.source?.trim()) {
    embedSource = options.source.trim()
  }

  if (typeof window === 'undefined' || !isFramedContext()) {
    return false
  }

  if (embedToken) {
    return true
  }

  if (readyPromise) {
    return readyPromise
  }

  const timeoutMs = options.timeoutMs ?? DEFAULT_HANDSHAKE_TIMEOUT_MS

  readyPromise = (async () => {
    let session: EmbedSessionInfo | null = null
    try {
      const response = await fetch('/_schema-viz/auth/session', {
        credentials: 'include',
        headers: embedSource ? { 'X-SchemaViz-Source': embedSource } : undefined,
      })
      if (response.ok) {
        session = (await response.json()) as EmbedSessionInfo
      }
    } catch {
      return false
    }

    if (!session) return false
    if (session.authRequired === false || session.user != null) {
      return true
    }

    const origins = (session.embedAllowedOrigins ?? []).filter(
      (origin): origin is string =>
        typeof origin === 'string' && origin.trim().length > 0,
    )
    if (origins.length === 0) {
      return false
    }

    allowedParentOrigins = new Set(origins)
    attachMessageListener()

    const tokenReceived = new Promise<boolean>((resolve) => {
      let settled = false
      const finish = (received: boolean) => {
        if (settled) return
        settled = true
        clearTimeout(timer)
        pendingWaiters = pendingWaiters.filter((fn) => fn !== finish)
        resolve(received)
      }
      const timer = setTimeout(() => finish(false), timeoutMs)
      pendingWaiters.push(finish)
    })

    notifyParent(EMBED_READY_MESSAGE_TYPE)
    return tokenReceived
  })().finally(() => {
    readyPromise = null
  })

  return readyPromise
}

export function __resetEmbedAuthForTests(): void {
  if (listenerAttached && typeof window !== 'undefined') {
    window.removeEventListener('message', handleParentMessage)
  }
  embedToken = null
  embedSource = null
  allowedParentOrigins = new Set()
  verifiedParentOrigin = null
  listenerAttached = false
  pendingWaiters = []
  readyPromise = null
}
