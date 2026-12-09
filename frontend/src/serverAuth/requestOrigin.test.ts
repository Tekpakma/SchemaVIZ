import { describe, expect, it } from 'vitest'

import { requestOrigin } from './startAuth'

function requestWith(headers: Record<string, string>): Request {
  return new Request('http://app.test/_schema-viz/auth/login', { headers })
}

describe('requestOrigin', () => {
  it('uses the request URL without forwarded headers', () => {
    expect(requestOrigin(requestWith({}))).toBe('http://app.test')
  })

  it('uses the forwarded proto and host', () => {
    expect(
      requestOrigin(
        requestWith({
          'x-forwarded-proto': 'https',
          'x-forwarded-host': 'draw.example.com',
        }),
      ),
    ).toBe('https://draw.example.com')
  })

  it('uses the first value when several proxies append to the headers', () => {
    expect(
      requestOrigin(
        requestWith({
          'x-forwarded-proto': 'https, https',
          'x-forwarded-host': 'draw.example.com, internal.local',
        }),
      ),
    ).toBe('https://draw.example.com')
  })
})
