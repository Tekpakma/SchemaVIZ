/**
 * Classic, pixel-aligned 24×24 architectural vector icon renderer (ISC-licensed
 * Lucide icon geometry) + COSMOS Swiss-Grid zone containers for Konva Canvas 2D.
 *
 * Pure freestanding outline symbols with uniform 1.6px stroke — no nested
 * shape-inside-shape clutter, sharp at every zoom level, Dark & Light parity.
 */

import type { ResolvedTheme } from '@/features/theme/constants'
import type {
  CanvasGroupVariant,
  CanvasNodeStatusTone,
} from './model/types'

export const ICON_FIRST_SYMBOL_SIZE = 44
export const ICON_FIRST_TOP_PADDING = 4
export const ICON_FIRST_TEXT_OFFSET_Y = 51
export const COMPONENT_TILE_TEXT_OFFSET_X = 48
export const SUBNET_BAR_TEXT_OFFSET_X = 34

export type NodeHighlightState = 'none' | 'focus' | 'peer'

type SvgPrimitive =
  | readonly ['path', { readonly d: string }]
  | readonly [
      'rect',
      {
        readonly x: number
        readonly y: number
        readonly width: number
        readonly height: number
        readonly rx?: number
      },
    ]
  | readonly [
      'circle',
      { readonly cx: number; readonly cy: number; readonly r: number },
    ]
  | readonly [
      'ellipse',
      {
        readonly cx: number
        readonly cy: number
        readonly rx: number
        readonly ry: number
      },
    ]
  | readonly [
      'line',
      {
        readonly x1: number
        readonly y1: number
        readonly x2: number
        readonly y2: number
      },
    ]

