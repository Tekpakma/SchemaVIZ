import { Group, Rect, Shape, Transformer } from 'react-konva'
import {
  useCanvasActions,
  useCanvasEditingNodeId,
  useCanvasNode,
  useSelectedNodeId,
  useSelectedNodeIds,
  useShowResolvedReferences,
} from '@/store/canvasStore'
import { getRenderTagLayout } from '@/features/rendering/renderTagCache'
import {
  CANVAS_NODE_BORDER_FALLBACKS,
  CANVAS_NODE_SURFACE_VARIABLE,
  CANVAS_SELECT_COLOR,
  CANVAS_SURFACE_FALLBACKS,
  resolveCanvasThemeColor,
} from '@/features/canvas/themeColors'
import { useTheme } from '@/features/theme/useTheme'
import { drawLayout } from 'render-tag'
import type { LayoutResult } from 'render-tag'
import type {
  CanvasGroupVariant,
  CanvasNodePresentation,
  CanvasNodeStatusTone,
  NodeId,
} from '@/features/canvas/model/types'
import { memo, useCallback, useMemo } from 'react'
import type { KonvaEventObject } from 'konva/lib/Node'
import { getCanvasNodeShapeDefinition } from '../nodeShapes'
import {
  drawArchitecturalGroupSurface,
  drawComponentTileSurface,
  drawSubnetBarSurface,
  ICON_FIRST_TEXT_OFFSET_Y,
  SUBNET_BAR_TEXT_OFFSET_X,
} from '../architecturalSymbols'
import type { NodeHighlightState } from '../architecturalSymbols'
import { useCanvasTrace } from '../hooks/useCanvasTrace'
import type { ResolvedTheme } from '@/features/theme/constants'
import { getRenderTagTextBounds } from '@/features/rendering/renderTagTextBounds'
import { useNodeResizeTransformer } from '../hooks/useNodeResizeTransformer'
import type { NodeResizeFrame } from '../hooks/useNodeResizeTransformer'
import { useCanvasHelperLines } from '../hooks/useCanvasHelperLines'

type RichTextNodeProps = {
  nodeId: NodeId
  onDragEnd?: () => void
  readOnly?: boolean
}

type RichTextNodeSurfaceProps = {
  width: number
  height: number
  fill: string
  opacity?: number
  stroke?: string
  dash?: Array<number>
  cornerRadius: number
  shapeKey?: string
  presentation?: CanvasNodePresentation
  statusTone?: CanvasNodeStatusTone
  highlight?: NodeHighlightState
  groupVariant?: CanvasGroupVariant
  groupTitle?: string
  groupCategory?: string
  groupSubtitle?: string
  theme: ResolvedTheme
}

type RichTextNodeContentProps = {
  x: number
  y: number
  width: number
  height: number
  layoutResult: LayoutResult
}

// ---------------------------------------------------------------------------
// Custom shape scene functions (Konva sceneFunc) for non-default shapes.
// These paint the same silhouettes as the backend shape_registry SVG, but
// using the Canvas 2D API so Konva can composite them with fill/stroke.
// ---------------------------------------------------------------------------

function drawCylinderScene(
  ctx: CanvasRenderingContext2D,
  w: number,
  h: number,
) {
  const ry = Math.min(h * 0.12, 16)
  const top = ry
  const bottom = h - ry

  // Body
  ctx.moveTo(0, top)
  ctx.lineTo(0, bottom)
  ctx.ellipse(w / 2, bottom, w / 2, ry, 0, Math.PI, 0, true)
  ctx.lineTo(w, top)
  ctx.ellipse(w / 2, top, w / 2, ry, 0, 0, Math.PI, true)
  ctx.closePath()
}

