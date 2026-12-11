import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useState,
} from 'react'
import type { ReactNode } from 'react'

import { useCanvasEdgeIds, useCanvasEdges } from '@/store/canvasStore'
import type { CanvasEdge, EdgeId, NodeId } from '../model/types'

export type CanvasTraceState = {
  focusNodeId: NodeId
  activeNodeIds: ReadonlySet<NodeId>
  activeEdgeIds: ReadonlySet<EdgeId>
  hasConnectedEdges: boolean
}

/**
 * Walks directed upstream (ancestors) and downstream (descendants) edges from
 * `focusNodeId` so hovering/clicking any node isolates its exact causal chain
 * (e.g. Service -> Server -> Flavor) without leaking into unrelated siblings.
 */
export function computeTracedSubgraph(
  focusNodeId: NodeId | null,
  edgesById: Record<EdgeId, CanvasEdge>,
  edgeOrder: ReadonlyArray<EdgeId>,
): CanvasTraceState | null {
  if (!focusNodeId) return null

  const outgoingByNode = new Map<NodeId, Array<CanvasEdge>>()
  const incomingByNode = new Map<NodeId, Array<CanvasEdge>>()

  for (const edgeId of edgeOrder) {
    const edge = edgesById[edgeId]
    if (!edge) continue
    const outList = outgoingByNode.get(edge.sourceNodeId) ?? []
    outList.push(edge)
    outgoingByNode.set(edge.sourceNodeId, outList)

    const inList = incomingByNode.get(edge.targetNodeId) ?? []
    inList.push(edge)
    incomingByNode.set(edge.targetNodeId, inList)
  }

  const activeNodeIds = new Set<NodeId>([focusNodeId])
  const activeEdgeIds = new Set<EdgeId>()

  // Walk downstream (focus -> target -> ...)
  const downQueue: Array<NodeId> = [focusNodeId]
  const downVisited = new Set<NodeId>([focusNodeId])
  while (downQueue.length > 0) {
    const current = downQueue.shift()!
    for (const edge of outgoingByNode.get(current) ?? []) {
      activeEdgeIds.add(edge.id)
      activeNodeIds.add(edge.targetNodeId)
      if (!downVisited.has(edge.targetNodeId)) {
        downVisited.add(edge.targetNodeId)
        downQueue.push(edge.targetNodeId)
      }
    }
  }

  // Walk upstream (... -> source -> focus)
  const upQueue: Array<NodeId> = [focusNodeId]
  const upVisited = new Set<NodeId>([focusNodeId])
  while (upQueue.length > 0) {
    const current = upQueue.shift()!
    for (const edge of incomingByNode.get(current) ?? []) {
      activeEdgeIds.add(edge.id)
      activeNodeIds.add(edge.sourceNodeId)
      if (!upVisited.has(edge.sourceNodeId)) {
        upVisited.add(edge.sourceNodeId)
        upQueue.push(edge.sourceNodeId)
      }
    }
  }

  return {
    focusNodeId,
    activeNodeIds,
    activeEdgeIds,
    hasConnectedEdges: activeEdgeIds.size > 0,
  }
}

type CanvasTraceContextValue = {
  enabled: boolean
  trace: CanvasTraceState | null
  pinnedNodeId: NodeId | null
  setHoveredNodeId: (nodeId: NodeId | null) => void
  togglePinnedNodeId: (nodeId: NodeId) => void
  clearTrace: () => void
}

const DEFAULT_TRACE_CONTEXT: CanvasTraceContextValue = {
  enabled: false,
  trace: null,
  pinnedNodeId: null,
  setHoveredNodeId: () => {},
  togglePinnedNodeId: () => {},
  clearTrace: () => {},
}

const CanvasTraceContext = createContext<CanvasTraceContextValue>(
  DEFAULT_TRACE_CONTEXT,
)

export function CanvasTraceProvider({
  enabled,
  children,
}: {
  enabled: boolean
  children: ReactNode
}) {
  const edgesById = useCanvasEdges()
  const edgeOrder = useCanvasEdgeIds()
  const [hoveredNodeId, setHoveredNodeIdState] = useState<NodeId | null>(null)
  const [pinnedNodeId, setPinnedNodeId] = useState<NodeId | null>(null)

  const setHoveredNodeId = useCallback(
    (nodeId: NodeId | null) => {
      if (!enabled) return
      setHoveredNodeIdState(nodeId)
    },
    [enabled],
  )

  const togglePinnedNodeId = useCallback(
    (nodeId: NodeId) => {
      if (!enabled) return
      setPinnedNodeId((prev) => (prev === nodeId ? null : nodeId))
    },
    [enabled],
  )

  const clearTrace = useCallback(() => {
    setHoveredNodeIdState(null)
    setPinnedNodeId(null)
  }, [])

  const focusNodeId = enabled ? (hoveredNodeId ?? pinnedNodeId) : null

  const trace = useMemo(
    () => computeTracedSubgraph(focusNodeId, edgesById, edgeOrder),
    [focusNodeId, edgesById, edgeOrder],
  )

  const value = useMemo<CanvasTraceContextValue>(
    () => ({
      enabled,
      trace,
      pinnedNodeId: enabled ? pinnedNodeId : null,
      setHoveredNodeId,
      togglePinnedNodeId,
      clearTrace,
    }),
    [
      enabled,
      trace,
      pinnedNodeId,
      setHoveredNodeId,
      togglePinnedNodeId,
      clearTrace,
    ],
  )

  return (
    <CanvasTraceContext.Provider value={value}>
      {children}
    </CanvasTraceContext.Provider>
  )
}

export function useCanvasTrace() {
  return useContext(CanvasTraceContext)
}