// Classic 24×24 technical vector icons (Lucide v1.34.0, ISC license).
const CLASSIC_ICONS: Record<string, ReadonlyArray<SvgPrimitive>> = {
  // Classic 2U Server Rack (Lucide: server)
  server: [
    ['rect', { x: 2, y: 2, width: 20, height: 8, rx: 2 }],
    ['rect', { x: 2, y: 14, width: 20, height: 8, rx: 2 }],
    ['line', { x1: 6, y1: 6, x2: 6.01, y2: 6 }],
    ['line', { x1: 6, y1: 18, x2: 6.01, y2: 18 }],
  ],
  // Classic Service Gear (Lucide: settings)
  hexagon: [
    [
      'path',
      {
        d: 'M9.671 4.136a2.34 2.34 0 0 1 4.659 0 2.34 2.34 0 0 0 3.319 1.915 2.34 2.34 0 0 1 2.33 4.033 2.34 2.34 0 0 0 0 3.831 2.34 2.34 0 0 1-2.33 4.033 2.34 2.34 0 0 0-3.319 1.915 2.34 2.34 0 0 1-4.659 0 2.34 2.34 0 0 0-3.32-1.915 2.34 2.34 0 0 1-2.33-4.033 2.34 2.34 0 0 0 0-3.831A2.34 2.34 0 0 1 6.35 6.051a2.34 2.34 0 0 0 3.319-1.915',
      },
    ],
    ['circle', { cx: 12, cy: 12, r: 3 }],
  ],
  // Classic 3-Band Database Cylinder (Lucide: database)
  cylinder: [
    ['ellipse', { cx: 12, cy: 5, rx: 9, ry: 3 }],
    ['path', { d: 'M3 5V19A9 3 0 0 0 21 19V5' }],
    ['path', { d: 'M3 12A9 3 0 0 0 21 12' }],
  ],
  database: [
    ['ellipse', { cx: 12, cy: 5, rx: 9, ry: 3 }],
    ['path', { d: 'M3 5V19A9 3 0 0 0 21 19V5' }],
    ['path', { d: 'M3 12A9 3 0 0 0 21 12' }],
  ],
  // Classic CPU Microchip for Flavors / Hardware Specs (Lucide: cpu)
  pill: [
    ['path', { d: 'M12 20v2' }],
    ['path', { d: 'M12 2v2' }],
    ['path', { d: 'M17 20v2' }],
    ['path', { d: 'M17 2v2' }],
    ['path', { d: 'M2 12h2' }],
    ['path', { d: 'M2 17h2' }],
    ['path', { d: 'M2 7h2' }],
    ['path', { d: 'M20 12h2' }],
    ['path', { d: 'M20 17h2' }],
    ['path', { d: 'M20 7h2' }],
    ['path', { d: 'M7 20v2' }],
    ['path', { d: 'M7 2v2' }],
    ['rect', { x: 4, y: 4, width: 16, height: 16, rx: 2 }],
    ['rect', { x: 8, y: 8, width: 8, height: 8, rx: 1 }],
  ],
  chamfer: [
    ['path', { d: 'M10 16h.01' }],
    [
      'path',
      {
        d: 'M2.212 11.577a2 2 0 0 0-.212.896V18a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-5.527a2 2 0 0 0-.212-.896L18.55 5.11A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z',
      },
    ],
    ['path', { d: 'M21.946 12.013H2.054' }],
    ['path', { d: 'M6 16h.01' }],
  ],
  // Classic Traffic Distributor / Load Balancer (Lucide: split)
  diamond: [
    ['path', { d: 'M16 3h5v5' }],
    ['path', { d: 'M8 3H3v5' }],
    ['path', { d: 'M12 22v-8.3a4 4 0 0 0-1.172-2.872L3 3' }],
    ['path', { d: 'm15 9 6-6' }],
  ],
  // Classic Security Shield (Lucide: shield)
  shield: [
    [
      'path',
      {
        d: 'M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z',
      },
    ],
  ],
  // Classic 3-Layer Stack / Cluster (Lucide: layers)
  stack: [
    [
      'path',
      {
        d: 'M12.83 2.18a2 2 0 0 0-1.66 0L2.6 6.08a1 1 0 0 0 0 1.83l8.58 3.91a2 2 0 0 0 1.66 0l8.58-3.9a1 1 0 0 0 0-1.83z',
      },
    ],
    [
      'path',
      {
        d: 'M2 12a1 1 0 0 0 .58.91l8.6 3.91a2 2 0 0 0 1.65 0l8.58-3.9A1 1 0 0 0 22 12',
      },
    ],
    [
      'path',
      {
        d: 'M2 17a1 1 0 0 0 .58.91l8.6 3.91a2 2 0 0 0 1.65 0l8.58-3.9A1 1 0 0 0 22 17',
      },
    ],
  ],
  // Classic Cloud (Lucide: cloud)
  cloud: [
    ['path', { d: 'M17.5 19H9a7 7 0 1 1 6.71-9h1.79a4.5 4.5 0 1 1 0 9Z' }],
  ],
  // Classic Message Queue (Lucide: gallery-horizontal-end)
  queue: [
    ['path', { d: 'M2 7v10' }],
    ['path', { d: 'M6 5v14' }],
    ['rect', { x: 10, y: 3, width: 12, height: 18, rx: 2 }],
  ],
  // Classic Document / Template (Lucide: file-text)
  document: [
    [
      'path',
      {
        d: 'M6 22a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h8a2.4 2.4 0 0 1 1.704.706l3.588 3.588A2.4 2.4 0 0 1 20 8v12a2 2 0 0 1-2 2z',
      },
    ],
    ['path', { d: 'M14 2v5a1 1 0 0 0 1 1h5' }],
    ['path', { d: 'M10 9H8' }],
    ['path', { d: 'M16 13H8' }],
    ['path', { d: 'M16 17H8' }],
  ],
  // Classic Folder / Package (Lucide: folder)
  folder: [
    [
      'path',
      {
        d: 'M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.69-.9L9.6 3.9A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2Z',
      },
    ],
  ],
  // Classic Gateway / Router Switch (Lucide: arrow-right-left)
  gateway: [
    ['path', { d: 'm16 3 4 4-4 4' }],
    ['path', { d: 'M20 7H4' }],
    ['path', { d: 'm8 21-4-4 4-4' }],
    ['path', { d: 'M4 17h16' }],
  ],
  // Classic Actor / User (Lucide: user)
  person: [
    ['path', { d: 'M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2' }],
    ['circle', { cx: 12, cy: 7, r: 4 }],
  ],
  // Classic Subnet Tree (Lucide: network)
  network: [
    ['rect', { x: 16, y: 16, width: 6, height: 6, rx: 1 }],
    ['rect', { x: 2, y: 16, width: 6, height: 6, rx: 1 }],
    ['rect', { x: 9, y: 2, width: 6, height: 6, rx: 1 }],
    ['path', { d: 'M5 16v-3a1 1 0 0 1 1-1h12a1 1 0 0 1 1 1v3' }],
    ['path', { d: 'M12 12V8' }],
  ],
  // Classic Network Globe (Lucide: globe) — for VPC/Network group headers
  globe: [
    ['circle', { cx: 12, cy: 12, r: 10 }],
    ['path', { d: 'M12 2a14.5 14.5 0 0 0 0 20 14.5 14.5 0 0 0 0-20' }],
    ['path', { d: 'M2 12h20' }],
  ],
  // Classic Generic Component Box (Lucide: box)
  default: [
    [
      'path',
      {
        d: 'M21 8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16Z',
      },
    ],
    ['path', { d: 'm3.3 7 8.7 5 8.7-5' }],
    ['path', { d: 'M12 22V12' }],
  ],
}

