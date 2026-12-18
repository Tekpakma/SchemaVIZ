import { existsSync, readFileSync } from 'node:fs'
import { basename, extname, resolve } from 'node:path'

import handler, { createServerEntry } from '@tanstack/react-start/server-entry'

import { applyFrameAncestorsHeader } from './serverAuth/frameAncestors'
import { handleStartAuthRequest, proxySchemaVizRequest } from './serverAuth/startAuth'

const PROXY_IDLE_TIMEOUT_SECONDS = 120

const FONT_MIME_BY_EXT: Record<string, string> = {
  '.woff2': 'font/woff2',
  '.woff': 'font/woff',
  '.ttf': 'font/ttf',
  '.otf': 'font/otf',
}

type BunTimeoutCapableRequest = Request & {
  runtime?: {
    bun?: {
      server?: {
        timeout?: (req: Request, seconds: number) => void
      }
    }
  }
}

/**
 * Raises Bun.serve's 10s default idleTimeout for SSR / backend proxy requests so
 * live diagram generation and template sampling never hit premature 502s.
 */
function extendBunRequestTimeout(request: Request, seconds: number) {
  ;(request as BunTimeoutCapableRequest).runtime?.bun?.server?.timeout?.(
    request,
    seconds,
  )
}

/**
 * Serves runtime-copied font assets from `.output/public/fonts/` (or `public/fonts/`).
 * Downstream branded container images may COPY fonts into `.output/public/fonts/`
 * after Nitro's build-time static manifest was generated; handling them here
 * prevents Nitro from falling through to a 404 HTML response.
 */
function serveRuntimeFontAsset(request: Request): Response | null {
  if (request.method !== 'GET' && request.method !== 'HEAD') return null
  const { pathname } = new URL(request.url)
  if (!pathname.startsWith('/fonts/')) return null

  const rawName = decodeURIComponent(pathname.slice('/fonts/'.length))
  const safeName = basename(rawName)
  if (!safeName || safeName !== rawName || safeName.includes('..')) {
    return null
  }
  const contentType = FONT_MIME_BY_EXT[extname(safeName).toLowerCase()]
  if (!contentType) return null

  const candidates = [
    resolve(process.cwd(), '.output/public/fonts', safeName),
    resolve(process.cwd(), 'public/fonts', safeName),
  ]
  for (const filePath of candidates) {
    if (!existsSync(filePath)) continue
    const bytes = readFileSync(filePath)
    return new Response(request.method === 'HEAD' ? null : bytes, {
      status: 200,
      headers: {
        'content-type': contentType,
        'content-length': String(bytes.byteLength),
        'cache-control': 'public, max-age=86400',
      },
    })
  }
  return null
}

export default createServerEntry({
  async fetch(request) {
    extendBunRequestTimeout(request, PROXY_IDLE_TIMEOUT_SECONDS)

    const fontResponse = serveRuntimeFontAsset(request)
    if (fontResponse) return fontResponse

    const authResponse = await handleStartAuthRequest(request)
    if (authResponse) return authResponse

    const proxyResponse = await proxySchemaVizRequest(request)
    if (proxyResponse) return proxyResponse

    const response = await handler.fetch(request)
    return applyFrameAncestorsHeader(request, response)
  },
})
