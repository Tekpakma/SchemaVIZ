import { useQuery } from '@tanstack/react-query'
import {
  ArrowLeftIcon,
  ArrowRightIcon,
  CheckIcon,
  DatabaseIcon,
  Loader2Icon,
  PlusIcon,
  SearchIcon,
  SparklesIcon,
} from 'lucide-react'
import { useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'

import type { ModelInfoShort } from '@/api/contracts'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { cn } from '@/lib/utils'
import { BUILDER_SCHEMA_QUERIES } from '../schemaModelQueries'
import {
  getModelCategoryLabel,
  getModelDisplayLabel,
  getSchemaModelId,
  groupRelatedExplorerModels,
  indexExplorerModels,
  splitRelatedExplorerModels,
} from './modelExplorer'
import type { RelatedExplorerModel } from './modelExplorer'

function groupModelsByCategory(models: ModelInfoShort[]) {
  const groups = new Map<string, ModelInfoShort[]>()

  for (const model of models) {
    const bucket = getModelCategoryLabel(model)
    groups.set(bucket, [...(groups.get(bucket) ?? []), model])
  }

  return [...groups.entries()].sort(([a], [b]) => a.localeCompare(b))
}

interface ModelExplorerDialogProps {
  addedModelIds: Set<string>
  models: ModelInfoShort[]
  open: boolean
  sourceModelIds: string[]
  targetLayerLabel: string
  onOpenChange: (open: boolean) => void
  onPickModel: (model: ModelInfoShort) => void
}

function RelatedModelSection({
  title,
  items,
  addedModelIds,
  onNavigate,
  onQuickAdd,
}: {
  title: string
  items: RelatedExplorerModel[]
  addedModelIds: Set<string>
  onNavigate: (model: ModelInfoShort) => void
  onQuickAdd: (model: ModelInfoShort) => void
}) {
  const { t } = useTranslation()
  if (items.length === 0) return null

  return (
    <section className="mb-5 last:mb-0">
      <h4 className="mb-2 text-[11px] font-semibold tracking-wide text-muted-foreground uppercase">
        {title}
      </h4>
      <div className="divide-y divide-border rounded-lg border border-border">
        {items.map((related) => {
          const isAlreadyAdded = addedModelIds.has(related.modelId)
          const label = getModelDisplayLabel(related.model)
          return (
            <div
              key={related.modelId}
              className="group flex items-start gap-2 px-3 py-2.5 transition-colors hover:bg-accent/40"
            >
              <button
                type="button"
                className="flex min-w-0 flex-1 items-start gap-3 text-left focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50"
                onClick={() => onNavigate(related.model)}
              >
                <DatabaseIcon className="mt-1 size-4 shrink-0 text-muted-foreground" />
                <span className="min-w-0 flex-1">
                  <span className="flex flex-wrap items-center gap-x-2 gap-y-0.5">
                    <span className="text-[13px] font-semibold">{label}</span>
                    <span className="text-[10.5px] text-muted-foreground">
                      {getModelCategoryLabel(related.model)}
                    </span>
                    {related.hasPreferred ? (
                      <span className="inline-flex items-center gap-0.5 rounded-full bg-brand-muted px-1.5 py-0.5 text-[9.5px] font-medium text-brand">
                        <SparklesIcon className="size-2.5" />
                        {t('builder.modelExplorer.preferred')}
                      </span>
                    ) : null}
                  </span>
                  {related.model.description ? (
                    <span className="mt-0.5 block text-[11px] text-muted-foreground">
                      {related.model.description}
                    </span>
                  ) : null}
                  <span className="mt-1 flex flex-wrap gap-1">
                    {related.relations.map((relation) => (
                      <span
                        key={`${relation.direction}:${relation.name}:${relation.type}`}
                        className={cn(
                          'rounded px-1.5 py-0.5 text-[10px]',
                          relation.preferred
                            ? 'bg-brand-muted font-medium text-brand'
                            : 'bg-muted text-muted-foreground',
                        )}
                        title={`${relation.name} (${relation.type})`}
                      >
                        {relation.displayLabel || relation.name}
                      </span>
                    ))}
                  </span>
                </span>
                <ArrowRightIcon className="mt-1 size-4 shrink-0 text-muted-foreground transition-transform group-hover:translate-x-0.5" />
              </button>
              <Button
                type="button"
                variant={isAlreadyAdded ? 'ghost' : 'outline'}
                size="icon-sm"
                className="mt-0.5 shrink-0"
                disabled={isAlreadyAdded}
                aria-label={t('builder.modelExplorer.quickAdd', {
                  model: label,
                })}
                onClick={() => onQuickAdd(related.model)}
              >
                {isAlreadyAdded ? (
                  <CheckIcon className="size-3.5 text-brand" />
                ) : (
                  <PlusIcon className="size-3.5" />
                )}
              </Button>
            </div>
          )
        })}
      </div>
    </section>
  )
}

function ModelExplorerContent({
  addedModelIds,
  models,
  sourceModelIds,
  targetLayerLabel,
  onOpenChange,
  onPickModel,
}: Omit<ModelExplorerDialogProps, 'open'>) {
  const { t } = useTranslation()
  const modelIndex = useMemo(() => indexExplorerModels(models), [models])
  const sourceModels = useMemo(
    () =>
      sourceModelIds
        .map((modelId) => modelIndex.get(modelId.toLowerCase()))
        .filter((model): model is ModelInfoShort => model !== undefined),
    [modelIndex, sourceModelIds],
  )
  const coreModels = useMemo(
    () => models.filter((model) => model.tier === 'core'),
    [models],
  )
  const hasTieredModels = coreModels.length > 0

  const [showAllModels, setShowAllModels] = useState(false)
  const [activeModelId, setActiveModelId] = useState(
    sourceModels[0] ? getSchemaModelId(sourceModels[0]) : null,
  )
  const [history, setHistory] = useState<string[]>([])
  const [search, setSearch] = useState('')
  const activeModel = activeModelId ? modelIndex.get(activeModelId) : undefined
  const detailsQuery = useQuery(
    BUILDER_SCHEMA_QUERIES.modelDetails(
      activeModel?.appLabel ?? '',
      activeModel?.modelName ?? '',
    ),
  )
  const relatedModels = useMemo(
    () =>
      groupRelatedExplorerModels(
        detailsQuery.data?.relations ?? [],
        modelIndex,
      ),
    [detailsQuery.data?.relations, modelIndex],
  )
  const splitRelated = useMemo(
    () => splitRelatedExplorerModels(relatedModels),
    [relatedModels],
  )
  const groupedModels = useMemo(() => {
    const normalizedSearch = search.trim().toLocaleLowerCase()
    const basePool =
      normalizedSearch || showAllModels || !hasTieredModels
        ? models
        : coreModels
    const filteredModels = normalizedSearch
      ? basePool.filter((model) =>
          [
            model.displayName,
            model.verboseName,
            model.modelName,
            model.category,
            model.description,
            model.appLabel,
            model.appVerboseName,
          ].some((value) =>
            value?.toLocaleLowerCase().includes(normalizedSearch),
          ),
        )
      : basePool
    return groupModelsByCategory(filteredModels)
  }, [models, coreModels, hasTieredModels, showAllModels, search])

  const isAdded = activeModel
    ? addedModelIds.has(getSchemaModelId(activeModel))
    : false

  const navigateToModel = (model: ModelInfoShort) => {
    const nextModelId = getSchemaModelId(model)
    if (nextModelId === activeModelId) return
    if (activeModelId) setHistory((current) => [...current, activeModelId])
    setActiveModelId(nextModelId)
  }

  const selectSourceModel = (model: ModelInfoShort) => {
    setHistory([])
    setActiveModelId(getSchemaModelId(model))
  }

  const goBack = () => {
    setHistory((current) => {
      const previousModelId = current.at(-1)
      if (previousModelId) setActiveModelId(previousModelId)
      return current.slice(0, -1)
    })
  }

  const handleQuickAdd = (model: ModelInfoShort) => {
    onPickModel(model)
    onOpenChange(false)
  }

  return (
    <>
      <DialogHeader className="border-b border-border px-5 py-4 pr-12">
        <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
          <DialogTitle className="text-base">
            {t('builder.modelExplorer.title')}
          </DialogTitle>
          <span className="text-xs font-medium text-brand">
            {t('builder.modelExplorer.targetLayer', {
              layer: targetLayerLabel,
            })}
          </span>
        </div>
        <DialogDescription className="text-xs">
          {t('builder.modelExplorer.description')}
        </DialogDescription>
      </DialogHeader>

      <div className="grid min-h-0 flex-1 grid-cols-1 md:grid-cols-[300px_minmax(0,1fr)]">
        <aside className="flex min-h-[220px] flex-col border-b border-border md:min-h-0 md:border-r md:border-b-0">
          <label className="flex h-11 shrink-0 items-center gap-2 border-b border-border px-3">
            <SearchIcon className="size-4 text-muted-foreground" />
            <span className="sr-only">{t('builder.modelExplorer.search')}</span>
            <input
              autoFocus
              type="search"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder={t('builder.modelExplorer.search')}
              className="h-full min-w-0 flex-1 bg-transparent text-sm outline-none placeholder:text-muted-foreground"
            />
          </label>
          {hasTieredModels && !search.trim() ? (
            <div className="flex shrink-0 gap-1 border-b border-border bg-muted/30 p-1.5">
              <button
                type="button"
                className={cn(
                  'flex-1 rounded-md px-2 py-1 text-[11px] font-medium transition-colors',
                  !showAllModels
                    ? 'bg-background text-foreground shadow-xs'
                    : 'text-muted-foreground hover:text-foreground',
                )}
                onClick={() => setShowAllModels(false)}
              >
                {t('builder.modelExplorer.coreModels', {
                  count: coreModels.length,
                })}
              </button>
              <button
                type="button"
                className={cn(
                  'flex-1 rounded-md px-2 py-1 text-[11px] font-medium transition-colors',
                  showAllModels
                    ? 'bg-background text-foreground shadow-xs'
                    : 'text-muted-foreground hover:text-foreground',
                )}
                onClick={() => setShowAllModels(true)}
              >
                {t('builder.modelExplorer.allModels', {
                  count: models.length,
                })}
              </button>
            </div>
          ) : null}
          <div className="min-h-0 flex-1 overflow-y-auto p-2">
            {groupedModels.length === 0 ? (
              <p className="px-3 py-8 text-center text-sm text-muted-foreground">
                {t('builder.modelExplorer.noSearchResults')}
              </p>
            ) : (
              groupedModels.map(([categoryName, categoryModels]) => (
                <section key={categoryName} className="mb-3 last:mb-0">
                  <h3 className="px-2 py-1 text-[10px] font-semibold tracking-wide text-muted-foreground uppercase">
                    {categoryName}
                  </h3>
                  {categoryModels.map((model) => {
                    const modelId = getSchemaModelId(model)
                    const selected = modelId === activeModelId
                    return (
                      <button
                        key={modelId}
                        type="button"
                        className={cn(
                          'flex w-full items-center gap-2 rounded-md px-2 py-2 text-left transition-colors hover:bg-accent focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50',
                          selected && 'bg-accent text-accent-foreground',
                        )}
                        aria-current={selected ? 'true' : undefined}
                        onClick={() => navigateToModel(model)}
                      >
                        <DatabaseIcon className="size-3.5 shrink-0 text-muted-foreground" />
                        <span className="min-w-0 flex-1 truncate text-[13px] font-medium">
                          {getModelDisplayLabel(model)}
                        </span>
                        {addedModelIds.has(modelId) ? (
                          <CheckIcon className="size-3.5 shrink-0 text-brand" />
                        ) : null}
                      </button>
                    )
                  })}
                </section>
              ))
            )}
          </div>
        </aside>

        <main className="flex min-h-[320px] min-w-0 flex-col">
          {sourceModels.length > 0 ? (
            <div className="flex shrink-0 flex-wrap items-center gap-1.5 border-b border-border px-4 py-2.5">
              <span className="mr-1 text-[11px] text-muted-foreground">
                {t('builder.modelExplorer.exploreFrom')}
              </span>
              {sourceModels.map((model) => {
                const modelId = getSchemaModelId(model)
                return (
                  <button
                    key={modelId}
                    type="button"
                    className={cn(
                      'rounded-full border border-border px-2.5 py-1 text-[11px] font-medium transition-colors hover:border-brand/40 hover:text-foreground focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50',
                      modelId === activeModelId &&
                        history.length === 0 &&
                        'border-brand/30 bg-brand-muted text-brand',
                    )}
                    onClick={() => selectSourceModel(model)}
                  >
                    {getModelDisplayLabel(model)}
                  </button>
                )
              })}
            </div>
          ) : null}

          {!activeModel ? (
            <div className="flex flex-1 flex-col items-center justify-center px-6 text-center">
              <DatabaseIcon className="mb-3 size-7 text-muted-foreground" />
              <p className="text-sm font-medium">
                {t('builder.modelExplorer.noSelection')}
              </p>
              <p className="mt-1 max-w-sm text-xs leading-relaxed text-muted-foreground">
                {t('builder.modelExplorer.selectHint')}
              </p>
            </div>
          ) : (
            <>
              <div className="flex shrink-0 items-start gap-3 border-b border-border px-5 py-4">
                <Button
                  variant="ghost"
                  size="icon-sm"
                  type="button"
                  className="mt-0.5 shrink-0"
                  disabled={history.length === 0}
                  aria-label={t('builder.modelExplorer.back')}
                  onClick={goBack}
                >
                  <ArrowLeftIcon className="size-4" />
                </Button>
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="truncate text-base font-semibold">
                      {getModelDisplayLabel(activeModel)}
                    </h3>
                    {activeModel.category ? (
                      <span className="rounded-full bg-muted px-2 py-0.5 text-[10px] font-medium text-muted-foreground">
                        {activeModel.category}
                      </span>
                    ) : null}
                  </div>
                  {activeModel.description ? (
                    <p className="mt-0.5 text-xs text-muted-foreground">
                      {activeModel.description}
                    </p>
                  ) : null}
                  <p className="mt-0.5 truncate font-mono text-[10.5px] text-muted-foreground/80">
                    {getSchemaModelId(activeModel)}
                  </p>
                </div>
                <Button
                  size="sm"
                  type="button"
                  disabled={isAdded}
                  className="shrink-0"
                  onClick={() => handleQuickAdd(activeModel)}
                >
                  {isAdded ? <CheckIcon className="size-3.5" /> : null}
                  {isAdded
                    ? t('builder.modelExplorer.alreadyAdded')
                    : t('builder.modelExplorer.addToLayer', {
                        layer: targetLayerLabel,
                      })}
                </Button>
              </div>

              <div
                className="min-h-0 flex-1 overflow-y-auto px-5 py-4"
                aria-live="polite"
              >
                {detailsQuery.isFetching ? (
                  <div className="flex items-center gap-2 py-8 text-sm text-muted-foreground">
                    <Loader2Icon className="size-4 animate-spin" />
                    {t('builder.modelExplorer.loadingRelations')}
                  </div>
                ) : detailsQuery.isError ? (
                  <p className="py-8 text-sm text-destructive">
                    {t('builder.modelExplorer.relationsError')}
                  </p>
                ) : relatedModels.length === 0 ? (
                  <p className="py-8 text-sm text-muted-foreground">
                    {t('builder.modelExplorer.noRelations')}
                  </p>
                ) : (
                  <>
                    <RelatedModelSection
                      title={t('builder.modelExplorer.containsRelations')}
                      items={splitRelated.contains}
                      addedModelIds={addedModelIds}
                      onNavigate={navigateToModel}
                      onQuickAdd={handleQuickAdd}
                    />
                    <RelatedModelSection
                      title={t('builder.modelExplorer.referenceRelations')}
                      items={splitRelated.references}
                      addedModelIds={addedModelIds}
                      onNavigate={navigateToModel}
                      onQuickAdd={handleQuickAdd}
                    />
                  </>
                )}
              </div>
            </>
          )}
        </main>
      </div>
    </>
  )
}

export function ModelExplorerDialog({
  open,
  onOpenChange,
  ...props
}: ModelExplorerDialogProps) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="flex h-[min(720px,calc(100vh-2rem))] max-h-[calc(100vh-2rem)] w-[min(1080px,calc(100vw-2rem))] max-w-none flex-col gap-0 overflow-hidden p-0 sm:max-w-none">
        {open ? (
          <ModelExplorerContent
            key={`${props.targetLayerLabel}:${props.sourceModelIds.join(',')}`}
            {...props}
            onOpenChange={onOpenChange}
          />
        ) : null}
      </DialogContent>
    </Dialog>
  )
}
