import { lazy, Suspense, useCallback, useEffect, useRef, useState } from 'react'
import { AlertCircle, Database, Wand2 } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { MiniDiagram } from '@/components/MiniDiagram'
import { cn } from '@/lib/utils'
import {
  getCachedPreview,
  getPreviewCacheKey,
  setCachedPreview,
} from './previewImageCache'
import type { HomeTemplatePreview } from './types'

type TemplatePreviewCanvasVariant = 'card' | 'spotlight' | 'thumb'

const BuilderPreview = lazy(async () => {
  const module = await import('@/features/builder/BuilderPreview')
  return { default: module.BuilderPreview }
})

interface TemplatePreviewCanvasProps {
  className?: string
  template: HomeTemplatePreview
  variant?: TemplatePreviewCanvasVariant
}

function hasRenderableGraph(template: HomeTemplatePreview) {
  return (
    template.recipe.models.length > 0 ||
    (template.generationResponse?.result.nodes?.length ?? 0) > 0
  )
}

function PreviewStatusOverlay({ template }: { template: HomeTemplatePreview }) {
  const { t } = useTranslation()

  if (template.status === 'ready') return null

  const Icon = template.status === 'no_record' ? Database : AlertCircle
  const tone =
    template.status === 'no_record'
      ? 'bg-card/92 text-muted-foreground'
      : 'bg-destructive/10 text-destructive'

  return (
    <div
      className={cn(
        'absolute right-2 top-2 inline-flex items-center gap-1.5 rounded-full border border-border px-2 py-1 text-[11px] shadow-sm backdrop-blur',
        tone,
      )}
    >
      <Icon className="size-3" />
      <span>{t(`home.status.${template.status}`)}</span>
    </div>
  )
}

export function TemplatePreviewCanvas({
  className,
  template,
  variant = 'card',
}: TemplatePreviewCanvasProps) {
  const { t } = useTranslation()
  const renderCanvas = hasRenderableGraph(template)
  const diagramSeed = template.id.length + template.nodeCount

  const containerRef = useRef<HTMLDivElement | null>(null)
  const resolvedTheme =
    typeof document !== 'undefined' &&
    document.documentElement.classList.contains('dark')
      ? 'dark'
      : 'light'

  // ── Preview image cache ──────────────────────────────────────────
  // On first mount we check if a cached snapshot exists (memory or
  // localStorage) for this template+variant+theme. If it does we render
  // a lightweight <img> and skip BuilderPreview (Zustand, ELK, Konva).
  const cacheKey = renderCanvas
    ? getPreviewCacheKey(template.id, template.updatedAt, variant, resolvedTheme)
    : null
  // Lazy initialiser — only checked once at mount time so we never
  // swap a live canvas for an image mid-session (no flash).
  const [cachedImage] = useState(() =>
    cacheKey ? getCachedPreview(cacheKey) : null,
  )
  // Defer ELK + Konva mount for offscreen cards until scrolled near viewport.
  const [isVisibleForCanvas, setIsVisibleForCanvas] = useState(
    () =>
      Boolean(cachedImage) ||
      typeof window === 'undefined' ||
      typeof IntersectionObserver === 'undefined',
  )

  useEffect(() => {
    if (isVisibleForCanvas || !renderCanvas) return
    const el = containerRef.current
    if (!el || typeof IntersectionObserver === 'undefined') {
      setIsVisibleForCanvas(true)
      return
    }
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          setIsVisibleForCanvas(true)
          observer.disconnect()
        }
      },
      { rootMargin: '200px' },
    )
    observer.observe(el)
    return () => observer.disconnect()
  }, [isVisibleForCanvas, renderCanvas])

  const handleCapture = useCallback(
    (dataUrl: string) => {
      if (cacheKey) setCachedPreview(cacheKey, dataUrl)
    },
    [cacheKey],
  )

  return (
    <div
      ref={containerRef}
      className={cn(
        'relative h-full w-full overflow-hidden bg-muted',
        variant === 'thumb' && 'rounded-lg',
        className,
      )}
    >
      {renderCanvas ? (
        <div className="pointer-events-none absolute inset-0">
          {cachedImage ? (
            <img
              alt=""
              className="h-full w-full object-cover"
              draggable={false}
              src={cachedImage}
            />
          ) : isVisibleForCanvas ? (
            <Suspense
              fallback={
                <MiniDiagram
                  hue={template.hue}
                  nodeCount={template.nodeCount || 6}
                  edgeCount={template.edgeCount || 6}
                  seed={diagramSeed}
                  className="h-full w-full"
                />
              }
            >
              <BuilderPreview
                generationResponse={template.generationResponse ?? undefined}
                interactionMode="static"
                onCapture={handleCapture}
                recipe={template.recipe}
              />
            </Suspense>
          ) : (
            <MiniDiagram
              hue={template.hue}
              nodeCount={template.nodeCount || 6}
              edgeCount={template.edgeCount || 6}
              seed={diagramSeed}
              className="h-full w-full"
            />
          )}
        </div>
      ) : (
        <MiniDiagram
          hue={template.hue}
          nodeCount={template.nodeCount || 6}
          edgeCount={template.edgeCount || 6}
          seed={diagramSeed}
          className="h-full w-full"
        />
      )}

      {variant !== 'thumb' ? (
        <>
          <div className="absolute left-2 top-2 inline-flex items-center gap-1.5 rounded-full border border-border bg-card/92 px-2 py-1 font-mono text-[10px] uppercase tracking-[0.12em] text-muted-foreground shadow-sm backdrop-blur">
            <Wand2 className="size-3" />
            <span>{t(`home.source.${template.source}`)}</span>
          </div>
          <PreviewStatusOverlay template={template} />
        </>
      ) : null}
    </div>
  )
}
