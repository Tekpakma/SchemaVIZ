import { Shape } from 'react-konva'
import { memo, useMemo } from 'react'
import {
  useCanvasEdgeIds,
  useCanvasEdges,
  useCanvasFlowDirection,
  useCanvasLayoutOptions,
  useCanvasNodes,
} from '@/store/canvasStore'
import type {
  CanvasEdge,
  CanvasFlowDirection,
  CanvasNode,
  CanvasPoint,
  EdgeId,
} from '@/features/canvas/model/types'
import { createFallbackEdgeRoute } from '../layoutAdapters'
import {
  getParentNodeIdByNodeId,
  isRenderableCanvasEdge,
} from '../compoundGraph'
import { useCanvasTrace } from '../hooks/useCanvasTrace'
import { useTheme } from '@/features/theme/useTheme'
import {
  CANVAS_EDGE_COLOR_FALLBACK,
  CANVAS_EDGE_COLOR_VARIABLE,
  CANVAS_EDGE_LABEL_TEXT_FALLBACK,
  CANVAS_EDGE_LABEL_TEXT_VARIABLE,
  CANVAS_SELECT_COLOR,
  CANVAS_SURFACE_FALLBACKS,
  CANVAS_NODE_SURFACE_VARIABLE,
  resolveCanvasThemeColor,
} from '../themeColors'

function trimEndOfPolyline(
  points: Array<CanvasPoint>,
  trimPx: number,
): Array<CanvasPoint> {
  if (points.length < 2 || trimPx <= 0) return points
  const last = points.at(-1)!
  const prev = points.at(-2)!
  const dx = last.x - prev.x
  const dy = last.y - prev.y
  const segLen = Math.hypot(dx, dy)
  if (segLen <= trimPx + 1) return points
  const ratio = (segLen - trimPx) / segLen
  return [
    ...points.slice(0, -1),
    { x: prev.x + dx * ratio, y: prev.y + dy * ratio },
  ]
}

function drawRoundedPolyline(
  ctx: CanvasRenderingContext2D,
  points: Array<CanvasPoint>,
  radius = 2,
) {
  if (points.length < 2) return
  ctx.beginPath()
  ctx.moveTo(points[0]!.x, points[0]!.y)
  if (points.length === 2) {
    ctx.lineTo(points[1]!.x, points[1]!.y)
    ctx.stroke()
    return
  }
  for (let i = 1; i < points.length - 1; i++) {
    const prev = points[i - 1]!
    const curr = points[i]!
    const next = points[i + 1]!
    const len1 = Math.hypot(curr.x - prev.x, curr.y - prev.y)
    const len2 = Math.hypot(next.x - curr.x, next.y - curr.y)
    const r = Math.min(radius, len1 / 2, len2 / 2)
    if (r > 0.5) {
      ctx.arcTo(curr.x, curr.y, next.x, next.y, r)
    } else {
      ctx.lineTo(curr.x, curr.y)
    }
  }
  const last = points.at(-1)!
  ctx.lineTo(last.x, last.y)
  ctx.stroke()
}

function drawClassicArrowhead(
  ctx: CanvasRenderingContext2D,
  previous: CanvasPoint,
  end: CanvasPoint,
  size: number,
) {
  const angle = Math.atan2(end.y - previous.y, end.x - previous.x)
  const wingAngle = Math.PI / 6.8 // classic UML/Visio solid triangle

  ctx.beginPath()
  ctx.moveTo(end.x, end.y)
  ctx.lineTo(
    end.x - Math.cos(angle - wingAngle) * size,
    end.y - Math.sin(angle - wingAngle) * size,
  )
  ctx.lineTo(
    end.x - Math.cos(angle + wingAngle) * size,
    end.y - Math.sin(angle + wingAngle) * size,
  )
  ctx.closePath()
  ctx.fill()
}

const EDGE_ARROW_SIZE = 8
const EDGE_ARROW_ACTIVE_SIZE = 9
const EDGE_CORNER_RADIUS = 2.5
const EDGE_LABEL_FONT_SIZE = 10
const EDGE_LABEL_PADDING_X = 5
const EDGE_LABEL_PADDING_Y = 2

function resolveEdgeFontFamily(): string {
  if (
    typeof document !== 'undefined' &&
    typeof getComputedStyle !== 'undefined'
  ) {
    const resolved = getComputedStyle(document.documentElement)
      .getPropertyValue('--font-sans')
      .trim()
    if (resolved) return resolved
  }
  return "'TeleNeo', 'Manrope', ui-sans-serif, system-ui, sans-serif"
}

