export type NodeId = string
export type EdgeId = string

// ---------------------------------------------------------------------------
// Node kind — behavioral category (determines editing, layout, interactions)
// ---------------------------------------------------------------------------

export type CanvasNodeKind =
  | 'editable'
  | 'group'
  | 'database'
  | 'placeholder'
  | 'generation'

// ---------------------------------------------------------------------------
// Visual shape — rendering form (corner radius, outline, silhouette)
// ---------------------------------------------------------------------------

export type CanvasNodeShapeName = 'box' | 'group'

// ---------------------------------------------------------------------------
// Geometry / layout primitives
// ---------------------------------------------------------------------------

export type CanvasPoint = {
  x: number
  y: number
}

export type CanvasNodeLayoutMode = 'auto' | 'manual'

export type CanvasRoutingAuthorityMode = 'auto' | 'manual'

/**
 * Inner-layout strategy for grouped child nodes. Each strategy maps to a
 * real ELK algorithm run inside the group via `SEPARATE_CHILDREN`:
 *
 * - `auto`     — detect from group contents (no internal edges → `pack`,
 *                otherwise → `flow`). Recommended default.
 * - `pack`     — `elk.rectpacking`, aspect-ratio-aware compact grid for
 *                children without internal edges.
 * - `flow`     — `elk.layered`, pipeline/chain of children with edges.
 * - `tree`     — `elk.mrtree`, one parent fanning to leaves.
 * - `cluster`  — `elk.force`, organic cluster of loosely-related children.
 * - `hub`      — `elk.radial`, central child surrounded by spokes.
 * - `nested`   — no algorithm of its own: the root layout places the children
 *                (`INCLUDE_CHILDREN`), which is the only mode in which edges
 *                may cross the container wall.
 */
export type CanvasGroupLayoutStrategy =
  | 'auto'
  | 'pack'
  | 'flow'
  | 'tree'
  | 'cluster'
  | 'hub'
  | 'nested'

/**
 * @deprecated retained only for reading legacy persisted recipes.
 * Use `strategy` instead. Both legacy values map to `strategy: 'auto'`.
 */
export type CanvasGroupLayoutMode = 'auto-pack' | 'freeform'

export type CanvasComponentPackingMode = 'auto' | 'off'

export type CanvasComponentSortOrder = 'size' | 'order'

export type CanvasGroupLayoutPolicy = {
  strategy?: CanvasGroupLayoutStrategy
  /** @deprecated migrated to `strategy` on read; no longer authored. */
  mode?: CanvasGroupLayoutMode
  aspectRatio?: number
  /** Pack independent connected components inside a nested container into a multi-column grid. @default 'auto' */
  packComponents?: CanvasComponentPackingMode
  /** Order of packed connected components: 'size' groups tall multi-branch components together; 'order' keeps input order. @default 'size' */
  sortComponents?: CanvasComponentSortOrder
  /** Keep edge-free siblings in a dedicated infrastructure band alongside packed components. @default true */
  separateEdgeFree?: boolean
  /** Target aspect ratio for the packed connected-component grid inside a nested container. @default 1.45 */
  componentAspectRatio?: number
  /** Direct-child threshold above which an edge-free group stacks cleanly above compact standalone items. @default 3 */
  largeZoneChildThreshold?: number
  gapX?: number
  gapY?: number
  maxColumns?: number
  maxWidth?: number
  padding?: {
    top?: number
    right?: number
    bottom?: number
    left?: number
  }
}

// ---------------------------------------------------------------------------
// Style overrides — per-node visual customisation from style templates
// ---------------------------------------------------------------------------

export type CanvasNodePresentation = 'icon-first' | 'subnet-bar' | 'card'

export type CanvasGroupVariant = 'tenant' | 'package' | 'network' | 'zone'

export type CanvasNodeStatusTone = 'running' | 'warning' | 'error' | 'stopped'

export type CanvasNodeStyleOverrides = {
  /** Backend shape key (e.g. "cylinder", "cloud", "server", "hexagon"). */
  shapeKey?: string
  /** Explicit border / stroke color (hex). */
  borderColor?: string
  /** Explicit background / fill color (hex). */
  backgroundColor?: string
  /** Architectural node presentation mode. */
  presentation?: CanvasNodePresentation
  /** Architectural group container style. */
  groupVariant?: CanvasGroupVariant
  /** Subtle runtime status dot tone on icon-first nodes. */
  statusTone?: CanvasNodeStatusTone
  /** Compact category label for Konva-native group headers. */
  groupCategory?: string
  /** Plain record title for Konva-native group headers. */
  groupTitle?: string
  /** Optional second-line metadata / capacity summary for Konva-native group headers. */
  groupSubtitle?: string
}

// ---------------------------------------------------------------------------
// Node types — discriminated on `kind`
// ---------------------------------------------------------------------------