function drawCloudScene(ctx: CanvasRenderingContext2D, w: number, h: number) {
  // Normalised cloud path scaled to (w, h)
  const sx = w / 120
  const sy = h / 55
  ctx.moveTo(0 * sx, 35 * sy)
  ctx.quadraticCurveTo(0 * sx, 15 * sy, 20 * sx, 15 * sy)
  ctx.quadraticCurveTo(20 * sx, 0 * sy, 40 * sx, 0 * sy)
  ctx.quadraticCurveTo(60 * sx, 0 * sy, 70 * sx, 10 * sy)
  ctx.quadraticCurveTo(90 * sx, 5 * sy, 100 * sx, 20 * sy)
  ctx.quadraticCurveTo(120 * sx, 20 * sy, 120 * sx, 40 * sy)
  ctx.quadraticCurveTo(120 * sx, 55 * sy, 100 * sx, 55 * sy)
  ctx.lineTo(20 * sx, 55 * sy)
  ctx.quadraticCurveTo(0 * sx, 55 * sy, 0 * sx, 35 * sy)
  ctx.closePath()
}

function drawServerScene(ctx: CanvasRenderingContext2D, w: number, h: number) {
  const r = 8
  const bezelH = Math.min(18, Math.max(14, h * 0.18))

  // Chassis (rounded rect)
  ctx.moveTo(r, 0)
  ctx.arcTo(w, 0, w, h, r)
  ctx.arcTo(w, h, 0, h, r)
  ctx.arcTo(0, h, 0, 0, r)
  ctx.arcTo(0, 0, w, 0, r)
  ctx.closePath()

  // Compact top rack bezel divider (leaves entire body below open for text)
  ctx.moveTo(0, bezelH)
  ctx.lineTo(w, bezelH)

  // Three crisp status LEDs in the top-left bezel
  const ledY = bezelH / 2
  for (let i = 0; i < 3; i++) {
    const cx = 13 + i * 9
    ctx.moveTo(cx + 2.2, ledY)
    ctx.arc(cx, ledY, 2.2, 0, Math.PI * 2)
  }

  // Compact vent line on the top-right bezel
  const ventRight = w - 12
  const ventLeft = Math.max(w - 40, 48)
  if (ventRight > ventLeft) {
    ctx.moveTo(ventLeft, ledY)
    ctx.lineTo(ventRight, ledY)
  }
}

function drawPolygonScene(
  ctx: CanvasRenderingContext2D,
  points: Array<[number, number]>,
) {
  points.forEach(([x, y], index) => {
    if (index === 0) ctx.moveTo(x, y)
    else ctx.lineTo(x, y)
  })
  ctx.closePath()
}

function drawHexagonScene(ctx: CanvasRenderingContext2D, w: number, h: number) {
  const inset = Math.min(w * 0.15, h * 0.5)
  drawPolygonScene(ctx, [
    [inset, 0],
    [w - inset, 0],
    [w, h / 2],
    [w - inset, h],
    [inset, h],
    [0, h / 2],
  ])
}

function drawDiamondScene(ctx: CanvasRenderingContext2D, w: number, h: number) {
  drawPolygonScene(ctx, [
    [w / 2, 0],
    [w, h / 2],
    [w / 2, h],
    [0, h / 2],
  ])
}

function drawShieldScene(ctx: CanvasRenderingContext2D, w: number, h: number) {
  const shoulder = h * 0.14
  const waist = h * 0.5
  ctx.moveTo(w / 2, 0)
  ctx.lineTo(w, shoulder)
  ctx.lineTo(w, waist)
  ctx.quadraticCurveTo(w, h * 0.82, w / 2, h)
  ctx.quadraticCurveTo(0, h * 0.82, 0, waist)
  ctx.lineTo(0, shoulder)
  ctx.closePath()
}

function drawQueueScene(ctx: CanvasRenderingContext2D, w: number, h: number) {
  // A cylinder lying on its side: caps left and right.
  const rx = Math.min(w * 0.1, 16)
  ctx.moveTo(rx, 0)
  ctx.lineTo(w - rx, 0)
  ctx.ellipse(w - rx, h / 2, rx, h / 2, 0, -Math.PI / 2, Math.PI / 2, false)
  ctx.lineTo(rx, h)
  ctx.ellipse(rx, h / 2, rx, h / 2, 0, Math.PI / 2, (3 * Math.PI) / 2, false)
  ctx.closePath()
  // Visible left lid
  ctx.moveTo(rx, 0)
  ctx.ellipse(rx, h / 2, rx, h / 2, 0, -Math.PI / 2, Math.PI / 2, false)
}