type Palette = {
  surface: string
  surfaceElevated: string
  surfaceRecessed: string
  stroke: string
  strokeStrong: string
  strokeSubtle: string
  strokeDivider: string
  vpcTint: string
  vpcBorder: string
  vpcText: string
  vpcBadge: string
  subnetFill: string
  subnetBorder: string
  subnetIconBg: string
  subnetIconStroke: string
  appFill: string
  appBorder: string
  appBadge: string
  zoneBadge: string
  iconStroke: string
  text: string
  textMuted: string
  brand: string
  canvasBg: string
  status: Record<CanvasNodeStatusTone, string>
}

// Official SAP BTP / AWS Reference Architecture stencil emblem colors.
const EMBLEM_COLORS: Record<string, string> = {
  server: '#c85a08',
  hexagon: '#0f766e',
  cylinder: '#1d4ed8',
  database: '#1d4ed8',
  pill: '#475569',
  chamfer: '#475569',
  diamond: '#6d28d9',
  gateway: '#6d28d9',
  shield: '#b91c1c',
  cloud: '#0369a1',
  stack: '#047857',
  queue: '#be185d',
  document: '#52525b',
  folder: '#3b5bdb',
  person: '#374151',
  network: '#0f766e',
  globe: '#0f766e',
  default: '#334155',
}

const PALETTES: Record<ResolvedTheme, Palette> = {
  dark: {
    surface: '#161616',
    surfaceElevated: '#19191c',
    surfaceRecessed: '#131313',
    stroke: '#4d4d4d',
    strokeStrong: '#d4d4d4',
    strokeSubtle: '#3c3c3c',
    strokeDivider: '#303030',
    vpcTint: 'rgba(15, 118, 110, 0.08)',
    vpcBorder: '#2a8f85',
    vpcText: '#5eead4',
    vpcBadge: '#0f766e',
    subnetFill: '#1a1e1e',
    subnetBorder: '#2f5c57',
    subnetIconBg: '#134e4a',
    subnetIconStroke: '#5eead4',
    appFill: '#18191d',
    appBorder: '#4c5c96',
    appBadge: '#3b5bdb',
    zoneBadge: '#475569',
    iconStroke: '#e5e5e5',
    text: '#f0f0f0',
    textMuted: '#9a9a9a',
    brand: '#e20074',
    canvasBg: '#111111',
    status: {
      running: '#4ade80',
      warning: '#fbbf24',
      error: '#f87171',
      stopped: '#71717a',
    },
  },
  light: {
    surface: '#fafafa',
    surfaceElevated: '#ffffff',
    surfaceRecessed: '#f5f5f5',
    stroke: '#9ca3af',
    strokeStrong: '#1f2937',
    strokeSubtle: '#d1d5db',
    strokeDivider: '#e5e7eb',
    vpcTint: 'rgba(15, 118, 110, 0.04)',
    vpcBorder: '#0f766e',
    vpcText: '#0f766e',
    vpcBadge: '#0f766e',
    subnetFill: '#ffffff',
    subnetBorder: '#99c9c3',
    subnetIconBg: '#ccfbf1',
    subnetIconStroke: '#0f766e',
    appFill: '#ffffff',
    appBorder: '#8fa0d8',
    appBadge: '#3b5bdb',
    zoneBadge: '#475569',
    iconStroke: '#262626',
    text: '#171717',
    textMuted: '#575757',
    brand: '#e20074',
    canvasBg: '#ffffff',
    status: {
      running: '#16a34a',
      warning: '#d97706',
      error: '#dc2626',
      stopped: '#9ca3af',
    },
  },
}

