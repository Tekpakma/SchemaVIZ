import { layout } from 'render-tag'

import { getRenderTagTextBounds } from '@/features/rendering/renderTagTextBounds'
import {
  ICON_FIRST_TEXT_OFFSET_Y,
  SUBNET_BAR_TEXT_OFFSET_X,
} from './architecturalSymbols'
import type { CanvasNodePresentation } from './model/types'

const SUBNET_BAR_RIGHT_INSET = 8
const SUBNET_BAR_VERTICAL_PADDING = 12
const ICON_FIRST_BOTTOM_PADDING = 2
const CARD_HORIZONTAL_PADDING = 20
const CARD_VERTICAL_PADDING = 16

// Removes embedded `<style>...</style>` blocks before SSR plain-text measurement.
const STYLE_BLOCK_RE = /<style\b[^>]*>[\s\S]*?<\/style>/gi
// Matches leaf `<p>` or `<div>` blocks (without nested block tags) to estimate wrapped paragraph heights in SSR.
const TEXT_BLOCK_RE = /<(?:p|div)\b[^>]*>((?:(?!<(?:p|div)\b)[\s\S])*?)<\/(?:p|div)>/gi
// Strips HTML tags to measure plain text characters in SSR fallback.
const HTML_TAG_RE = /<[^>]+>/g
// Reads an inline `font-size: <N>px` declaration if present on a block or child span.
const FONT_SIZE_PX_RE = /font-size\s*:\s*([0-9]+(?:\.[0-9]+)?)px/i

function decodeBasicEntities(text: string): string {
  return text
    .replace(/&nbsp;/gi, ' ')
    .replace(/&amp;/gi, '&')
    .replace(/&lt;/gi, '<')
    .replace(/&gt;/gi, '>')
    .replace(/&quot;/gi, '"')
    .replace(/&#39;/gi, "'")
}

function estimateHtmlTextHeightWithoutDom(
  html: string,
  textBoxWidth: number,
): number {
  const safeWidth = Math.max(48, textBoxWidth)
  const withoutStyles = html.replace(STYLE_BLOCK_RE, '')
  const matches = [...withoutStyles.matchAll(TEXT_BLOCK_RE)]
  const blocks =
    matches.length > 0 ? matches.map((m) => m[1] ?? '') : [withoutStyles]

  let totalHeight = 0
  let nonEmptyCount = 0

  for (const block of blocks) {
    const plain = decodeBasicEntities(block.replace(HTML_TAG_RE, '')).trim()
    if (!plain) continue
    nonEmptyCount += 1

    const fontSizeMatch = FONT_SIZE_PX_RE.exec(block)
    const fontSize = fontSizeMatch?.[1] ? Number(fontSizeMatch[1]) : 11.5
    // Bold/dense identifiers (hostnames, subnet slugs) average ~0.58em per glyph.
    const approxCharWidth = fontSize * 0.58
    const charsPerLine = Math.max(8, Math.floor(safeWidth / approxCharWidth))
    const lineCount = Math.max(1, Math.ceil(plain.length / charsPerLine))
    const lineHeight = fontSize * 1.2
    totalHeight += lineCount * lineHeight
  }

  if (nonEmptyCount > 1) {
    totalHeight += (nonEmptyCount - 1) * 2
  }
  return totalHeight
}

function measureHtmlTextHeight(html: string, textBoxWidth: number): number {
  if (!html.trim()) return 0

  if (typeof DOMParser !== 'undefined') {
    try {
      const result = layout({
        html,
        width: Math.max(48, textBoxWidth),
      })
      const bounds = getRenderTagTextBounds(result)
      if (bounds) {
        return Math.max(0, bounds.bottom - bounds.top)
      }
    } catch {
      // Fall through to deterministic SSR/plain-text estimator.
    }
  }

  return estimateHtmlTextHeightWithoutDom(html, textBoxWidth)
}

/**
 * Computes the required frame height for a leaf node so wrapped multi-line
 * titles or subtitles never clip, while never shrinking below `minHeight`.
 */
export function measureLeafNodeHeight(params: {
  html: string
  width: number
  minHeight: number
  presentation?: CanvasNodePresentation
}): number {
  const { html, width, minHeight, presentation } = params
  if (!html.trim()) return minHeight

  if (presentation === 'subnet-bar') {
    const textBoxWidth = Math.max(
      60,
      width - SUBNET_BAR_TEXT_OFFSET_X - SUBNET_BAR_RIGHT_INSET,
    )
    const textHeight = measureHtmlTextHeight(html, textBoxWidth)
    return Math.max(
      minHeight,
      Math.ceil(textHeight + SUBNET_BAR_VERTICAL_PADDING),
    )
  }

  if (presentation === 'icon-first') {
    const textHeight = measureHtmlTextHeight(html, Math.max(60, width - 8))
    return Math.max(
      minHeight,
      Math.ceil(ICON_FIRST_TEXT_OFFSET_Y + textHeight + ICON_FIRST_BOTTOM_PADDING),
    )
  }

  const textBoxWidth = Math.max(60, width - CARD_HORIZONTAL_PADDING)
  const textHeight = measureHtmlTextHeight(html, textBoxWidth)
  return Math.max(minHeight, Math.ceil(textHeight + CARD_VERTICAL_PADDING))
}
