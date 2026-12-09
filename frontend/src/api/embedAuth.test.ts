import { afterEach, describe, expect, it, vi } from 'vitest'

import {
  __resetEmbedAuthForTests,
  clearEmbedAccessToken,
  EMBED_AUTH_MESSAGE_TYPE,
  EMBED_READY_MESSAGE_TYPE,
  ensureEmbedAuthReady,
  getEmbedAccessToken,
  getEmbedSource,
} from './embedAuth'

function stubFramedWindow(options: {
  parentPostMessage?: ReturnType<typeof vi.fn>
  referrer?: string
}) {
  const listeners = new Set<(event: MessageEvent) => void>()
  const parent = {
    postMessage: options.parentPostMessage ?? vi.fn(),
  }
  const fakeWindow = {
    self: {} as unknown,
    top: {} as unknown,
    parent,
    location: {
      pathname: '/generate/bg-overview/42',
      search: '?embed=1',
      hash: '',
    },
    addEventListener: vi.fn((type: string, fn: (event: MessageEvent) => void) => {
      if (type === 'message') listeners.add(fn)
    }),
    removeEventListener: vi.fn(
      (type: string, fn: (event: MessageEvent) => void) => {
        if (type === 'message') listeners.delete(fn)
      },
    ),
  }
  vi.stubGlobal('window', fakeWindow)
  vi.stubGlobal('document', { referrer: options.referrer ?? '' })
  return {
    parent,
    dispatchMessage(event: Partial<MessageEvent>) {
      for (const listener of listeners) {
        listener(event as MessageEvent)
      }
    },
  }
}

afterEach(() => {
  __resetEmbedAuthForTests()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

describe('embedAuth', () => {
  it('completes the postMessage handshake when origin is allowlisted', async () => {
    const postMessage = vi.fn()
    const { parent, dispatchMessage } = stubFramedWindow({
      parentPostMessage: postMessage,
      referrer: 'https://stagedev-cosmos.sap.t-systems.com/operations/x/bg01',
    })

    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            authRequired: true,
            user: null,
            embedAllowedOrigins: ['https://stagedev-cosmos.sap.t-systems.com'],
          }),
          { status: 200, headers: { 'content-type': 'application/json' } },
        ),
      ),
    )

    postMessage.mockImplementation((payload, targetOrigin) => {
      expect(payload).toEqual({ type: EMBED_READY_MESSAGE_TYPE, version: 1 })
      expect(targetOrigin).toBe('https://stagedev-cosmos.sap.t-systems.com')
      dispatchMessage({
        source: parent as unknown as MessageEventSource,
        origin: 'https://stagedev-cosmos.sap.t-systems.com',
        data: {
          type: EMBED_AUTH_MESSAGE_TYPE,
          token: 'oidc-access-token-123',
          source: 'stagedev',
        },
      })
    })

    const ready = await ensureEmbedAuthReady({ timeoutMs: 200 })

    expect(ready).toBe(true)
    expect(getEmbedAccessToken()).toBe('oidc-access-token-123')
    expect(getEmbedSource()).toBe('stagedev')

    clearEmbedAccessToken()
    expect(getEmbedAccessToken()).toBeNull()
  })

  it('ignores tokens sent from untrusted origins', async () => {
    const postMessage = vi.fn()
    const { parent, dispatchMessage } = stubFramedWindow({
      parentPostMessage: postMessage,
    })

    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            authRequired: true,
            user: null,
            embedAllowedOrigins: ['https://stagedev-cosmos.sap.t-systems.com'],
          }),
          { status: 200, headers: { 'content-type': 'application/json' } },
        ),
      ),
    )

    postMessage.mockImplementation(() => {
      dispatchMessage({
        source: parent as unknown as MessageEventSource,
        origin: 'https://evil.example.com',
        data: { type: EMBED_AUTH_MESSAGE_TYPE, token: 'stolen-or-injected' },
      })
    })

    const ready = await ensureEmbedAuthReady({ timeoutMs: 50 })

    expect(ready).toBe(false)
    expect(getEmbedAccessToken()).toBeNull()
  })

  it('skips handshake when a SchemaVIZ cookie session already exists', async () => {
    const postMessage = vi.fn()
    stubFramedWindow({ parentPostMessage: postMessage })

    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            authRequired: true,
            user: { sub: 'alice', name: 'Alice' },
            embedAllowedOrigins: ['https://stagedev-cosmos.sap.t-systems.com'],
          }),
          { status: 200, headers: { 'content-type': 'application/json' } },
        ),
      ),
    )

    const ready = await ensureEmbedAuthReady({ timeoutMs: 50 })

    expect(ready).toBe(true)
    expect(postMessage).not.toHaveBeenCalled()
    expect(getEmbedAccessToken()).toBeNull()
  })
})