const pathCache = new Map<string, Path2D>()

function getCachedPath2D(d: string): Path2D | null {
  if (typeof Path2D === 'undefined') return null
  let cached = pathCache.get(d)
  if (!cached) {
    cached = new Path2D(d)
    pathCache.set(d, cached)
  }
  return cached
}

function resolveUiFontFamily(): string {
  if (typeof document !== 'undefined' && typeof getComputedStyle !== 'undefined') {
    const resolved = getComputedStyle(document.documentElement)
      .getPropertyValue('--font-sans')
      .trim()
    if (resolved) return resolved
  }
  return "'TeleNeo', 'Manrope', ui-sans-serif, system-ui, sans-serif"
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

function drawClassicIconPrimitives(
  ctx: CanvasRenderingContext2D,
  primitives: ReadonlyArray<SvgPrimitive>,
  ox: number,
  oy: number,
  size: number,
  strokeColor: string,
  lineWidth = 1.6,
  subtleFill?: string,
) {
  const scale = size / 24
  ctx.save()
  ctx.translate(ox, oy)
  ctx.scale(scale, scale)
  ctx.strokeStyle = strokeColor
  ctx.lineWidth = lineWidth
  ctx.lineCap = 'round'
  ctx.lineJoin = 'round'

  for (const [tag, attrs] of primitives) {
    if (tag === 'path') {
      const path = getCachedPath2D(attrs.d)
      if (path) {
        if (subtleFill) {
          ctx.fillStyle = subtleFill
          ctx.fill(path)
        }
        ctx.stroke(path)
      }
    } else if (tag === 'rect') {
      drawRoundedRectPath(
        ctx,
        attrs.x,
        attrs.y,
        attrs.width,
        attrs.height,
        attrs.rx ?? 0,
      )
      if (subtleFill) {
        ctx.fillStyle = subtleFill
        ctx.fill()
      }
      ctx.stroke()
    } else if (tag === 'circle') {
      ctx.beginPath()
      ctx.arc(attrs.cx, attrs.cy, attrs.r, 0, Math.PI * 2)
      if (subtleFill) {
        ctx.fillStyle = subtleFill
        ctx.fill()
      }
      ctx.stroke()
    } else if (tag === 'ellipse') {
      ctx.beginPath()
      ctx.ellipse(
        attrs.cx,
        attrs.cy,
        attrs.rx,
        attrs.ry,
        0,
        0,
        Math.PI * 2,
      )
      if (subtleFill) {
        ctx.fillStyle = subtleFill
        ctx.fill()
      }
      ctx.stroke()
    } else {
      ctx.beginPath()
      ctx.moveTo(attrs.x1, attrs.y1)
      ctx.lineTo(attrs.x2, attrs.y2)
      ctx.stroke()
    }
  }

  ctx.restore()
}

function drawStatusDot(
  ctx: CanvasRenderingContext2D,
  cx: number,
  cy: number,
  tone: CanvasNodeStatusTone,
  p: Palette,
  ringColor?: string,
) {
  ctx.save()
  ctx.beginPath()
  ctx.arc(cx, cy, 3.5, 0, Math.PI * 2)
  ctx.fillStyle = p.status[tone]
  ctx.fill()
  ctx.lineWidth = 1.5
  ctx.strokeStyle = ringColor ?? p.canvasBg
  ctx.stroke()
  ctx.restore()
}

// ---------------------------------------------------------------------------
// COSMOS Architectural Component Tile (Compact Horizontal Icon-Well Card)
// ---------------------------------------------------------------------------

/** Draws a pure, classic architectural vector icon scaled to `size` at `(ox, oy)`. */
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
  const key = (shapeKey || 'default').toLowerCase()
  const primitives = CLASSIC_ICONS[key] ?? CLASSIC_ICONS.default!

  drawClassicIconPrimitives(
    ctx,
    primitives,
    ox,
    oy,
    size,
    p.iconStroke,
    1.5,
  )

  if (statusTone) {
    drawStatusDot(ctx, ox + size - 1, oy + 3, statusTone, p)
  }
}

