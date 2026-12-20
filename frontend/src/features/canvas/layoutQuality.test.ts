import type { ElkNode } from 'elkjs/lib/elk-api'
import { describe, expect, it } from 'vitest'

import {
  createCanvasLayoutInputFromGraph,
  createGraphLayoutResult,
} from './layoutAdapters'
import { balanceLayout } from './layoutQuality'

const input = createCanvasLayoutInputFromGraph({ nodes: [], edges: [] })

function column(count: number): ElkNode {
  return {
    id: 'root',
    width: 168,
    height: count * 100 + 20,
    layoutOptions: { 'elk.algorithm': 'layered', 'elk.spacing.nodeNode': '20' },
    children: Array.from({ length: count }, (_, i) => ({
      id: String(i),
      x: 20,
      y: 20 + i * 100,
      width: 128,
      height: 80,
    })),
  }
}

describe('layout quality guard', () => {
  it('leaves normal, over-budget and explicitly directional drawings alone', () => {
    const normal = { ...column(10), width: 1280 }
    const huge = column(5000)
    const tree = { ...column(40), layoutOptions: { 'elk.algorithm': 'mrtree' } }
    const routed = {
      ...column(40),
      edges: [{ id: 'e', sources: ['0'], targets: ['1'] }],
    }
    for (const graph of [normal, huge, tree, routed]) {
      expect(balanceLayout(graph, input)).toBe(graph)
    }
  })

  it.each([10, 228, 1000])(
    'packs %i mixed-size nodes inside their header and margins',
    (count) => {
      const group = column(count)
      group.id = 'group'
      group.layoutOptions!['elk.algorithm'] = 'rectpacking'
      for (const [i, child] of group.children!.entries()) {
        if (i % 3 === 0) child.height = 65
      }
      const root = { ...column(count), children: [{ ...group, x: 0, y: 0 }] }
      const result = balanceLayout(root, input)
      expect(result.width! / result.height!).toBeGreaterThan(0.65)
      expect(result.width! / result.height!).toBeLessThan(3)
      const packed = result.children![0]!
      expect(packed.children).toHaveLength(count)
      let right = 0,
        bottom = 0,
        row = -1
      for (const child of packed.children!) {
        if (child.y !== row) {
          expect(child.y!).toBeGreaterThanOrEqual(bottom + 20)
          right = 0
          row = child.y!
        }
        expect(child.x!).toBeGreaterThanOrEqual(right + 20)
        right = child.x! + child.width!
        bottom = Math.max(bottom, child.y! + child.height!)
        expect(right).toBeLessThanOrEqual(packed.width! - 20)
        expect(bottom).toBeLessThanOrEqual(packed.height! - 20)
      }
    },
  )

  it('translates a routed component and its edge together', () => {
    const graph = column(50)
    const block = graph.children![20]!
    block.children = [
      { id: 'a', x: 0, y: 0, width: 20, height: 20 },
      { id: 'b', x: 100, y: 0, width: 20, height: 20 },
    ]
    block.edges = [
      {
        id: 'e',
        sources: ['a'],
        targets: ['b'],
        container: block.id,
        sections: [
          {
            id: 's',
            startPoint: { x: 20, y: 10 },
            endPoint: { x: 100, y: 10 },
          },
        ],
      },
    ]
    const result = createGraphLayoutResult(balanceLayout(graph, input))
    const a = result.nodeFrames.find((f) => f.id === 'a')!
    expect(a.y).toBeLessThan(block.y!)
    expect(result.edgeRoutes[0]!.points).toEqual([
      { x: a.x + 20, y: a.y + 10 },
      { x: a.x + 100, y: a.y + 10 },
    ])
  })
})