function drawPersonScene(ctx: CanvasRenderingContext2D, w: number, h: number) {
  const headR = Math.min(w, h) * 0.17
  const headCy = headR + 2
  const shoulders = headCy + headR + h * 0.06
  ctx.moveTo(w / 2 + headR, headCy)
  ctx.arc(w / 2, headCy, headR, 0, Math.PI * 2)
  ctx.moveTo(w * 0.1, h)
  ctx.quadraticCurveTo(w * 0.1, shoulders, w / 2, shoulders)
  ctx.quadraticCurveTo(w * 0.9, shoulders, w * 0.9, h)
  ctx.closePath()
}

function drawDocumentScene(
  ctx: CanvasRenderingContext2D,
  w: number,
  h: number,
) {
  const wave = h * 0.12
  ctx.moveTo(0, 0)
  ctx.lineTo(w, 0)
  ctx.lineTo(w, h - wave)
  ctx.quadraticCurveTo(w * 0.75, h - wave * 2, w / 2, h - wave)
  ctx.quadraticCurveTo(w * 0.25, h, 0, h - wave)
  ctx.closePath()
}

function drawNetworkScene(ctx: CanvasRenderingContext2D, w: number, h: number) {
  const pad = 2
  const r = Math.min(4, (w - pad * 2) / 2, (h - pad * 2) / 2)
  ctx.moveTo(pad + r, pad)
  ctx.arcTo(w - pad, pad, w - pad, h - pad, r)
  ctx.arcTo(w - pad, h - pad, pad, h - pad, r)
  ctx.arcTo(pad, h - pad, pad, pad, r)
  ctx.arcTo(pad, pad, w - pad, pad, r)
  ctx.closePath()
}

function drawPillScene(ctx: CanvasRenderingContext2D, w: number, h: number) {
  const r = Math.min(h / 2, w / 2)
  ctx.moveTo(r, 0)
  ctx.arcTo(w, 0, w, h, r)
  ctx.arcTo(w, h, 0, h, r)
  ctx.arcTo(0, h, 0, 0, r)
  ctx.arcTo(0, 0, w, 0, r)
  ctx.closePath()
}

function drawChamferScene(ctx: CanvasRenderingContext2D, w: number, h: number) {
  const cut = Math.min(14, w * 0.12, h * 0.24)
  drawPolygonScene(ctx, [
    [cut, 0],
    [w - cut, 0],
    [w, cut],
    [w, h - cut],
    [w - cut, h],
    [cut, h],
    [0, h - cut],
    [0, cut],
  ])
}

function drawFolderScene(ctx: CanvasRenderingContext2D, w: number, h: number) {
  const r = 6
  const tabH = Math.min(14, h * 0.18)
  const tabW = Math.min(w * 0.42, 84)
  ctx.moveTo(0, tabH)
  ctx.lineTo(0, r)
  ctx.quadraticCurveTo(0, 0, r, 0)
  ctx.lineTo(tabW - 10, 0)
  ctx.quadraticCurveTo(tabW - 4, 0, tabW, tabH * 0.55)
  ctx.lineTo(tabW + 6, tabH)
  ctx.lineTo(w - r, tabH)
  ctx.quadraticCurveTo(w, tabH, w, tabH + r)
  ctx.lineTo(w, h - r)
  ctx.quadraticCurveTo(w, h, w - r, h)
  ctx.lineTo(r, h)
  ctx.quadraticCurveTo(0, h, 0, h - r)
  ctx.closePath()
}

function drawStackScene(ctx: CanvasRenderingContext2D, w: number, h: number) {
  const offset = 7
  const r = 8
  const fw = w - offset
  const fh = h - offset

  // Back stacked card peek (top-right)
  ctx.moveTo(offset + r, 0)
  ctx.arcTo(w, 0, w, fh, r)
  ctx.arcTo(w, fh, offset, fh, r)
  ctx.lineTo(fw, fh)
  ctx.moveTo(offset + r, 0)
  ctx.lineTo(offset, offset)

  // Front primary card
  ctx.moveTo(r, offset)
  ctx.arcTo(fw, offset, fw, h, r)
  ctx.arcTo(fw, h, 0, h, r)
  ctx.arcTo(0, h, 0, offset, r)
  ctx.arcTo(0, offset, fw, offset, r)
  ctx.closePath()
}

