/**
 * Multi-pass Canvas 2D architectural symbol & zone renderers following the
 * COSMOS Swiss-Grid + Icon-First design language (achromatic surfaces, crisp
 * 2-3px technical corners, single Telekom Magenta brand anchor on tenant root,
 * status dots only for live runtime state).
 */

import type { ResolvedTheme } from '@/features/theme/constants'
import type {
  CanvasGroupVariant,
  CanvasNodeStatusTone,
} from './model/types'

export const ICON_FIRST_SYMBOL_SIZE = 48
export const ICON_FIRST_TOP_PADDING = 4
export const ICON_FIRST_TEXT_OFFSET_Y = 54
export const SUBNET_BAR_TEXT_OFFSET_X = 36

type Palette = {
  surface: string
  surfaceElevated: string
  surfaceRecessed: string
  faceTop: string
  faceSide: string
  stroke: string
  strokeStrong: string
  strokeSubtle: string
  glyph: string
  glyphMuted: string
  text: string
  textMuted: string
  brand: string
  canvasBg: string
  status: Record<CanvasNodeStatusTone, string>
}

const PALETTES: Record<ResolvedTheme, Palette> = {
  dark: {
    surface: '#171717',
    surfaceElevated: '#1f1f1f',
    surfaceRecessed: '#101010',
    faceTop: '#292929',
    faceSide: '#1e1e1e',
    stroke: '#525252',
    strokeStrong: '#6e6e6e',
    strokeSubtle: '#323232',
    glyph: '#e5e5e5',
    glyphMuted: '#9e9e9e',
    text: '#f5f5f5',
    textMuted: '#8e8e8e',
    brand: '#e20074',
    canvasBg: '#121212',
    status: {
      running: '#81c784',
      warning: '#ffb74d',
      error: '#ff6b6b',
      stopped: '#757575',
    },
  },
  light: {
    surface: '#ffffff',
    surfaceElevated: '#f5f5f5',
    surfaceRecessed: '#f3f3f3',
    faceTop: '#e5e5e5',
    faceSide: '#d4d4d4',
    stroke: '#737373',
    strokeStrong: '#404040',
    strokeSubtle: '#d4d4d4',
    glyph: '#262626',
    glyphMuted: '#525252',
    text: '#111111',
    textMuted: '#666666',
    brand: '#e20074',
    canvasBg: '#ffffff',
    status: {
      running: '#2e7d32',
      warning: '#a64b00',
      error: '#d32f2f',
      stopped: '#757575',
    },
  },
}

function drawRoundedRectPath(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  w: number,
  h: number,
  r: number,
) {
  const radius = Math.min(r, w / 2, h / 2)
  ctx.beginPath()
  ctx.moveTo(x + radius, y)
  ctx.arcTo(x + w, y, x + w, y + h, radius)
  ctx.arcTo(x + w, y + h, x, y + h, radius)
  ctx.arcTo(x, y + h, x, y, radius)
  ctx.arcTo(x, y, x + w, y, radius)
  ctx.closePath()
}

function drawPolygonPath(
  ctx: CanvasRenderingContext2D,
  points: ReadonlyArray<readonly [number, number]>,
) {
  ctx.beginPath()
  points.forEach(([px, py], i) => {
    if (i === 0) ctx.moveTo(px, py)
    else ctx.lineTo(px, py)
  })
  ctx.closePath()
}

function drawStatusDot(
  ctx: CanvasRenderingContext2D,
  cx: number,
  cy: number,
  tone: CanvasNodeStatusTone,
  p: Palette,
) {
  ctx.save()
  ctx.beginPath()
  ctx.arc(cx, cy, 4, 0, Math.PI * 2)
  ctx.fillStyle = p.status[tone]
  ctx.fill()
  ctx.lineWidth = 1.5
  ctx.strokeStyle = p.canvasBg
  ctx.stroke()
  ctx.restore()
}

// ---------------------------------------------------------------------------
// 48×48 Multi-pass Architectural Symbols (Icon-First Nodes)
// ---------------------------------------------------------------------------