/**
 * Returns the exact geometry of the centered 44×44 cloud stencil emblem inside
 * an `icon-first` node frame so orthogonal edges snap directly onto the emblem.
 */
export function getIconFirstEmblemRect(node: {
  x: number
  y: number
  width: number
  height: number
}) {
  const size = Math.min(ICON_FIRST_SYMBOL_SIZE, Math.max(28, node.width - 12))
  return {
    x: node.x + (node.width - size) / 2,
    y: node.y + ICON_FIRST_TOP_PADDING,
    width: size,
    height: size,
    cx: node.x + node.width / 2,
    cy: node.y + ICON_FIRST_TOP_PADDING + size / 2,
  }
}

/**
 * Draws an official SAP BTP / AWS Reference Architecture stencil emblem:
 * bold solid color-coded 44×44 rounded-4px square centered at the top of the
 * node with a crisp white 24×24 Lucide vector icon inside and clean caption
 * underneath (no outer SaaS card, no online status dot).
 */
export function drawComponentTileSurface(
  ctx: CanvasRenderingContext2D,
  w: number,
  _h: number,
  shapeKey: string | undefined,
  theme: ResolvedTheme,
  _statusTone?: CanvasNodeStatusTone,
  highlight: NodeHighlightState = 'none',
) {
  const p = PALETTES[theme]
  const key = (shapeKey || 'default').toLowerCase()
  const primitives = CLASSIC_ICONS[key] ?? CLASSIC_ICONS.default!
  const emblemFill = EMBLEM_COLORS[key] ?? EMBLEM_COLORS.default!

  const size = Math.min(ICON_FIRST_SYMBOL_SIZE, Math.max(28, w - 12))
  const ex = (w - size) / 2
  const ey = ICON_FIRST_TOP_PADDING

  ctx.save()
  ctx.lineJoin = 'round'
  ctx.lineCap = 'round'

  // Optional crisp trace ring outside the emblem
  if (highlight === 'focus' || highlight === 'peer') {
    drawRoundedRectPath(ctx, ex - 3, ey - 3, size + 6, size + 6, 6)
    ctx.strokeStyle = highlight === 'focus' ? p.brand : p.strokeStrong
    ctx.lineWidth = highlight === 'focus' ? 2 : 1.4
    ctx.stroke()
  }

  // Solid color-coded architectural emblem tile
  drawRoundedRectPath(ctx, ex, ey, size, size, 4)
  ctx.fillStyle = emblemFill
  ctx.fill()

  // Crisp white technical vector glyph centered in the emblem
  const iconSize = Math.round(size * 0.56)
  drawClassicIconPrimitives(
    ctx,
    primitives,
    ex + (size - iconSize) / 2,
    ey + (size - iconSize) / 2,
    iconSize,
    '#ffffff',
    1.85,
  )

  ctx.restore()
}

// ---------------------------------------------------------------------------
// AWS / SAP BTP-Style Subnet Strip (Flush Soft-Teal Icon Square + CIDR)
// ---------------------------------------------------------------------------

export function drawSubnetBarSurface(
  ctx: CanvasRenderingContext2D,
  w: number,
  h: number,
  theme: ResolvedTheme,
  highlight: NodeHighlightState = 'none',
) {
  const p = PALETTES[theme]
  const iconBandW = 28

  ctx.save()
  ctx.lineJoin = 'miter'
  ctx.lineCap = 'round'

  // Outer crisp rectangle
  ctx.fillStyle = p.subnetFill
  ctx.fillRect(0.5, 0.5, w - 1, h - 1)

  // Flush-left soft-teal subnet icon square
  ctx.fillStyle = p.subnetIconBg
  ctx.fillRect(1, 1, iconBandW, h - 2)

  // Crisp outer border
  ctx.strokeStyle =
    highlight === 'focus'
      ? p.brand
      : highlight === 'peer'
        ? p.strokeStrong
        : p.subnetBorder
  ctx.lineWidth = highlight === 'focus' ? 1.6 : 1
  ctx.strokeRect(0.5, 0.5, w - 1, h - 1)

  // Classic 15×15 network-tree symbol centered in the left teal square
  drawClassicIconPrimitives(
    ctx,
    CLASSIC_ICONS.network!,
    Math.round((iconBandW - 15) / 2) + 0.5,
    Math.round((h - 15) / 2),
    15,
    highlight === 'focus' ? p.brand : p.subnetIconStroke,
    1.6,
  )

  ctx.restore()
}