function drawGatewayScene(ctx: CanvasRenderingContext2D, w: number, h: number) {
  const tip = Math.min(20, w * 0.14)
  const notch = Math.min(12, w * 0.08)
  drawPolygonScene(ctx, [
    [0, 0],
    [w - tip, 0],
    [w, h / 2],
    [w - tip, h],
    [0, h],
    [notch, h / 2],
  ])
}

const CUSTOM_SHAPE_SCENES: Record<
  string,
  (ctx: CanvasRenderingContext2D, w: number, h: number) => void
> = {
  cylinder: drawCylinderScene,
  database: drawCylinderScene,
  cloud: drawCloudScene,
  server: drawServerScene,
  hexagon: drawHexagonScene,
  diamond: drawDiamondScene,
  shield: drawShieldScene,
  queue: drawQueueScene,
  person: drawPersonScene,
  document: drawDocumentScene,
  network: drawNetworkScene,
  pill: drawPillScene,
  chamfer: drawChamferScene,
  folder: drawFolderScene,
  stack: drawStackScene,
  gateway: drawGatewayScene,
}

function hexWithAlpha(color: string, alpha: number): string {
  const match = /^#([0-9a-f]{6})$/i.exec(color.trim())
  if (!match) return color
  const hex = match[1]!
  const r = Number.parseInt(hex.slice(0, 2), 16)
  const g = Number.parseInt(hex.slice(2, 4), 16)
  const b = Number.parseInt(hex.slice(4, 6), 16)
  return `rgba(${r}, ${g}, ${b}, ${alpha})`
}

function getShapeTopContentInset(shapeKey: string | undefined, height: number) {
  if (shapeKey === 'server') return Math.min(18, Math.max(14, height * 0.18))
  if (shapeKey === 'folder') return Math.min(14, height * 0.18)
  if (shapeKey === 'stack') return 7
  return 0
}

const NETWORK_DASH = [6, 4]

const RichTextNodeSurface = memo(function RichTextNodeSurface({
  width,
  height,
  fill,
  opacity,
  stroke,
  dash,
  cornerRadius,
  shapeKey,
  presentation,
  statusTone,
  highlight = 'none',
  groupVariant,
  groupTitle,
  groupCategory,
  groupSubtitle,
  theme,
}: RichTextNodeSurfaceProps) {
  // 1. Konva-native COSMOS Swiss-Grid architectural group container
  if (groupTitle) {
    return (
      <Shape
        width={width}
        height={height}
        perfectDrawEnabled={false}
        listening
        sceneFunc={(context, shape) => {
          drawArchitecturalGroupSurface(
            context._context,
            shape.width(),
            shape.height(),
            theme,
            groupVariant ?? 'zone',
            groupTitle,
            groupCategory,
            groupSubtitle,
          )
        }}
        hitFunc={(context, shape) => {
          context.beginPath()
          context.rect(0, 0, shape.width(), shape.height())
          context.closePath()
          context.fillStrokeShape(shape)
        }}
      />
    )
  }

  // 2. COSMOS Architectural Component Tile (recessed icon well + crisp frame)
  if (presentation === 'icon-first') {
    return (
      <Shape
        width={width}
        height={height}
        perfectDrawEnabled={false}
        listening
        sceneFunc={(context, shape) => {
          drawComponentTileSurface(
            context._context,
            shape.width(),
            shape.height(),
            shapeKey,
            theme,
            statusTone,
            highlight,
          )
        }}
        hitFunc={(context, shape) => {
          context.beginPath()
          context.rect(0, 0, shape.width(), shape.height())
          context.closePath()
          context.fillStrokeShape(shape)
        }}
      />
    )
  }

  // 3. Flat technical Subnet Bar (left bus line + topology icon)
  if (presentation === 'subnet-bar') {
    return (
      <Shape
        width={width}
        height={height}
        perfectDrawEnabled={false}
        listening
        sceneFunc={(context, shape) => {
          drawSubnetBarSurface(
            context._context,
            shape.width(),
            shape.height(),
            theme,
            highlight,
          )
        }}
        hitFunc={(context, shape) => {
          context.beginPath()
          context.rect(0, 0, shape.width(), shape.height())
          context.closePath()
          context.fillStrokeShape(shape)
        }}
      />
    )
  }

  const isCustomShape = shapeKey && shapeKey !== 'default' && shapeKey !== 'box'

  if (isCustomShape) {
    const drawScene = CUSTOM_SHAPE_SCENES[shapeKey]
    return (
      <Shape
        width={width}
        height={height}
        fill={fill}
        opacity={opacity}
        stroke={stroke}
        dash={dash ?? (shapeKey === 'network' ? NETWORK_DASH : undefined)}
        strokeScaleEnabled={false}
        perfectDrawEnabled={false}
        listening
        sceneFunc={(context, shape) => {
          const ctx = context._context
          ctx.beginPath()
          if (drawScene) {
            drawScene(ctx, shape.width(), shape.height())
          } else {
            // Fallback: rounded rect
            const w = shape.width()
            const h = shape.height()
            const r = cornerRadius
            ctx.moveTo(r, 0)
            ctx.arcTo(w, 0, w, h, r)
            ctx.arcTo(w, h, 0, h, r)
            ctx.arcTo(0, h, 0, 0, r)
            ctx.arcTo(0, 0, w, 0, r)
            ctx.closePath()
          }
          context.fillStrokeShape(shape)
        }}
      />
    )
  }

  return (
    <Rect
      width={width}
      height={height}
      fill={fill}
      opacity={opacity}
      stroke={stroke}
      dash={dash}
      strokeScaleEnabled={false}
      cornerRadius={cornerRadius}
      // Konva normally does an extra draw pass to perfectly composite
      // fill + stroke + opacity together. The visual difference for a
      // solid rounded rect is imperceptible; skipping the extra pass
      // is the recommended optimisation when you have many such shapes.
      // https://konvajs.org/docs/performance/Disable_Perfect_Draw.html
      perfectDrawEnabled={false}
      listening
    />
  )
})

