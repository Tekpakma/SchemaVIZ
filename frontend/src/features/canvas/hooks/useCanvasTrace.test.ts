import { describe, expect, it } from 'vitest'

import { computeTracedSubgraph } from './useCanvasTrace'
import type { CanvasEdge } from '../model/types'

const edges: Record<string, CanvasEdge> = {
  e1: { id: 'e1', sourceNodeId: 'svc1', targetNodeId: 'srv1', kind: 'default' },
  e2: { id: 'e2', sourceNodeId: 'svc2', targetNodeId: 'srv2', kind: 'default' },
  e3: { id: 'e3', sourceNodeId: 'srv1', targetNodeId: 'flv1', kind: 'default' },
  e4: { id: 'e4', sourceNodeId: 'srv2', targetNodeId: 'flv1', kind: 'default' },
}
const edgeOrder = ['e1', 'e2', 'e3', 'e4']

describe('computeTracedSubgraph', () => {
  it('traces exact upstream/downstream chain from a Server without leaking into sibling servers sharing the same Flavor', () => {
    const trace = computeTracedSubgraph('srv1', edges, edgeOrder)
    expect(trace).not.toBeNull()
    expect(trace?.hasConnectedEdges).toBe(true)
    expect([...(trace?.activeNodeIds ?? [])].sort()).toEqual([
      'flv1',
      'srv1',
      'svc1',
    ])
    expect([...(trace?.activeEdgeIds ?? [])].sort()).toEqual(['e1', 'e3'])
  })

  it('traces all dependent servers and services upstream from a shared Flavor', () => {
    const trace = computeTracedSubgraph('flv1', edges, edgeOrder)
    expect(trace?.hasConnectedEdges).toBe(true)
    expect([...(trace?.activeNodeIds ?? [])].sort()).toEqual([
      'flv1',
      'srv1',
      'srv2',
      'svc1',
      'svc2',
    ])
    expect([...(trace?.activeEdgeIds ?? [])].sort()).toEqual([
      'e1',
      'e2',
      'e3',
      'e4',
    ])
  })

  it('marks isolated nodes as hasConnectedEdges: false so hovering them does not dim unrelated edges', () => {
    const trace = computeTracedSubgraph('subnet1', edges, edgeOrder)
    expect(trace?.focusNodeId).toBe('subnet1')
    expect(trace?.hasConnectedEdges).toBe(false)
    expect(trace?.activeEdgeIds.size).toBe(0)
  })
})