function getEdgeRoute(
  edge: CanvasEdge,
  nodes: Record<string, CanvasNode>,
  flowDirection: CanvasFlowDirection,
  layoutOptions: ReturnType<typeof useCanvasLayoutOptions>,
): Array<CanvasPoint> | null {
  if (edge.routePoints && edge.routePoints.length >= 2) {
    return edge.routePoints
  }

  return createFallbackEdgeRoute(edge, nodes, flowDirection, layoutOptions)
}

function getRouteMidpoint(points: Array<CanvasPoint>): CanvasPoint {
  if (points.length === 0) {
    return { x: 0, y: 0 }
  }

  if (points.length === 1) {
    return points[0]!
  }

  let totalLength = 0
  for (let i = 1; i < points.length; i++) {
    const dx = points[i]!.x - points[i - 1]!.x
    const dy = points[i]!.y - points[i - 1]!.y
    totalLength += Math.sqrt(dx * dx + dy * dy)
  }

  const halfLength = totalLength / 2
  let walked = 0

  for (let i = 1; i < points.length; i++) {
    const p0 = points[i - 1]!
    const p1 = points[i]!
    const dx = p1.x - p0.x
    const dy = p1.y - p0.y
    const segLen = Math.sqrt(dx * dx + dy * dy)

    if (walked + segLen >= halfLength) {
      const t = segLen === 0 ? 0 : (halfLength - walked) / segLen
      return {
        x: p0.x + dx * t,
        y: p0.y + dy * t,
      }
    }

    walked += segLen
  }

  return points.at(-1)!
}

/** Draws a label with a subtle framed pill at ELK's label point, or the route midpoint as fallback. */
function drawEdgeLabel(
  ctx: CanvasRenderingContext2D,
  label: string,
  points: Array<CanvasPoint>,
  color: string,
  pillFill: string,
  pillStroke: string,
  labelPoint?: CanvasPoint,
) {
  const { x: labelX, y: labelY } = labelPoint ?? getRouteMidpoint(points)

  const metrics = ctx.measureText(label)
  const pillW = metrics.width + EDGE_LABEL_PADDING_X * 2
  const pillH = EDGE_LABEL_FONT_SIZE + EDGE_LABEL_PADDING_Y * 2
  const pillR = 2

  // Background box
  ctx.fillStyle = pillFill
  ctx.strokeStyle = pillStroke
  ctx.lineWidth = 0.85
  ctx.beginPath()
  ctx.roundRect(labelX - pillW / 2, labelY - pillH / 2, pillW, pillH, pillR)
  ctx.fill()
  ctx.stroke()

  // Text
  ctx.fillStyle = color
  ctx.fillText(label, labelX, labelY + 0.5)
}

type PreparedEdgeRoute = {
  id: EdgeId
  points: Array<CanvasPoint>
  label?: string
  labelPoint?: CanvasPoint
}

function drawEdgeGroup(
  ctx: CanvasRenderingContext2D,
  routes: ReadonlyArray<PreparedEdgeRoute>,
  options: {
    strokeColor: string
    casingColor: string
    lineWidth: number
    arrowSize: number
    alpha: number
    drawCasing: boolean
  },
) {
  if (routes.length === 0) return

  ctx.save()
  ctx.lineJoin = 'miter'
  ctx.lineCap = 'butt'

  for (const edgeRoute of routes) {
    const { points } = edgeRoute
    if (points.length < 2) continue

    const end = points.at(-1)!
    const previous = points.at(-2)!
    const trimmed = trimEndOfPolyline(points, options.arrowSize * 0.72)

    // Subtle background break keeps crossings & container borders readable
    if (options.drawCasing) {
      ctx.globalAlpha = 1
      ctx.strokeStyle = options.casingColor
      ctx.lineWidth = options.lineWidth + 2.4
      drawRoundedPolyline(ctx, trimmed, EDGE_CORNER_RADIUS)
    }

    // Crisp classic orthogonal connector
    ctx.globalAlpha = options.alpha
    ctx.strokeStyle = options.strokeColor
    ctx.fillStyle = options.strokeColor
    ctx.lineWidth = options.lineWidth
    drawRoundedPolyline(ctx, trimmed, EDGE_CORNER_RADIUS)

    // Classic solid triangular arrowhead
    drawClassicArrowhead(ctx, previous, end, options.arrowSize)
  }

  ctx.restore()
}

