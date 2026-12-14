import { describe, expect, it } from 'vitest'

import { measureLeafNodeHeight } from './measureLeafNodeHeight'

describe('measureLeafNodeHeight', () => {
  it('keeps compact 1-line subnet-bar nodes at their minimum height', () => {
    const html =
      '<p><span style="font-size: 11.5px; font-weight: 700;">fci0403-app001</span></p>' +
      '<p><span style="font-size: 10px;">10.9.80.0/24 · APP</span></p>'

    const height = measureLeafNodeHeight({
      html,
      width: 224,
      minHeight: 46,
      presentation: 'subnet-bar',
    })
    expect(height).toBe(46)
  })

  it('expands subnet-bar height automatically when long names wrap onto multiple lines', () => {
    const html =
      '<p><span style="font-size: 11.5px; font-weight: 700;">L2E_vm-v10058-sap-etc-68-7177a90-extra-long</span></p>' +
      '<p><span style="font-size: 10px;">10.9.80.0/24 · 3e005-a234-11000-464-fe43f</span></p>'

    const height = measureLeafNodeHeight({
      html,
      width: 224,
      minHeight: 46,
      presentation: 'subnet-bar',
    })
    expect(height).toBeGreaterThan(56)
  })

  it('expands icon-first height when long multi-line captions exceed the default caption area', () => {
    const shortHtml =
      '<p><span style="font-size: 11.5px; font-weight: 700;">ASCS00</span></p>' +
      '<p><span style="font-size: 10px;">ASCS · 00</span></p>'
    const longHtml =
      '<p><span style="font-size: 11.5px; font-weight: 700;">very-long-sap-application-service-hostname-01-prod</span></p>' +
      '<p><span style="font-size: 10px;">SAP S/4HANA Application Server · Instance 00</span></p>'

    const shortHeight = measureLeafNodeHeight({
      html: shortHtml,
      width: 148,
      minHeight: 84,
      presentation: 'icon-first',
    })
    const longHeight = measureLeafNodeHeight({
      html: longHtml,
      width: 148,
      minHeight: 84,
      presentation: 'icon-first',
    })

    expect(shortHeight).toBe(84)
    expect(longHeight).toBeGreaterThan(shortHeight)
  })
})