/** Draws an iconic 48×48 architectural symbol scaled to `size` at `(ox, oy)`. */
export function drawIconFirstSymbol(
  ctx: CanvasRenderingContext2D,
  shapeKey: string | undefined,
  ox: number,
  oy: number,
  size: number,
  theme: ResolvedTheme,
  statusTone?: CanvasNodeStatusTone,
) {
  const p = PALETTES[theme]
  const scale = size / 48
  const key = (shapeKey || 'default').toLowerCase()

  ctx.save()
  ctx.translate(ox, oy)
  ctx.scale(scale, scale)
  ctx.lineJoin = 'round'
  ctx.lineCap = 'round'

  switch (key) {
    case 'server': {
      // 3D Isometric Server Node Cube + 2U Rack Blades
      drawPolygonPath(ctx, [
        [4, 12],
        [12, 4],
        [46, 4],
        [38, 12],
      ])
      ctx.fillStyle = p.faceTop
      ctx.fill()
      ctx.strokeStyle = p.strokeStrong
      ctx.lineWidth = 1.3
      ctx.stroke()

      drawPolygonPath(ctx, [
        [38, 12],
        [46, 4],
        [46, 38],
        [38, 46],
      ])
      ctx.fillStyle = p.faceSide
      ctx.fill()
      ctx.stroke()

      ctx.beginPath()
      ctx.rect(4, 12, 34, 34)
      ctx.fillStyle = p.surface
      ctx.fill()
      ctx.stroke()

      // 2U Rack Blades
      for (const bladeY of [18, 31]) {
        drawRoundedRectPath(ctx, 9, bladeY, 24, 8.5, 1)
        ctx.fillStyle = p.surfaceElevated
        ctx.fill()
        ctx.strokeStyle = p.glyphMuted
        ctx.lineWidth = 1.05
        ctx.stroke()

        // Status LED + vent slit
        ctx.beginPath()
        ctx.arc(13.5, bladeY + 4.25, 1.15, 0, Math.PI * 2)
        ctx.fillStyle = p.glyph
        ctx.fill()

        ctx.beginPath()
        ctx.moveTo(18, bladeY + 4.25)
        ctx.lineTo(29, bladeY + 4.25)
        ctx.strokeStyle = p.glyphMuted
        ctx.lineWidth = 1.1
        ctx.stroke()
      }
      if (statusTone) drawStatusDot(ctx, 45, 5, statusTone, p)
      break
    }

    case 'hexagon': {
      // Technical Hexagon + Classic UML Component Glyph
      drawPolygonPath(ctx, [
        [24, 2],
        [44, 13],
        [44, 35],
        [24, 46],
        [4, 35],
        [4, 13],
      ])
      ctx.fillStyle = p.surfaceElevated
      ctx.fill()
      ctx.strokeStyle = p.strokeStrong
      ctx.lineWidth = 1.4
      ctx.stroke()

      ctx.beginPath()
      ctx.rect(17, 16, 16, 16)
      ctx.fillStyle = p.surface
      ctx.fill()
      ctx.strokeStyle = p.glyph
      ctx.lineWidth = 1.3
      ctx.stroke()

      for (const tabY of [19, 25.5]) {
        ctx.beginPath()
        ctx.rect(13, tabY, 6, 3.5)
        ctx.fillStyle = p.surfaceElevated
        ctx.fill()
        ctx.strokeStyle = p.glyph
        ctx.lineWidth = 1.2
        ctx.stroke()
      }
      if (statusTone) drawStatusDot(ctx, 42, 11, statusTone, p)
      break
    }

    case 'cylinder':
    case 'database': {
      // True 3D Architectural Database Cylinder
      ctx.beginPath()
      ctx.moveTo(5, 10)
      ctx.lineTo(5, 38)
      ctx.ellipse(24, 38, 19, 6, 0, Math.PI, 0, true)
      ctx.lineTo(43, 10)
      ctx.closePath()
      ctx.fillStyle = p.surface
      ctx.fill()
      ctx.strokeStyle = p.strokeStrong
      ctx.lineWidth = 1.4
      ctx.stroke()

      // Mid subtle contour ring
      ctx.beginPath()
      ctx.ellipse(24, 24, 19, 6, 0, 0, Math.PI, false)
      ctx.strokeStyle = p.strokeSubtle
      ctx.lineWidth = 1
      ctx.stroke()

      // Lighter top lid ellipse
      ctx.beginPath()
      ctx.ellipse(24, 10, 19, 6, 0, 0, Math.PI * 2)
      ctx.fillStyle = p.faceTop
      ctx.fill()
      ctx.strokeStyle = p.strokeStrong
      ctx.lineWidth = 1.4
      ctx.stroke()
      if (statusTone) drawStatusDot(ctx, 42, 8, statusTone, p)
      break
    }

    case 'pill':
    case 'chamfer': {
      // Chamfered Octagonal CPU Microchip Symbol (Flavors / Specs / Hardware)
      drawPolygonPath(ctx, [
        [10, 2],
        [38, 2],
        [46, 10],
        [46, 38],
        [38, 46],
        [10, 46],
        [2, 38],
        [2, 10],
      ])
      ctx.fillStyle = p.surfaceElevated
      ctx.fill()
      ctx.strokeStyle = p.strokeStrong
      ctx.lineWidth = 1.4
      ctx.stroke()

      // CPU Die + Pins
      drawRoundedRectPath(ctx, 16, 16, 16, 16, 1.5)
      ctx.fillStyle = p.surface
      ctx.fill()
      ctx.strokeStyle = p.glyph
      ctx.lineWidth = 1.35
      ctx.stroke()

      drawRoundedRectPath(ctx, 20.5, 20.5, 7, 7, 0.8)
      ctx.fillStyle = p.faceTop
      ctx.fill()

      ctx.beginPath()
      for (const offset of [20, 28]) {
        ctx.moveTo(offset, 11.5)
        ctx.lineTo(offset, 16)
        ctx.moveTo(offset, 32)
        ctx.lineTo(offset, 36.5)
        ctx.moveTo(11.5, offset)
        ctx.lineTo(16, offset)
        ctx.moveTo(32, offset)
        ctx.lineTo(36.5, offset)
      }
      ctx.strokeStyle = p.glyph
      ctx.lineWidth = 1.3
      ctx.stroke()
      break
    }

    case 'diamond': {
      // Load Balancer / Router Diamond + Split-Route Arrows
      drawPolygonPath(ctx, [
        [24, 2],
        [46, 24],
        [24, 46],
        [2, 24],
      ])
      ctx.fillStyle = p.surfaceElevated
      ctx.fill()
      ctx.strokeStyle = p.strokeStrong
      ctx.lineWidth = 1.4
      ctx.stroke()

      ctx.beginPath()
      ctx.moveTo(13, 24)
      ctx.lineTo(23, 24)
      ctx.lineTo(31, 16)
      ctx.moveTo(23, 24)
      ctx.lineTo(31, 32)
      ctx.strokeStyle = p.glyph
      ctx.lineWidth = 1.5
      ctx.stroke()

      for (const [cx, cy] of [
        [32, 16],
        [32, 32],
      ] as const) {
        ctx.beginPath()
        ctx.arc(cx, cy, 2.2, 0, Math.PI * 2)
        ctx.fillStyle = p.glyph
        ctx.fill()
      }
      if (statusTone) drawStatusDot(ctx, 41, 13, statusTone, p)
      break
    }

    case 'shield': {
      // Security Group / Firewall Shield + Padlock
      ctx.beginPath()
      ctx.moveTo(24, 2)
      ctx.lineTo(42, 9)
      ctx.lineTo(42, 24)
      ctx.quadraticCurveTo(42, 38, 24, 46)
      ctx.quadraticCurveTo(6, 38, 6, 24)
      ctx.lineTo(6, 9)
      ctx.closePath()
      ctx.fillStyle = p.surfaceElevated
      ctx.fill()
      ctx.strokeStyle = p.strokeStrong
      ctx.lineWidth = 1.4
      ctx.stroke()

      drawRoundedRectPath(ctx, 17, 22, 14, 10, 1.5)
      ctx.fillStyle = p.surface
      ctx.fill()
      ctx.strokeStyle = p.glyph
      ctx.lineWidth = 1.35
      ctx.stroke()

      ctx.beginPath()
      ctx.moveTo(20, 22)
      ctx.lineTo(20, 18.5)
      ctx.arc(24, 18.5, 4, Math.PI, 0, false)
      ctx.lineTo(28, 22)
      ctx.strokeStyle = p.glyph
      ctx.lineWidth = 1.35
      ctx.stroke()
      break
    }

    case 'stack': {
      // 3-Layer Stacked Cube (COSMOS [data-stacked] style, proper painter order)
      const layers: Array<[number, number, string, string]> = [
        [13, 4, p.surfaceRecessed, p.strokeSubtle],
        [8.5, 8.5, p.surface, p.stroke],
        [4, 13, p.surfaceElevated, p.strokeStrong],
      ]
      for (const [lx, ly, fill, stroke] of layers) {
        drawRoundedRectPath(ctx, lx, ly, 31, 31, 2.5)
        ctx.fillStyle = fill
        ctx.fill()
        ctx.strokeStyle = stroke
        ctx.lineWidth = 1.3
        ctx.stroke()
      }
      ctx.beginPath()
      ctx.moveTo(10, 24)
      ctx.lineTo(29, 24)
      ctx.moveTo(10, 31)
      ctx.lineTo(24, 31)
      ctx.strokeStyle = p.glyphMuted
      ctx.lineWidth = 1.35
      ctx.stroke()
      break
    }

    case 'cloud': {
      // Smooth Architectural Cloud
      ctx.beginPath()
      ctx.moveTo(11, 38)
      ctx.lineTo(38, 38)
      ctx.quadraticCurveTo(46, 38, 46, 30)
      ctx.quadraticCurveTo(46, 22, 39, 21)
      ctx.quadraticCurveTo(37, 10, 27, 10)
      ctx.quadraticCurveTo(20, 10, 17, 15)
      ctx.quadraticCurveTo(11, 13, 8, 19)
      ctx.quadraticCurveTo(2, 21, 2, 29)
      ctx.quadraticCurveTo(2, 38, 11, 38)
      ctx.closePath()
      ctx.fillStyle = p.surfaceElevated
      ctx.fill()
      ctx.strokeStyle = p.strokeStrong
      ctx.lineWidth = 1.4
      ctx.stroke()
      break
    }

    case 'queue': {
      // Horizontal Pipe Cylinder with Shaded Cap
      ctx.beginPath()
      ctx.moveTo(9, 10)
      ctx.lineTo(39, 10)
      ctx.ellipse(39, 24, 6, 14, 0, -Math.PI / 2, Math.PI / 2, false)
      ctx.lineTo(9, 38)
      ctx.ellipse(9, 24, 6, 14, 0, Math.PI / 2, (3 * Math.PI) / 2, false)
      ctx.closePath()
      ctx.fillStyle = p.surface
      ctx.fill()
      ctx.strokeStyle = p.strokeStrong
      ctx.lineWidth = 1.4
      ctx.stroke()

      ctx.beginPath()
      ctx.ellipse(39, 24, 6, 14, 0, 0, Math.PI * 2)
      ctx.fillStyle = p.faceTop
      ctx.fill()
      ctx.strokeStyle = p.strokeStrong
      ctx.lineWidth = 1.4
      ctx.stroke()
      break
    }

    case 'document': {
      // Clean Dog-Eared Architectural Spec / Template Document
      drawPolygonPath(ctx, [
        [7, 3],
        [31, 3],
        [41, 13],
        [41, 45],
        [7, 45],
      ])
      ctx.fillStyle = p.surfaceElevated
      ctx.fill()
      ctx.strokeStyle = p.strokeStrong
      ctx.lineWidth = 1.35
      ctx.stroke()

      drawPolygonPath(ctx, [
        [31, 3],
        [31, 13],
        [41, 13],
      ])
      ctx.fillStyle = p.faceTop
      ctx.fill()
      ctx.strokeStyle = p.strokeStrong
      ctx.lineWidth = 1.2
      ctx.stroke()

      ctx.beginPath()
      ctx.moveTo(13, 22)
      ctx.lineTo(35, 22)
      ctx.moveTo(13, 29)
      ctx.lineTo(31, 29)
      ctx.moveTo(13, 36)
      ctx.lineTo(27, 36)
      ctx.strokeStyle = p.glyphMuted
      ctx.lineWidth = 1.3
      ctx.stroke()
      break
    }

    case 'folder': {
      // Clean Tabbed Folder (Application / Package)
      ctx.beginPath()
      ctx.moveTo(4, 14)
      ctx.lineTo(4, 9)
      ctx.quadraticCurveTo(4, 6, 7, 6)
      ctx.lineTo(19, 6)
      ctx.lineTo(23, 12)
      ctx.lineTo(42, 12)
      ctx.quadraticCurveTo(44, 12, 44, 14)
      ctx.lineTo(44, 41)
      ctx.quadraticCurveTo(44, 43, 42, 43)
      ctx.lineTo(6, 43)
      ctx.quadraticCurveTo(4, 43, 4, 41)
      ctx.closePath()
      ctx.fillStyle = p.surfaceElevated
      ctx.fill()
      ctx.strokeStyle = p.strokeStrong
      ctx.lineWidth = 1.35
      ctx.stroke()

      // App grid inside
      ctx.strokeStyle = p.glyph
      ctx.lineWidth = 1.25
      for (const [gx, gy] of [
        [17, 21],
        [25, 21],
        [17, 29],
        [25, 29],
      ] as const) {
        drawRoundedRectPath(ctx, gx, gy, 5.5, 5.5, 1)
        ctx.stroke()
      }
      break
    }

    case 'gateway': {
      // Clean Directional Chevron Banner
      drawPolygonPath(ctx, [
        [4, 8],
        [34, 8],
        [45, 24],
        [34, 40],
        [4, 40],
        [12, 24],
      ])
      ctx.fillStyle = p.surfaceElevated
      ctx.fill()
      ctx.strokeStyle = p.strokeStrong
      ctx.lineWidth = 1.4
      ctx.stroke()

      ctx.beginPath()
      ctx.moveTo(18, 24)
      ctx.lineTo(31, 24)
      ctx.moveTo(27, 19)
      ctx.lineTo(32, 24)
      ctx.lineTo(27, 29)
      ctx.strokeStyle = p.glyph
      ctx.lineWidth = 1.45
      ctx.stroke()
      break
    }

    case 'person': {
      // Clean Neutral Actor Badge
      ctx.beginPath()
      ctx.arc(24, 24, 21, 0, Math.PI * 2)
      ctx.fillStyle = p.surfaceElevated
      ctx.fill()
      ctx.strokeStyle = p.strokeStrong
      ctx.lineWidth = 1.4
      ctx.stroke()

      ctx.beginPath()
      ctx.arc(24, 18, 6, 0, Math.PI * 2)
      ctx.strokeStyle = p.glyph
      ctx.lineWidth = 1.4
      ctx.stroke()

      ctx.beginPath()
      ctx.arc(24, 38, 11, Math.PI * 1.15, Math.PI * 1.85, false)
      ctx.stroke()
      break
    }

    case 'network': {
      // Clean Network Topology Icon Box (solid inner glyph, dashed outer frame)
      drawRoundedRectPath(ctx, 4, 4, 40, 40, 4)
      ctx.fillStyle = p.surfaceElevated
      ctx.fill()
      ctx.save()
      ctx.setLineDash([4, 3])
      ctx.strokeStyle = p.strokeStrong
      ctx.lineWidth = 1.35
      ctx.stroke()
      ctx.restore()

      ctx.strokeStyle = p.glyph
      ctx.lineWidth = 1.35
      drawRoundedRectPath(ctx, 19, 12, 10, 6.5, 1)
      ctx.stroke()
      drawRoundedRectPath(ctx, 11, 29, 10, 6.5, 1)
      ctx.stroke()
      drawRoundedRectPath(ctx, 27, 29, 10, 6.5, 1)
      ctx.stroke()
      ctx.beginPath()
      ctx.moveTo(24, 18.5)
      ctx.lineTo(24, 24)
      ctx.moveTo(16, 29)
      ctx.lineTo(16, 24)
      ctx.lineTo(32, 24)
      ctx.lineTo(32, 29)
      ctx.stroke()
      break
    }

    default: {
      // Clean Architectural Component Square
      drawRoundedRectPath(ctx, 4, 4, 40, 40, 4)
      ctx.fillStyle = p.surfaceElevated
      ctx.fill()
      ctx.strokeStyle = p.strokeStrong
      ctx.lineWidth = 1.35
      ctx.stroke()

      drawRoundedRectPath(ctx, 14, 14, 20, 20, 2)
      ctx.strokeStyle = p.glyph
      ctx.lineWidth = 1.35
      ctx.stroke()

      ctx.beginPath()
      ctx.arc(24, 24, 3, 0, Math.PI * 2)
      ctx.fillStyle = p.glyph
      ctx.fill()
      if (statusTone) drawStatusDot(ctx, 42, 6, statusTone, p)
      break
    }
  }

  ctx.restore()
}

