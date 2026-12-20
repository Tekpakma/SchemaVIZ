import { getRequestHeader } from '@tanstack/react-start/server'
import { parse as parseCookie } from 'cookie-es'
import type { ELK } from 'elkjs/lib/elk-api'
import * as R from 'remeda'

import { createElkGraph, createGraphLayoutResult } from './layoutAdapters'
import { balanceLayout } from './layoutQuality'
import type { CanvasLayoutInput } from './layout.schemas'
import type { StartAuthContext } from '@/serverAuth/startAuth'

let elkPromise: Promise<ELK> | null = null

/** Lazily initializes and caches a single ELK instance (promise-memoized to avoid races). */
function getElk() {
  if (!elkPromise) {
    elkPromise = import('@/features/elk/server').then(({ createServerElk }) =>
      createServerElk(),
    )
  }
  return elkPromise
}

function stripAllPortsFromElkGraph(node: Parameters<ELK['layout']>[0]) {
  delete node.ports
  if (node.layoutOptions) {
    delete node.layoutOptions['org.eclipse.elk.portConstraints']
  }
  if (node.edges) {
    for (const edge of node.edges) {
      edge.sources = edge.sources.map((s) => s.split(':port:')[0] ?? s)
      edge.targets = edge.targets.map((t) => t.split(':port:')[0] ?? t)
    }
  }
  for (const child of node.children ?? []) {
    stripAllPortsFromElkGraph(child)
  }
}

export async function runElkLayout(input: CanvasLayoutInput) {
  const elkInstance = await getElk()
  const graph = createElkGraph(input)
  try {
    const laidOutGraph = await elkInstance.layout(graph)
    return createGraphLayoutResult(balanceLayout(laidOutGraph, input))
  } catch (error) {
    // Fallback for complex multi-level compound graphs where ELK's port-based
    // crossing minimizer throws an internal NPE: retry with free node-to-node
    // attachment so the diagram never collapses to (0, 0).
    console.warn(
      '[runElkLayout] Port-constrained layout failed; retrying without fixed ports:',
      error,
    )
    const fallbackGraph = createElkGraph(input)
    stripAllPortsFromElkGraph(fallbackGraph)
    const laidOutGraph = await elkInstance.layout(fallbackGraph)
    return createGraphLayoutResult(balanceLayout(laidOutGraph, input))
  }
}

export function getForwardedBackendHeaders(auth: StartAuthContext) {
  const headers = new Headers({ accept: 'application/json' })
  const cookie = getRequestHeader('cookie')
  const csrfToken =
    getRequestHeader('x-csrftoken') ??
    (cookie ? parseCookie(cookie).csrftoken : undefined)

  const authHeaders = {
    authorization: auth.accessToken
      ? `Bearer ${auth.accessToken}`
      : getRequestHeader('authorization'),
    cookie,
    'x-csrftoken': csrfToken,
  }

  R.pipe(
    authHeaders,
    R.pickBy(R.isString), // Only keep headers that exist
    R.forEachObj((value, key) => headers.set(key, value)),
  )

  return headers
}