const RichTextNodeContent = memo(function RichTextNodeContent({
  x,
  y,
  width,
  height,
  layoutResult,
}: RichTextNodeContentProps) {
  const textBounds = getRenderTagTextBounds(layoutResult)
  const contentOffsetY = textBounds
    ? height / 2 - (textBounds.top + textBounds.bottom) / 2
    : 0

  // NOTE: We deliberately do NOT call `group.cache()` here even though
  // Konva recommends it for complex sceneFuncs. The cache rasterises at
  // a fixed pixel ratio captured at cache time; any later zoom-in
  // upscales the bitmap and the text turns blurry. The only ways to
  // avoid that are (a) re-cache on every zoom (expensive), or (b) cache
  // at a high enough pixelRatio to cover all zoom levels — which at
  // 5000 nodes × retina × ~3× zoom headroom would be ~1 GB of canvas
  // memory. Keeping `drawLayout` live trades CPU per redraw for crisp
  // text at every zoom level. Other Konva tips (perfectDrawEnabled,
  // layer count, listening, render-tag layout cache, conditional
  // reconcile) carry the perf load instead.

  if (width <= 0 || layoutResult.height <= 0) return null

  return (
    <Group x={x} y={y + contentOffsetY} listening={false}>
      <Shape
        width={width}
        height={layoutResult.height}
        listening={false}
        sceneFunc={(context) => {
          const ctx = context._context
          ctx.save()
          drawLayout({
            layout: layoutResult,
            ctx,
            width,
            pixelRatio: 1,
          })
          ctx.restore()
        }}
      />
    </Group>
  )
})

type RichTextNodeGroupLabelProps = {
  x: number
  y: number
  width: number
  layoutResult: LayoutResult
}

const RichTextNodeGroupLabel = memo(function RichTextNodeGroupLabel({
  x,
  y,
  width,
  layoutResult,
}: RichTextNodeGroupLabelProps) {
  // No `.cache()` — see explanation on RichTextNodeContent above.

  if (width <= 0 || layoutResult.height <= 0) return null

  return (
    <Group x={x} y={y} listening={false}>
      <Shape
        width={width}
        height={layoutResult.height}
        listening={false}
        sceneFunc={(context) => {
          const ctx = context._context
          ctx.save()
          drawLayout({
            layout: layoutResult,
            ctx,
            width,
            pixelRatio: 1,
          })
          ctx.restore()
        }}
      />
    </Group>
  )
})