export const CanvasEdges = memo(function CanvasEdges() {
  const nodes = useCanvasNodes()
  const edges = useCanvasEdges()
  const edgeIds = useCanvasEdgeIds()
  const flowDirection = useCanvasFlowDirection()
  const layoutOptions = useCanvasLayoutOptions()
  const { trace } = useCanvasTrace()
  const { resolvedTheme } = useTheme()

  const stroke = useMemo(
    () =>
      resolveCanvasThemeColor({
        fallback: CANVAS_EDGE_COLOR_FALLBACK[resolvedTheme],
        variableName: CANVAS_EDGE_COLOR_VARIABLE,
      }),
    [resolvedTheme],
  )

  const labelPillFill = useMemo(
    () =>
      resolveCanvasThemeColor({
        fallback: CANVAS_SURFACE_FALLBACKS[resolvedTheme],
        variableName: CANVAS_NODE_SURFACE_VARIABLE,
      }),
    [resolvedTheme],
  )

  const labelTextColor = useMemo(
    () =>
      resolveCanvasThemeColor({
        fallback: CANVAS_EDGE_LABEL_TEXT_FALLBACK[resolvedTheme],
        variableName: CANVAS_EDGE_LABEL_TEXT_VARIABLE,
      }),
    [resolvedTheme],
  )

  const edgeRoutes = useMemo<Array<PreparedEdgeRoute>>(() => {
    const parentNodeIdByNodeId = getParentNodeIdByNodeId(Object.values(nodes))

    return edgeIds.flatMap((edgeId) => {
      const edge = edges[edgeId]
      if (!edge) return []
      if (!isRenderableCanvasEdge(edge, parentNodeIdByNodeId)) return []

      const points = getEdgeRoute(edge, nodes, flowDirection, layoutOptions)
      if (!points) return []

      return [
        {
          id: edge.id,
          points,
          label: edge.label,
          labelPoint: edge.labelPoint,
        },
      ]
    })
  }, [edgeIds, edges, flowDirection, layoutOptions, nodes])

  if (edgeRoutes.length === 0) return null

  const hasActiveTrace = Boolean(trace?.hasConnectedEdges)
  const casingColor =
    resolvedTheme === 'dark'
      ? 'rgba(17, 17, 17, 0.72)'
      : 'rgba(255, 255, 255, 0.85)'
  const pillBorderColor =
    resolvedTheme === 'dark' ? '#404040' : '#b8b8b8'

  return (
    <Shape
      listening={false}
      sceneFunc={(context) => {
        const ctx = context._context
        ctx.save()

        if (hasActiveTrace && trace) {
          const dimmedRoutes: Array<PreparedEdgeRoute> = []
          const activeRoutes: Array<PreparedEdgeRoute> = []
          for (const route of edgeRoutes) {
            if (trace.activeEdgeIds.has(route.id)) {
              activeRoutes.push(route)
            } else {
              dimmedRoutes.push(route)
            }
          }

          drawEdgeGroup(ctx, dimmedRoutes, {
            strokeColor: stroke,
            casingColor,
            lineWidth: 1.25,
            arrowSize: EDGE_ARROW_SIZE * 0.88,
            alpha: 0.18,
            drawCasing: false,
          })

          drawEdgeGroup(ctx, activeRoutes, {
            strokeColor: CANVAS_SELECT_COLOR,
            casingColor,
            lineWidth: 2,
            arrowSize: EDGE_ARROW_ACTIVE_SIZE,
            alpha: 1,
            drawCasing: true,
          })
        } else {
          drawEdgeGroup(ctx, edgeRoutes, {
            strokeColor: stroke,
            casingColor,
            lineWidth: 1.4,
            arrowSize: EDGE_ARROW_SIZE,
            alpha: 0.95,
            drawCasing: true,
          })
        }

        // Draw labels in a top pass so they sit cleanly above all lines
        const fontFamily = resolveEdgeFontFamily()
        ctx.font = `500 ${EDGE_LABEL_FONT_SIZE}px ${fontFamily}`
        ctx.textBaseline = 'middle'
        ctx.textAlign = 'center'

        for (const edgeRoute of edgeRoutes) {
          if (!edgeRoute.label || edgeRoute.points.length < 2) continue
          const isDimmed =
            hasActiveTrace && trace && !trace.activeEdgeIds.has(edgeRoute.id)
          const isActive =
            hasActiveTrace && trace && trace.activeEdgeIds.has(edgeRoute.id)
          ctx.globalAlpha = isDimmed ? 0.2 : 1
          drawEdgeLabel(
            ctx,
            edgeRoute.label,
            edgeRoute.points,
            isActive ? CANVAS_SELECT_COLOR : labelTextColor,
            labelPillFill,
            isActive ? CANVAS_SELECT_COLOR : pillBorderColor,
            edgeRoute.labelPoint,
          )
        }

        ctx.restore()
      }}
    />
  )
})
