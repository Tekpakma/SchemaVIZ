import { describe, expect, it } from 'vitest'

import {
  applyFrameAncestorsHeader,
  resolveFrameAncestorsPolicy,
} from './frameAncestors'

describe('resolveFrameAncestorsPolicy', () => {
  it("defaults to 'none' on /generate routes when SCHEMA_VIZ_FRAME_ANCESTORS is unset", () => {
    expect(resolveFrameAncestorsPolicy('/generate/bg/42', undefined)).toBe(
      "frame-ancestors 'none'",
    )
    expect(resolveFrameAncestorsPolicy('/generate/bg/42', '   ')).toBe(
      "frame-ancestors 'none'",
    )
  })

  it('allows configured origins on /generate routes', () => {
    const origins =
      'https://stagedev-cosmos.sap.t-systems.com https://qas.cosmos.t-systems.com'
    expect(resolveFrameAncestorsPolicy('/generate/bg/42', origins)).toBe(
      `frame-ancestors ${origins}`,
    )
    expect(resolveFrameAncestorsPolicy('/generate', origins)).toBe(
      `frame-ancestors ${origins}`,
    )
  })

  it("keeps every non-/generate route locked to 'none' even when origins are configured", () => {
    const origins = 'https://cosmos.sap.t-systems.com'
    expect(resolveFrameAncestorsPolicy('/builder', origins)).toBe(
      "frame-ancestors 'none'",
    )
    expect(resolveFrameAncestorsPolicy('/generated-something', origins)).toBe(
      "frame-ancestors 'none'",
    )
    expect(resolveFrameAncestorsPolicy('/', origins)).toBe(
      "frame-ancestors 'none'",
    )
  })

  it('attaches the Content-Security-Policy header without dropping existing response headers', () => {
    const req = new Request('https://draw.cosmos.t-systems.com/generate/a/1')
    const base = new Response('ok', {
      status: 200,
      headers: { 'cache-control': 'no-cache' },
    })
    const wrapped = applyFrameAncestorsHeader(
      req,
      base,
      'https://cosmos.sap.t-systems.com',
    )
    expect(wrapped.headers.get('content-security-policy')).toBe(
      'frame-ancestors https://cosmos.sap.t-systems.com',
    )
    expect(wrapped.headers.get('cache-control')).toBe('no-cache')
  })
})