export const RichTextNode = memo(function RichTextNode({
  nodeId,
  onDragEnd,
  readOnly = false,
}: RichTextNodeProps) {
  const node = useCanvasNode(nodeId)
  const editingNodeId = useCanvasEditingNodeId()
  const selectedNodeIds = useSelectedNodeIds()
  const { startEditing, selectNode, moveNode } = useCanvasActions()
  const { snapFrame } = useCanvasHelperLines()
  const {
    enabled: traceEnabled,
    trace,
    setHoveredNodeId,
    togglePinnedNodeId,
  } = useCanvasTrace()
  const { resolvedTheme } = useTheme()
  const isSelected = selectedNodeIds.includes(nodeId)

  const themeFill = useMemo(
    () =>
      resolveCanvasThemeColor({
        fallback: CANVAS_SURFACE_FALLBACKS[resolvedTheme],
        variableName: CANVAS_NODE_SURFACE_VARIABLE,
      }),
    [resolvedTheme],
  )
  const themeSurfaceStroke = CANVAS_NODE_BORDER_FALLBACKS[resolvedTheme]

  // Per-node style overrides from typeSpecificData (shape, border, background)
  const fill = node?.styleOverrides?.backgroundColor || themeFill
  const surfaceStroke = node?.styleOverrides?.borderColor || themeSurfaceStroke

  const shapeDefinition = node ? getCanvasNodeShapeDefinition(node) : null

  const handleStartEditing = useCallback(
    (event?: KonvaEventObject<MouseEvent | TouchEvent>) => {
      if (readOnly) return
      if (event) {
        event.cancelBubble = true
      }
      startEditing(nodeId)
    },
    [nodeId, readOnly, startEditing],
  )

  if (!node || !shapeDefinition || editingNodeId === node.id) return null

  const isGroup = node.kind === 'group'
  // Group children are positioned by ELK (rectpacking / layered / ...).
  // Manual drag inside a group is deferred to a future per-child override
  // layer; today only top-level nodes are drag-positionable.
  const canDragNode = !readOnly && !node.parentGroupId

  const selectThisNode = (event: KonvaEventObject<MouseEvent | TouchEvent>) => {
    if (readOnly) return

    if ('detail' in event.evt && event.evt.detail >= 2) {
      handleStartEditing(event)
      return
    }

    selectNode(node.id)
  }

  const handleDragMove = (event: KonvaEventObject<DragEvent>) => {
    if (readOnly) return
    const target = event.target
    const snappedPosition = snapFrame(
      {
        id: node.id,
        x: target.x(),
        y: target.y(),
        width: node.width,
        height: node.height,
      },
      {
        excludeNodeIds: [node.id],
      },
    )

    target.position(snappedPosition)
    moveNode({
      id: node.id,
      x: snappedPosition.x,
      y: snappedPosition.y,
    })
  }

  const handleDragEnd = (event: KonvaEventObject<DragEvent>) => {
    if (readOnly) return
    handleDragMove(event)
    onDragEnd?.()
  }

  const isTraceInteractive = readOnly && traceEnabled && !isGroup
  const traceHighlight: NodeHighlightState =
    !isGroup && trace
      ? trace.focusNodeId === node.id
        ? 'focus'
        : trace.hasConnectedEdges && trace.activeNodeIds.has(node.id)
          ? 'peer'
          : 'none'
      : 'none'
  const isTraceDimmed = Boolean(
    !isGroup && trace?.hasConnectedEdges && !trace.activeNodeIds.has(node.id),
  )

  const handleTraceClick = (event: KonvaEventObject<MouseEvent | TouchEvent>) => {
    if (!isTraceInteractive) return
    event.cancelBubble = true
    togglePinnedNodeId(node.id)
  }

  const handleTraceMouseEnter = (event: KonvaEventObject<MouseEvent>) => {
    if (!isTraceInteractive) return
    setHoveredNodeId(node.id)
    const container = event.target.getStage()?.container()
    if (container) container.style.cursor = 'pointer'
  }

  const handleTraceMouseLeave = (event: KonvaEventObject<MouseEvent>) => {
    if (!isTraceInteractive) return
    setHoveredNodeId(null)
    const container = event.target.getStage()?.container()
    if (container) container.style.cursor = ''
  }

  const groupAccent = node.styleOverrides?.borderColor || CANVAS_SELECT_COLOR
  const surfaceFill = isGroup
    ? hexWithAlpha(groupAccent, resolvedTheme === 'dark' ? 0.065 : 0.045)
    : fill
  const resolvedStroke = isGroup
    ? hexWithAlpha(groupAccent, resolvedTheme === 'dark' ? 0.58 : 0.48)
    : surfaceStroke

  return (
    <Group
      x={node.x}
      y={node.y}
      opacity={isTraceDimmed ? 0.42 : 1}
      draggable={canDragNode}
      onClick={isTraceInteractive ? handleTraceClick : selectThisNode}
      onTap={isTraceInteractive ? handleTraceClick : selectThisNode}
      onMouseDown={selectThisNode}
      onMouseEnter={isTraceInteractive ? handleTraceMouseEnter : undefined}
      onMouseLeave={isTraceInteractive ? handleTraceMouseLeave : undefined}
      onDblClick={handleStartEditing}
      onDblTap={handleStartEditing}
      onDragMove={handleDragMove}
      onDragEnd={handleDragEnd}
    >
      <RichTextNodeSurface
        width={node.width}
        height={node.height}
        fill={surfaceFill}
        stroke={resolvedStroke}
        dash={isGroup ? [7, 4] : undefined}
        cornerRadius={shapeDefinition.cornerRadius}
        shapeKey={node.styleOverrides?.shapeKey}
        presentation={node.styleOverrides?.presentation}
        statusTone={node.styleOverrides?.statusTone}
        highlight={traceHighlight}
        groupVariant={isGroup ? node.styleOverrides?.groupVariant : undefined}
        groupTitle={isGroup ? node.styleOverrides?.groupTitle : undefined}
        groupCategory={isGroup ? node.styleOverrides?.groupCategory : undefined}
        groupSubtitle={isGroup ? node.styleOverrides?.groupSubtitle : undefined}
        theme={resolvedTheme}
      />
      {(isSelected ||
        (traceHighlight === 'focus' &&
          node.styleOverrides?.presentation !== 'icon-first' &&
          node.styleOverrides?.presentation !== 'subnet-bar')) && (
        <Rect
          width={node.width}
          height={node.height}
          cornerRadius={shapeDefinition.cornerRadius}
          stroke={CANVAS_SELECT_COLOR}
          strokeWidth={1.5}
          strokeScaleEnabled={false}
          perfectDrawEnabled={false}
          listening={false}
        />
      )}
    </Group>
  )
})