// ---------------------------------------------------------------------------
// Flat Technical Subnet Bar (Mix 1 × 3)
// ---------------------------------------------------------------------------

export function drawSubnetBarSurface(
  ctx: CanvasRenderingContext2D,
  w: number,
  h: number,
  theme: ResolvedTheme,
) {
  const p = PALETTES[theme]
  ctx.save()
  ctx.lineJoin = 'round'
  ctx.lineCap = 'round'

  // Crisp 2px flat bar
  drawRoundedRectPath(ctx, 0.5, 0.5, w - 1, h - 1, 2)
  ctx.fillStyle = p.surfaceElevated
  ctx.fill()
  ctx.strokeStyle = p.strokeSubtle
  ctx.lineWidth = 1
  ctx.stroke()

  // 3px vertical left bus line (monochrome neutral)
  ctx.fillStyle = p.strokeStrong
  ctx.fillRect(0.5, 0.5, 3, h - 1)

  // Clean 16x16 Subnet topology icon on left (NO broken dashed corners!)
  const iy = Math.round((h - 15) / 2)
  ctx.save()
  ctx.translate(12, iy)
  ctx.strokeStyle = p.glyphMuted
  ctx.lineWidth = 1.3
  drawRoundedRectPath(ctx, 5, 1, 5, 3.5, 0.8)
  ctx.stroke()
  drawRoundedRectPath(ctx, 0.5, 10.5, 5, 3.5, 0.8)
  ctx.stroke()
  drawRoundedRectPath(ctx, 9.5, 10.5, 5, 3.5, 0.8)
  ctx.stroke()
  ctx.beginPath()
  ctx.moveTo(7.5, 4.5)
  ctx.lineTo(7.5, 7.5)
  ctx.moveTo(3, 10.5)
  ctx.lineTo(3, 7.5)
  ctx.lineTo(12, 7.5)
  ctx.lineTo(12, 10.5)
  ctx.stroke()
  ctx.restore()

  ctx.restore()
}

