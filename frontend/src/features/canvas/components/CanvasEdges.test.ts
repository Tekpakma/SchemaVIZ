import { describe, expect, it } from 'vitest'

import { snapRouteToEmblemAnchors } from './CanvasEdges'
import { getIconFirstEmblemRect } from '../architecturalSymbols'
import type { CanvasNode } from '../model/types'

function createEmblemNode(id: string, x: number, y: number): CanvasNode {
  return {
    id,
    kind: 'generation',
    shape: 'box',
    layoutMode: 'auto',
    x,
    y,
    width: 148,
    height: 84,
    lexicalJson: '',
    html: '',
    contentHeight: 0,
    version: 1,
    styleOverrides: {
      shapeKey: 'server',
      presentation: 'icon-first',
    },
  }
}

describe('snapRouteToEmblemAnchors', () => {
  it('snaps a straight horizontal route directly onto the 44x44 emblem edges at emblem center Y', () => {
    const svc = createEmblemNode('svc', 100, 100)
    const srv = createEmblemNode('srv', 312, 100)
    const sEm = getIconFirstEmblemRect(svc)
    const tEm = getIconFirstEmblemRect(srv)

    const snapped = snapRouteToEmblemAnchors(
      [
        { x: 248, y: 142 },
        { x: 312, y: 142 },
      ],
      svc,
      srv,
    )

    expect(snapped).toEqual([
      { x: sEm.x + sEm.width + 2.5, y: sEm.cy },
      { x: tEm.x - 2.5, y: tEm.cy },
    ])
    expect(snapped[0]!.y).toBe(snapped[1]!.y)
  })

  it('keeps multi-bend orthogonal routes strictly orthogonal while snapping both ends to emblems', () => {
    const srv = createEmblemNode('srv', 312, 260)
    const flv = createEmblemNode('flv', 560, 100)
    const sEm = getIconFirstEmblemRect(srv)
    const tEm = getIconFirstEmblemRect(flv)

    const snapped = snapRouteToEmblemAnchors(
      [
        { x: 460, y: 302 },
        { x: 520, y: 302 },
        { x: 520, y: 142 },
        { x: 560, y: 142 },
      ],
      srv,
      flv,
    )

    expect(snapped).toEqual([
      { x: sEm.x + sEm.width + 2.5, y: sEm.cy },
      { x: 520, y: sEm.cy },
      { x: 520, y: tEm.cy },
      { x: tEm.x - 2.5, y: tEm.cy },
    ])
    // Every segment remains strictly horizontal or vertical
    for (let i = 1; i < snapped.length; i++) {
      const a = snapped[i - 1]!
      const b = snapped[i]!
      expect(a.x === b.x || a.y === b.y).toBe(true)
    }
  })

  it('leaves non-icon-first routes unchanged', () => {
    const plainA: CanvasNode = {
      ...createEmblemNode('a', 0, 0),
      styleOverrides: { presentation: 'card' },
    }
    const plainB: CanvasNode = {
      ...createEmblemNode('b', 200, 0),
      styleOverrides: { presentation: 'card' },
    }
    const pts = [
      { x: 148, y: 42 },
      { x: 200, y: 42 },
    ]
    expect(snapRouteToEmblemAnchors(pts, plainA, plainB)).toEqual(pts)
  })
})