export const RichTextNodeControls = memo(function RichTextNodeControls({
  nodeId,
}: RichTextNodeProps) {
  const node = useCanvasNode(nodeId)
  const editingNodeId = useCanvasEditingNodeId()
  const selectedNodeId = useSelectedNodeId()
  const selectedNodeIds = useSelectedNodeIds()
  const { startEditing, updateNodeFrame } = useCanvasActions()
  const isSelected = selectedNodeIds.includes(nodeId)
  const isSingleSelected = isSelected && selectedNodeId === nodeId
  const shapeDefinition = node ? getCanvasNodeShapeDefinition(node) : null

  const handleResizeEnd = useCallback(
    ({ x, y, width, height }: NodeResizeFrame) => {
      if (!node) return

      updateNodeFrame({
        id: node.id,
        x,
        y,
        width,
        height,
      })
    },
    [node, updateNodeFrame],
  )

  const handleDoubleClick = useCallback(
    (event: KonvaEventObject<MouseEvent | TouchEvent>) => {
      if (!node) return
      event.cancelBubble = true
      startEditing(node.id)
    },
    [node, startEditing],
  )

  const { nodeRef, transformerRef, handleTransformEnd, transformerProps } =
    useNodeResizeTransformer({
      isEnabled: Boolean(node && shapeDefinition && isSingleSelected),
      frame: {
        x: node?.x ?? 0,
        y: node?.y ?? 0,
        width: node?.width ?? 0,
        height: node?.height ?? 0,
      },
      minSize: shapeDefinition?.minSize ?? {
        width: 0,
        height: 0,
      },
      onResizeEnd: handleResizeEnd,
    })

  if (
    !node ||
    !shapeDefinition ||
    !isSingleSelected ||
    editingNodeId === node.id
  ) {
    return null
  }

  return (
    <>
      <Group
        ref={nodeRef}
        x={node.x}
        y={node.y}
        onDblClick={handleDoubleClick}
        onDblTap={handleDoubleClick}
        onTransformEnd={handleTransformEnd}
      >
        <Rect width={node.width} height={node.height} listening={false} />
      </Group>
      <Transformer
        ref={transformerRef}
        onDblClick={handleDoubleClick}
        onDblTap={handleDoubleClick}
        {...transformerProps}
      />
    </>
  )
})