type CanvasNodeBase = {
  id: NodeId
  kind: CanvasNodeKind
  /** Visual shape — drives corner radius, outline style, silhouette. */
  shape: CanvasNodeShapeName
  parentGroupId?: NodeId
  layoutMode: CanvasNodeLayoutMode

  x: number
  y: number
  width: number
  height: number

  lexicalJson: string
  html: string

  contentHeight: number
  version: number

  /** Per-node visual overrides from style template typeSpecificData. */
  styleOverrides?: CanvasNodeStyleOverrides
}

/** User-editable rich-text node. Can take any visual shape. */
export type CanvasEditableNode = CanvasNodeBase & {
  kind: 'editable'
  appLabel: string
  modelName: string
  recordId?: string
}

/** Container that clusters child nodes. */
export type CanvasGroupNode = CanvasNodeBase & {
  kind: 'group'
  shape: 'group'
  groupLayout?: CanvasGroupLayoutPolicy
  appLabel?: string
  modelName?: string
  recordId?: string
}

/** Read-only schema model display. */
export type CanvasDatabaseNode = CanvasNodeBase & {
  kind: 'database'
  appLabel: string
  modelName: string
}

/** Preview carousel of relational children. */
export type CanvasPlaceholderNode = CanvasNodeBase & {
  kind: 'placeholder'
  appLabel: string
  modelName: string
  sourceNodeId: NodeId
}

/** Guided generation wizard step. */
export type CanvasGenerationNode = CanvasNodeBase & {
  kind: 'generation'
}

export type CanvasNode =
  | CanvasEditableNode
  | CanvasGroupNode
  | CanvasDatabaseNode
  | CanvasPlaceholderNode
  | CanvasGenerationNode

// ---------------------------------------------------------------------------
// Node kind capability helpers
// ---------------------------------------------------------------------------

/** Kinds whose content is user-editable via the Lexical overlay. */
export function isEditableNodeKind(kind: CanvasNodeKind): boolean {
  return kind === 'editable' || kind === 'group'
}

/** Kinds that can contain child nodes. */
export function isContainerNodeKind(kind: CanvasNodeKind): boolean {
  return kind === 'group'
}

/** Kinds that carry a data scope (appLabel / modelName). */
export function hasDataScope(
  node: CanvasNode,
): node is
  | CanvasEditableNode
  | CanvasDatabaseNode
  | CanvasPlaceholderNode
  | (CanvasGroupNode & { appLabel: string; modelName: string }) {
  return (
    node.kind === 'editable' ||
    node.kind === 'database' ||
    node.kind === 'placeholder' ||
    (node.kind === 'group' &&
      typeof node.appLabel === 'string' &&
      typeof node.modelName === 'string')
  )
}

// ---------------------------------------------------------------------------
// Edges
// ---------------------------------------------------------------------------

export type CanvasEdgeKind =
  | 'default'
  | 'foreign-key'
  | 'many-to-many'
  | 'one-to-one'
  | 'proxy'
  | 'relation'
  | 'subclass'

export type CanvasPortSide = 'LEFT' | 'RIGHT' | 'TOP' | 'BOTTOM'

export type CanvasFlowDirection = 'LR' | 'RL' | 'TB' | 'BT'

export type CanvasPortRef = {
  side?: CanvasPortSide
  slot?: number
  slotCount?: number
}

export type CanvasEdge = {
  id: EdgeId
  sourceNodeId: NodeId
  targetNodeId: NodeId
  kind: CanvasEdgeKind
  sourcePort?: CanvasPortRef
  targetPort?: CanvasPortRef
  label?: string
  labelPoint?: CanvasPoint
  routePoints?: Array<CanvasPoint>
}

// ---------------------------------------------------------------------------
// Layout
// ---------------------------------------------------------------------------

export type CanvasNodeFrame = {
  id: NodeId
  x: number
  y: number
  width: number
  height: number
}

export type CanvasEdgeRoute = {
  id: EdgeId
  labelPoint?: CanvasPoint
  points: Array<CanvasPoint>
}

export type CanvasGraphLayoutResult = {
  nodeFrames: Array<CanvasNodeFrame>
  edgeRoutes: Array<CanvasEdgeRoute>
}

// ---------------------------------------------------------------------------
// Canvas state
// ---------------------------------------------------------------------------

export type CanvasState = {
  nodesById: Record<NodeId, CanvasNode>
  nodeOrder: Array<NodeId>
  edgesById: Record<EdgeId, CanvasEdge>
  edgeOrder: Array<EdgeId>
  childIdsByGroupId: Record<NodeId, Array<NodeId>>
  selectedNodeId: NodeId | null
  selectedNodeIds: Array<NodeId>
  isMarqueeSelecting: boolean
  editingNodeId: NodeId | null
}
