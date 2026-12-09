import { afterEach, describe, expect, it, vi } from 'vitest'

import {
  __setStartAuthTestOverrides,
  getAllowedEmbedOrigins,
  handleStartAuthRequest,
  proxySchemaVizRequest,
} from './startAuth'

const savedEnv = { ...process.env }

afterEach(() => {
  process.env = { ...savedEnv }
  __setStartAuthTestOverrides({})
  vi.restoreAllMocks()
})

describe('embed bearer authentication in startAuth', () => {
  it('derives allowed embed origins from configured sources and env', () => {
    process.env.SCHEMA_VIZ_SOURCES = JSON.stringify([
      {
        id: 'stagedev',
        label: 'Stage Dev',
        serverBaseUrl: 'https://stagedev-cosmos.sap.t-systems.com/django/schema-viz',
      },
      {
        id: 'qas',
        label: 'QAS',
        serverBaseUrl: 'https://qas.cosmos.t-systems.com/django/schema-viz',
      },
    ])
    process.env.SCHEMA_VIZ_EMBED_ALLOWED_ORIGINS =
      'http://localhost:5173, https://stagedev-cosmos.sap.t-systems.com'

    expect(getAllowedEmbedOrigins()).toEqual([
      'https://stagedev-cosmos.sap.t-systems.com',
      'https://qas.cosmos.t-systems.com',
      'http://localhost:5173',
    ])
  })

  it('exposes embedAllowedOrigins in /_schema-viz/auth/session', async () => {
    process.env.SCHEMA_VIZ_AUTH_MODE = 'oidc'
    process.env.SCHEMA_VIZ_SERVER_BASE_URL =
      'https://cosmos.sap.t-systems.com/django/schema-viz'

    const response = await handleStartAuthRequest(
      new Request('https://draw.cosmos.t-systems.com/_schema-viz/auth/session'),
    )
    expect(response?.status).toBe(200)
    const body = await response?.json()
    expect(body.embedAllowedOrigins).toEqual(['https://cosmos.sap.t-systems.com'])
  })

  it('forwards an incoming Bearer token and X-SchemaViz-Source header to the matching backend', async () => {
    process.env.SCHEMA_VIZ_AUTH_MODE = 'oidc'
    process.env.SCHEMA_VIZ_SOURCES = JSON.stringify([
      {
        id: 'stagedev',
        label: 'Stage Dev',
        serverBaseUrl: 'https://stagedev-cosmos.sap.t-systems.com/django/schema-viz',
      },
      {
        id: 'qas',
        label: 'QAS',
        serverBaseUrl: 'https://qas.cosmos.t-systems.com/django/schema-viz',
      },
    ])
    process.env.SCHEMA_VIZ_DEFAULT_SOURCE = 'stagedev'

    const fetchSpy = vi
      .spyOn(globalThis, 'fetch')
      .mockResolvedValue(new Response(JSON.stringify({ ok: true }), { status: 200 }))

    const response = await proxySchemaVizRequest(
      new Request('https://stagedev-draw.cosmos.t-systems.com/schema-viz/generate/bg/42/', {
        headers: {
          authorization: 'Bearer host-oidc-token',
          'x-schema-viz-source': 'qas',
        },
      }),
    )

    expect(response?.status).toBe(200)
    expect(fetchSpy).toHaveBeenCalledTimes(1)
    const [targetUrl, init] = fetchSpy.mock.calls[0]!
    expect(String(targetUrl)).toBe(
      'https://qas.cosmos.t-systems.com/django/schema-viz/generate/bg/42/',
    )
    const forwardedHeaders = init?.headers as Headers
    expect(forwardedHeaders.get('authorization')).toBe('Bearer host-oidc-token')
    expect(forwardedHeaders.get('x-schema-viz-source')).toBeNull()
  })
})
