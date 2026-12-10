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

export const ICON_FIRST_SYMBOL_SIZE = 38
export const ICON_FIRST_TOP_PADDING = 8
export const ICON_FIRST_TEXT_OFFSET_Y = 52
export const SUBNET_BAR_TEXT_OFFSET_X = 36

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
  iconStroke: string
  iconFill: string
  text: string
  textMuted: string
  brand: string
  canvasBg: string
  status: Record<CanvasNodeStatusTone, string>
}

const PALETTES: Record<ResolvedTheme, Palette> = {
  dark: {
    surface: '#141414',
    surfaceElevated: '#1a1a1a',
    surfaceRecessed: '#101010',
    stroke: '#444444',
    strokeStrong: '#6e6e6e',
    strokeSubtle: '#323232',
    iconStroke: '#d8d8d8',
    iconFill: 'rgba(255, 255, 255, 0.04)',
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
    surfaceElevated: '#fafafa',
    surfaceRecessed: '#f4f4f4',
    stroke: '#bdbdbd',
    strokeStrong: '#404040',
    strokeSubtle: '#d8d8d8',
    iconStroke: '#262626',
    iconFill: 'rgba(0, 0, 0, 0.03)',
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
    } else if (tag === 'line') {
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
) {
  ctx.save()
  ctx.beginPath()
  ctx.arc(cx, cy, 3.8, 0, Math.PI * 2)
  ctx.fillStyle = p.status[tone]
  ctx.fill()
  ctx.lineWidth = 1.5
  ctx.strokeStyle = p.canvasBg
  ctx.stroke()
  ctx.restore()
}

// ---------------------------------------------------------------------------
// Freestanding Classic 24×24 Architecture Icons (Icon-First Nodes)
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
    p.iconFill,
  )

  if (statusTone) {
    drawStatusDot(ctx, ox + size - 1, oy + 3, statusTone, p)
  }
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

  drawRoundedRectPath(ctx, 0.5, 0.5, w - 1, h - 1, 2)
  ctx.fillStyle = p.surfaceElevated
  ctx.fill()
  ctx.strokeStyle = p.strokeSubtle
  ctx.lineWidth = 1
  ctx.stroke()

  // 3px vertical left bus bar
  ctx.fillStyle = p.strokeStrong
  ctx.fillRect(0.5, 0.5, 3, h - 1)

  // Classic 16x16 Lucide Network icon on left
  drawClassicIconPrimitives(
    ctx,
    CLASSIC_ICONS.network!,
    12,
    Math.round((h - 16) / 2),
    16,
    p.textMuted,
    1.7,
  )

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
  const fontFamily = resolveUiFontFamily()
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
    const headerH = 38
    drawRoundedRectPath(ctx, 0.6, 0.6, w - 1.2, h - 1.2, 3)
    ctx.fillStyle = theme === 'dark' ? '#141414' : '#fafafa'
    ctx.fill()
    ctx.strokeStyle = p.strokeSubtle
    ctx.lineWidth = 1.2
    ctx.stroke()

    ctx.beginPath()
    ctx.moveTo(1, headerH)
    ctx.lineTo(w - 1, headerH)
    ctx.strokeStyle = theme === 'dark' ? '#282828' : '#e5e5e5'
    ctx.lineWidth = 1
    ctx.stroke()

    // Single Telekom Magenta anchor bar
    ctx.fillStyle = p.brand
    ctx.fillRect(14, 11, 3, 16)

    ctx.font = `700 13px ${fontFamily}`
    ctx.fillStyle = p.text
    ctx.textAlign = 'left'
    ctx.fillText(cleanTitle, 25, 19.5)
    const titleW = ctx.measureText(cleanTitle).width

    if (cleanCategory && 25 + titleW + 12 < w - 16) {
      ctx.font = `500 11px ${fontFamily}`
      ctx.fillStyle = p.textMuted
      ctx.fillText(cleanCategory, 25 + titleW + 10, 19.5)
    }
  } else if (variant === 'package') {
    const tabH = 20
    ctx.font = `700 10.5px ${fontFamily}`
    const measured = ctx.measureText(cleanTitle).width
    const tabW = Math.min(Math.max(measured + 28, 104), Math.max(104, w - 96))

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

    drawRoundedRectPath(
      ctx,
      0.6,
      tabH,
      w - 1.2,
      Math.max(20, h - tabH - 0.6),
      2,
    )
    ctx.fillStyle = theme === 'dark' ? '#121212' : '#ffffff'
    ctx.fill()
    ctx.strokeStyle = p.strokeSubtle
    ctx.lineWidth = 1.1
    ctx.stroke()

    ctx.fillStyle = p.text
    ctx.textAlign = 'left'
    ctx.fillText(cleanTitle, 11, tabH / 2 + 1, tabW - 22)

    if (cleanCategory && w - tabW > 64) {
      ctx.font = `600 9px ${fontFamily}`
      ctx.fillStyle = p.textMuted
      ctx.textAlign = 'right'
      ctx.fillText(cleanCategory.toUpperCase(), w - 10, tabH / 2 + 1)
    }
  } else if (variant === 'network') {
    drawRoundedRectPath(ctx, 0.5, 0.5, w - 1, h - 1, 2)
    ctx.fillStyle = p.surfaceRecessed
    ctx.fill()
    ctx.save()
    ctx.setLineDash([4, 3])
    ctx.strokeStyle = p.stroke
    ctx.lineWidth = 1
    ctx.stroke()
    ctx.restore()

    // Classic 13x13 Lucide Globe icon
    drawClassicIconPrimitives(ctx, CLASSIC_ICONS.globe!, 11, 10.5, 13, p.textMuted, 1.7)

    ctx.font = `600 11px ${fontFamily}`
    ctx.fillStyle = p.text
    ctx.textAlign = 'left'
    const rightReserve = cleanCategory ? 52 : 14
    ctx.fillText(cleanTitle, 30, 17, Math.max(40, w - 30 - rightReserve))

    if (cleanCategory) {
      ctx.font = `600 9px ${fontFamily}`
      ctx.fillStyle = p.textMuted
      ctx.textAlign = 'right'
      ctx.fillText(cleanCategory.toUpperCase(), w - 10, 17)
    }
  } else {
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