export const RichTextNodeText = memo(function RichTextNodeText({
  nodeId,
}: RichTextNodeProps) {
  const node = useCanvasNode(nodeId)
  const editingNodeId = useCanvasEditingNodeId()
  const showResolved = useShowResolvedReferences()
  const { trace } = useCanvasTrace()
  const { resolvedTheme } = useTheme()

  const presentation = node?.styleOverrides?.presentation
  const isNativeGroupHeader = Boolean(
    node?.kind === 'group' && node.styleOverrides?.groupTitle,
  )
  const isSubnetBar = presentation === 'subnet-bar'
  const textBoxWidth =
    node && isSubnetBar
      ? Math.max(60, node.width - SUBNET_BAR_TEXT_OFFSET_X - 8)
      : (node?.width ?? 0)

  const layoutResult = useMemo(() => {
    if (!node || isNativeGroupHeader) return null
    const target = isSubnetBar ? { ...node, width: textBoxWidth } : node
    return getRenderTagLayout(target, showResolved, resolvedTheme)
  }, [
    node,
    isNativeGroupHeader,
    isSubnetBar,
    textBoxWidth,
    showResolved,
    resolvedTheme,
  ])

  if (
    !node ||
    isNativeGroupHeader ||
    !layoutResult ||
    editingNodeId === node.id
  ) {
    return null
  }

  const isTraceDimmed = Boolean(
    node.kind !== 'group' &&
      trace?.hasConnectedEdges &&
      !trace.activeNodeIds.has(node.id),
  )

  // Groups render label top-aligned; regular nodes center vertically
  if (node.kind === 'group') {
    if (!node.html) return null

    return (
      <RichTextNodeGroupLabel
        x={node.x}
        y={node.y}
        width={node.width}
        layoutResult={layoutResult}
      />
    )
  }

  if (presentation === 'icon-first') {
    return (
      <Group opacity={isTraceDimmed ? 0.35 : 1} listening={false}>
        <RichTextNodeContent
          x={node.x}
          y={node.y + ICON_FIRST_TEXT_OFFSET_Y}
          width={node.width}
          height={Math.max(24, node.height - ICON_FIRST_TEXT_OFFSET_Y)}
          layoutResult={layoutResult}
        />
      </Group>
    )
  }

  if (isSubnetBar) {
    return (
      <Group opacity={isTraceDimmed ? 0.35 : 1} listening={false}>
        <RichTextNodeContent
          x={node.x + SUBNET_BAR_TEXT_OFFSET_X}
          y={node.y}
          width={textBoxWidth}
          height={node.height}
          layoutResult={layoutResult}
        />
      </Group>
    )
  }

  const topInset = getShapeTopContentInset(
    node.styleOverrides?.shapeKey,
    node.height,
  )

  return (
    <Group opacity={isTraceDimmed ? 0.42 : 1} listening={false}>
      <RichTextNodeContent
        x={node.x}
        y={node.y + topInset}
        width={node.width}
        height={Math.max(24, node.height - topInset)}
        layoutResult={layoutResult}
      />
    </Group>
  )
})