// ---------------------------------------------------------------------------
// Official SAP BTP / AWS Reference Architecture Zone Containers
// (Solid Colored Corner Badge + Clean Outline Frame — No Window Toolbars!)
// ---------------------------------------------------------------------------

function drawCornerBadge(
  ctx: CanvasRenderingContext2D,
  size: number,
  bgColor: string,
  iconKey: string,
) {
  ctx.fillStyle = bgColor
  ctx.fillRect(0.5, 0.5, size, size)
  const glyphSize = Math.round(size * 0.58)
  const offset = (size - glyphSize) / 2 + 0.5
  drawClassicIconPrimitives(
    ctx,
    CLASSIC_ICONS[iconKey] ?? CLASSIC_ICONS.default!,
    offset,
    offset,
    glyphSize,
    '#ffffff',
    1.75,
  )
}

export function drawArchitecturalGroupSurface(
  ctx: CanvasRenderingContext2D,
  w: number,
  h: number,
  theme: ResolvedTheme,
  variant: CanvasGroupVariant,
  title: string,
  category?: string,
  subtitle?: string,
) {
  const p = PALETTES[theme]
  const fontFamily = resolveUiFontFamily()
  const cleanTitle = title.trim()
  const cleanSubtitle = subtitle?.trim() ?? ''
  const cleanCategory =
    category?.trim() &&
    category.trim().toLowerCase() !== cleanTitle.toLowerCase()
      ? category.trim()
      : ''

  ctx.save()
  ctx.lineJoin = 'miter'
  ctx.lineCap = 'round'
  ctx.textBaseline = 'middle'

  if (variant === 'tenant') {
    const badgeSize = 26
    ctx.fillStyle = p.surface
    ctx.fillRect(0.5, 0.5, w - 1, h - 1)
    ctx.strokeStyle = p.stroke
    ctx.lineWidth = 1.3
    ctx.strokeRect(0.5, 0.5, w - 1, h - 1)

    // Solid Telekom Magenta corner badge (AWS Account / SAP BTP Global Account style)
    drawCornerBadge(ctx, badgeSize, p.brand, 'cloud')

    ctx.font = `700 13px ${fontFamily}`
    ctx.fillStyle = p.text
    ctx.textAlign = 'left'
    const titleX = badgeSize + 10
    ctx.fillText(cleanTitle, titleX, badgeSize / 2 + 1, Math.max(60, w - titleX - 120))
    const titleW = Math.min(ctx.measureText(cleanTitle).width, Math.max(60, w - titleX - 120))

    if (cleanCategory && titleX + titleW + 14 < w - 14) {
      ctx.font = `500 10.5px ${fontFamily}`
      ctx.fillStyle = p.textMuted
      ctx.fillText(cleanCategory, titleX + titleW + 10, badgeSize / 2 + 1.5)
    }
  } else if (variant === 'network') {
    const badgeSize = 24
    ctx.fillStyle = p.vpcTint
    ctx.fillRect(0.5, 0.5, w - 1, h - 1)

    ctx.save()
    ctx.setLineDash([5, 3])
    ctx.strokeStyle = p.vpcBorder
    ctx.lineWidth = 1.2
    ctx.strokeRect(0.5, 0.5, w - 1, h - 1)
    ctx.restore()

    // Solid VPC Teal corner badge
    drawCornerBadge(ctx, badgeSize, p.vpcBadge, 'globe')

    ctx.font = `700 11.5px ${fontFamily}`
    ctx.fillStyle = p.vpcText
    ctx.textAlign = 'left'
    const titleX = badgeSize + 9
    const rightReserve = cleanCategory ? 68 : 12
    ctx.fillText(cleanTitle, titleX, badgeSize / 2 + 1, Math.max(40, w - titleX - rightReserve))

    if (cleanCategory && w > 170) {
      ctx.font = `500 9.5px ${fontFamily}`
      ctx.fillStyle = p.textMuted
      ctx.textAlign = 'right'
      ctx.fillText(cleanCategory, w - 10, badgeSize / 2 + 1)
    }
  } else if (variant === 'package') {
    const badgeSize = 24
    ctx.fillStyle = p.appFill
    ctx.fillRect(0.5, 0.5, w - 1, h - 1)
    ctx.strokeStyle = p.appBorder
    ctx.lineWidth = 1.15
    ctx.strokeRect(0.5, 0.5, w - 1, h - 1)

    // Solid Application Indigo corner badge
    drawCornerBadge(ctx, badgeSize, p.appBadge, 'stack')

    ctx.font = `700 11.5px ${fontFamily}`
    ctx.fillStyle = p.text
    ctx.textAlign = 'left'
    const titleX = badgeSize + 9
    const rightReserve = cleanCategory ? 78 : 12
    ctx.fillText(cleanTitle, titleX, badgeSize / 2 + 1, Math.max(40, w - titleX - rightReserve))

    if (cleanCategory && w > 170) {
      ctx.font = `500 9.5px ${fontFamily}`
      ctx.fillStyle = p.textMuted
      ctx.textAlign = 'right'
      ctx.fillText(cleanCategory, w - 10, badgeSize / 2 + 1)
    }
  } else {
    const badgeSize = 24
    ctx.fillStyle = p.surfaceElevated
    ctx.fillRect(0.5, 0.5, w - 1, h - 1)
    ctx.strokeStyle = p.stroke
    ctx.lineWidth = 1.1
    ctx.strokeRect(0.5, 0.5, w - 1, h - 1)

    drawCornerBadge(ctx, badgeSize, p.zoneBadge, 'default')

    ctx.font = `700 11.5px ${fontFamily}`
    ctx.fillStyle = p.text
    ctx.textAlign = 'left'
    const titleX = badgeSize + 9
    const rightReserve = cleanCategory ? 78 : 12
    ctx.fillText(cleanTitle, titleX, badgeSize / 2 + 1, Math.max(40, w - titleX - rightReserve))

    if (cleanCategory && w > 170) {
      ctx.font = `500 9.5px ${fontFamily}`
      ctx.fillStyle = p.textMuted
      ctx.textAlign = 'right'
      ctx.fillText(cleanCategory, w - 10, badgeSize / 2 + 1)
    }
  }

  if (cleanSubtitle && w > 90 && h > 44) {
    const subX = variant === 'tenant' ? 36 : 33
    const subY = variant === 'tenant' ? 35 : 32
    ctx.font = `500 9.5px ${fontFamily}`
    ctx.fillStyle = p.textMuted
    ctx.textAlign = 'left'
    ctx.fillText(cleanSubtitle, subX, subY, Math.max(40, w - subX - 10))
  }

  ctx.restore()
}

/**
 * Draws a minimal, clean column header (tracked uppercase title + subtle 1px
 * underline — NO enclosing box!) above a root-level lookup/breakout tier like
 * "FLAVORS".
 */
export function drawBreakoutLayerColumnFrame(
  ctx: CanvasRenderingContext2D,
  w: number,
  _h: number,
  theme: ResolvedTheme,
  title: string,
  _count: number,
) {
  const p = PALETTES[theme]
  const fontFamily = resolveUiFontFamily()

  ctx.save()
  ctx.textBaseline = 'middle'
  ctx.font = `700 10.5px ${fontFamily}`
  ctx.fillStyle = p.textMuted
  ctx.textAlign = 'center'
  ctx.fillText(title.trim().toUpperCase(), w / 2, 11, Math.max(40, w - 12))

  ctx.beginPath()
  ctx.moveTo(12, 22.5)
  ctx.lineTo(w - 12, 22.5)
  ctx.strokeStyle = p.strokeSubtle
  ctx.lineWidth = 1
  ctx.stroke()

  ctx.restore()
}