// ---------------------------------------------------------------------------
// Konva-Native Swiss-Grid Architectural Group Containers (Mix 1 × 3)
// ---------------------------------------------------------------------------

export function drawArchitecturalGroupSurface(
  ctx: CanvasRenderingContext2D,
  w: number,
  h: number,
  theme: ResolvedTheme,
  variant: CanvasGroupVariant,
  title: string,
  category?: string,
) {
  const p = PALETTES[theme]
  const fontFamily = "'TeleNeo', 'Manrope', Inter, system-ui, sans-serif"
  const cleanTitle = title.trim()
  const cleanCategory =
    category?.trim() &&
    category.trim().toLowerCase() !== cleanTitle.toLowerCase()
      ? category.trim()
      : ''

  ctx.save()
  ctx.lineJoin = 'round'
  ctx.lineCap = 'round'
  ctx.textBaseline = 'middle'

  if (variant === 'tenant') {
    // Root BusinessGroup / Tenant: crisp 3px corners, single Telekom Magenta 3x16 anchor, 1px header hairline
    const headerH = 38
    drawRoundedRectPath(ctx, 0.6, 0.6, w - 1.2, h - 1.2, 3)
    ctx.fillStyle = theme === 'dark' ? '#141414' : '#fafafa'
    ctx.fill()
    ctx.strokeStyle = p.strokeSubtle
    ctx.lineWidth = 1.2
    ctx.stroke()

    // Header separator hairline
    ctx.beginPath()
    ctx.moveTo(1, headerH)
    ctx.lineTo(w - 1, headerH)
    ctx.strokeStyle = theme === 'dark' ? '#282828' : '#e5e5e5'
    ctx.lineWidth = 1
    ctx.stroke()

    // Single Telekom Magenta anchor bar
    ctx.fillStyle = p.brand
    ctx.fillRect(14, 11, 3, 16)

    // Title
    ctx.font = `700 13px ${fontFamily}`
    ctx.fillStyle = p.text
    ctx.textAlign = 'left'
    ctx.fillText(cleanTitle, 25, 19.5)
    const titleW = ctx.measureText(cleanTitle).width

    // Quiet category label right beside title
    if (cleanCategory && 25 + titleW + 12 < w - 16) {
      ctx.font = `500 11px ${fontFamily}`
      ctx.fillStyle = p.textMuted
      ctx.fillText(cleanCategory, 25 + titleW + 10, 19.5)
    }
  } else if (variant === 'package') {
    // Classic UML Package Tab for Applications / Modules
    const tabH = 20
    ctx.font = `700 10.5px ${fontFamily}`
    const measured = ctx.measureText(cleanTitle).width
    const tabW = Math.min(Math.max(measured + 28, 104), Math.max(104, w - 96))

    // Tab trapezoid
    ctx.beginPath()
    ctx.moveTo(0.6, tabH)
    ctx.lineTo(0.6, 2)
    ctx.lineTo(tabW - 8, 2)
    ctx.lineTo(tabW, tabH)
    ctx.closePath()
    ctx.fillStyle = theme === 'dark' ? '#212121' : '#efefef'
    ctx.fill()
    ctx.strokeStyle = p.strokeSubtle
    ctx.lineWidth = 1.1
    ctx.stroke()

    // Main body below tab
    drawRoundedRectPath(ctx, 0.6, tabH, w - 1.2, Math.max(20, h - tabH - 0.6), 2)
    ctx.fillStyle = theme === 'dark' ? '#121212' : '#ffffff'
    ctx.fill()
    ctx.strokeStyle = p.strokeSubtle
    ctx.lineWidth = 1.1
    ctx.stroke()

    // Title inside tab
    ctx.fillStyle = p.text
    ctx.textAlign = 'left'
    ctx.fillText(cleanTitle, 11, tabH / 2 + 1, tabW - 22)

    // Quiet uppercase category right-aligned above body
    if (cleanCategory && w - tabW > 64) {
      ctx.font = `600 9px ${fontFamily}`
      ctx.fillStyle = p.textMuted
      ctx.textAlign = 'right'
      ctx.fillText(cleanCategory.toUpperCase(), w - 10, tabH / 2 + 1)
    }
  } else if (variant === 'network') {
    // Recessed dashed VPC / Network Zone
    drawRoundedRectPath(ctx, 0.5, 0.5, w - 1, h - 1, 2)
    ctx.fillStyle = p.surfaceRecessed
    ctx.fill()
    ctx.save()
    ctx.setLineDash([4, 3])
    ctx.strokeStyle = p.stroke
    ctx.lineWidth = 1
    ctx.stroke()
    ctx.restore()

    // Tiny crisp VPC icon (11x11)
    ctx.save()
    ctx.translate(11, 11)
    ctx.strokeStyle = p.glyphMuted
    ctx.lineWidth = 1.2
    drawRoundedRectPath(ctx, 0.5, 0.5, 11, 11, 1.5)
    ctx.stroke()
    ctx.beginPath()
    ctx.moveTo(3.5, 6)
    ctx.lineTo(8.5, 6)
    ctx.moveTo(6, 3.5)
    ctx.lineTo(6, 8.5)
    ctx.stroke()
    ctx.restore()

    // Title
    ctx.font = `600 11px ${fontFamily}`
    ctx.fillStyle = p.text
    ctx.textAlign = 'left'
    const rightReserve = cleanCategory ? 52 : 14
    ctx.fillText(cleanTitle, 29, 17, Math.max(40, w - 29 - rightReserve))

    // Quiet right-aligned tag
    if (cleanCategory) {
      ctx.font = `600 9px ${fontFamily}`
      ctx.fillStyle = p.textMuted
      ctx.textAlign = 'right'
      ctx.fillText(cleanCategory.toUpperCase(), w - 10, 17)
    }
  } else {
    // Clean solid neutral architectural zone
    const headerH = 34
    drawRoundedRectPath(ctx, 0.6, 0.6, w - 1.2, h - 1.2, 2)
    ctx.fillStyle = p.surface
    ctx.fill()
    ctx.strokeStyle = p.strokeSubtle
    ctx.lineWidth = 1.1
    ctx.stroke()

    ctx.beginPath()
    ctx.moveTo(1, headerH)
    ctx.lineTo(w - 1, headerH)
    ctx.strokeStyle = theme === 'dark' ? '#262626' : '#ebebeb'
    ctx.lineWidth = 1
    ctx.stroke()

    ctx.font = `600 11.5px ${fontFamily}`
    ctx.fillStyle = p.text
    ctx.textAlign = 'left'
    ctx.fillText(cleanTitle, 12, 17.5, Math.max(40, w - 80))

    if (cleanCategory) {
      ctx.font = `600 9px ${fontFamily}`
      ctx.fillStyle = p.textMuted
      ctx.textAlign = 'right'
      ctx.fillText(cleanCategory.toUpperCase(), w - 12, 17.5)
    }
  }

  ctx.restore()
}
