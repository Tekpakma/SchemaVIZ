/**
 * Shared HTML builders for builder preview nodes and group labels.
 * Used by both the structural preview (builderPreviewLayout) and
 * the generation preview (generationPreviewGraph).
 */

import {
  SCHEMA_NODE_FIELD_COLOR,
  SCHEMA_NODE_TITLE_COLOR,
} from '@/features/canvas/themeColors'
import { escapeHtml } from '@/utils/html'

const NODE_FONT = "'TeleNeo', 'Manrope', Inter, system-ui, sans-serif"
const GROUP_FONT = 'ui-monospace, SFMono-Regular, Menlo, monospace'
const FALLBACK_ACCENT = '#18181B'

function getSafeAccent(accent?: string) {
  return accent && /^#[0-9a-f]{6}$/i.test(accent) ? accent : FALLBACK_ACCENT
}

function builderPreviewNodeShellHtml(content: string, accent?: string) {
  const safeAccent = getSafeAccent(accent)
  return `
    <div style="font-family: ${NODE_FONT}; overflow: hidden; border-radius: 9px; border: 1px solid rgba(24, 24, 27, 0.18); background: rgba(255, 255, 255, 0.98);">
      <div style="height: 4px; background: ${safeAccent};"></div>
      ${content}
    </div>
  `
}

export function builderPreviewTemplateNodeHtml(
  textContentHtml: string,
  accent?: string,
) {
  return builderPreviewNodeShellHtml(textContentHtml, accent)
}

export function builderPreviewNodeHtml(
  title: string,
  subtitle: string,
  accent?: string,
) {
  return builderPreviewNodeShellHtml(
    `
    <div style="padding: 12px 14px 14px;">
      <div style="font-size: 13px; font-weight: 700; color: ${SCHEMA_NODE_TITLE_COLOR.light};">${escapeHtml(title)}</div>
      <div style="margin-top: 7px; font-size: 10px; color: ${SCHEMA_NODE_FIELD_COLOR.light};">${escapeHtml(subtitle)}</div>
    </div>
  `,
    accent,
  )
}

// ---------------------------------------------------------------------------
// Editable node HTML — no shell border/background (Konva surface provides those)
// ---------------------------------------------------------------------------

function editableAccentBar(accent?: string) {
  const safeAccent = getSafeAccent(accent)
  return `<div style="height: 4px; background: ${safeAccent};"></div>`
}

/**
 * HTML for editable preview nodes. Only renders the accent bar + text content.
 * The outer shape, background, and border come from the Konva RichTextNodeSurface.
 */
export function builderEditableNodeHtml(
  title: string,
  subtitle: string,
  accent?: string,
) {
  return `
    <div style="font-family: ${NODE_FONT}; overflow: hidden;">
      ${editableAccentBar(accent)}
      <div style="padding: 12px 14px 14px;">
        <div style="font-size: 13px; font-weight: 700; color: ${SCHEMA_NODE_TITLE_COLOR.light};">${escapeHtml(title)}</div>
        <div style="margin-top: 7px; font-size: 10px; color: ${SCHEMA_NODE_FIELD_COLOR.light};">${escapeHtml(subtitle)}</div>
      </div>
    </div>
  `
}

/**
 * HTML for editable template preview nodes with custom text content.
 * Non-default shapes (pill, hexagon, server, folder, cylinder, etc.) carry
 * their own geometric outline and border color, so skip the rectangular top
 * accent bar that would clip curved or angled silhouettes.
 */
export function builderEditableTemplateNodeHtml(
  textContentHtml: string,
  accent?: string,
  shapeKey?: string,
  presentation?: 'icon-first' | 'subnet-bar' | 'card',
) {
  const isCustomShape = Boolean(
    (shapeKey && shapeKey !== 'default' && shapeKey !== 'box') ||
      presentation === 'icon-first' ||
      presentation === 'subnet-bar',
  )
  const isSubnetBar = presentation === 'subnet-bar'
  const isIconFirst = presentation === 'icon-first'
  const layoutOverride = isSubnetBar
    ? '<style>.canvas-render-tag-root { text-align: left; padding: 2px 0; line-height: 1.24; }</style>'
    : isIconFirst
      ? '<style>.canvas-render-tag-root { text-align: center; padding: 1px 2px; line-height: 1.22; }</style>'
      : ''
  return `
    <div style="font-family: ${NODE_FONT}; overflow: hidden; ${isSubnetBar ? 'text-align: left;' : ''}">
      ${isCustomShape ? '' : editableAccentBar(accent)}
      ${textContentHtml}
      ${layoutOverride}
    </div>
  `
}

export function builderPreviewGroupLabelHtml(
  label: string,
  accent?: string,
  category?: string,
) {
  const safeAccent = accent && /^#[0-9a-f]{6}$/i.test(accent) ? accent : undefined
  const stripe = safeAccent
    ? `<div style="width: 3px; height: 12px; border-radius: 2px; background: ${safeAccent}; opacity: 0.95;"></div>`
    : ''
  const cleanCategory = category?.trim()
  const showCategory =
    cleanCategory && cleanCategory.toLowerCase() !== label.trim().toLowerCase()
  const badge = showCategory
    ? `<span style="font-size: 9px; font-weight: 700; letter-spacing: 0.08em; text-transform: uppercase; color: ${safeAccent ?? SCHEMA_NODE_TITLE_COLOR.light}; opacity: 0.92;">${escapeHtml(cleanCategory)}</span><span style="font-size: 9px; color: ${SCHEMA_NODE_FIELD_COLOR.light}; opacity: 0.65;">·</span>`
    : ''

  return `
    <div style="font-family: ${GROUP_FONT}; padding: 8px 12px; display: flex; align-items: center; gap: 7px;">
      ${stripe}
      ${badge}
      <span style="font-size: 10px; font-weight: 600; letter-spacing: 0.05em; text-transform: uppercase; color: ${SCHEMA_NODE_TITLE_COLOR.light}; opacity: 0.9;">${escapeHtml(label)}</span>
    </div>
  `
}
