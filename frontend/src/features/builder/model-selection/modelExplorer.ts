import * as R from 'remeda'

import type { ModelInfoShort, RelationInfo } from '@/api/contracts'
import { toModelId } from '@/features/lexical/dataReference/modelUtils'
import type { RecipeLayer, RecipeModel } from '../types'

export type ExplorerRelationDirection = 'forward' | 'reverse'

export interface ExplorerRelation {
  direction: ExplorerRelationDirection
  name: string
  displayLabel?: string | null
  preferred: boolean
  type: string
}

export interface RelatedExplorerModel {
  model: ModelInfoShort
  modelId: string
  relations: ExplorerRelation[]
  hasPreferred: boolean
}

export function getSchemaModelId(
  model: Pick<ModelInfoShort, 'appLabel' | 'modelName'>,
) {
  return toModelId(model.appLabel, model.modelName)
}

/** SchemaVIZ display label (never mutating Django's `_meta.verbose_name`). */
export function getModelDisplayLabel(
  model: Pick<ModelInfoShort, 'displayName' | 'verboseName' | 'modelName'>,
): string {
  return model.displayName?.trim() || model.verboseName || model.modelName
}

/** Domain category when configured, otherwise falls back to the Django app label. */
export function getModelCategoryLabel(
  model: Pick<ModelInfoShort, 'category' | 'appVerboseName' | 'appLabel'>,
): string {
  return model.category?.trim() || model.appVerboseName || model.appLabel
}

export function indexExplorerModels(models: ModelInfoShort[]) {
  return new Map(models.map((model) => [getSchemaModelId(model), model]))
}

export function groupRelatedExplorerModels(
  relations: RelationInfo[],
  modelIndex: ReadonlyMap<string, ModelInfoShort>,
): RelatedExplorerModel[] {
  const grouped = new Map<string, RelatedExplorerModel>()

  for (const relation of relations) {
    const modelId = relation.relatedModel.toLowerCase()
    const model = modelIndex.get(modelId)
    if (!model) continue

    const entry = grouped.get(modelId) ?? {
      model,
      modelId,
      relations: [],
      hasPreferred: false,
    }
    const preferred = Boolean(relation.preferred)
    if (preferred) entry.hasPreferred = true
    entry.relations.push({
      direction: relation.reverse ? 'reverse' : 'forward',
      name: relation.name,
      displayLabel: relation.displayLabel ?? null,
      preferred,
      type: relation.type,
    })
    grouped.set(modelId, entry)
  }

  for (const entry of grouped.values()) {
    entry.relations.sort(
      (a, b) => Number(b.preferred) - Number(a.preferred) || a.name.localeCompare(b.name),
    )
  }

  return R.sortBy(
    [...grouped.values()],
    (entry) => (entry.hasPreferred ? 0 : 1),
    (entry) => getModelCategoryLabel(entry.model),
    (entry) => getModelDisplayLabel(entry.model),
  )
}

/**
 * Splits related models into two intuitive architectural buckets:
 * - `contains`: reverse relations or M2Ms (1 → N: "what lives inside / hangs off this")
 * - `references`: forward FK / O2O relations (N → 1: "what this points to / uses")
 */
export function splitRelatedExplorerModels(
  related: RelatedExplorerModel[],
): {
  contains: RelatedExplorerModel[]
  references: RelatedExplorerModel[]
} {
  const contains: RelatedExplorerModel[] = []
  const references: RelatedExplorerModel[] = []

  for (const item of related) {
    const isCollection = item.relations.some(
      (rel) => rel.direction === 'reverse' || rel.type === 'ManyToManyField',
    )
    if (isCollection) {
      contains.push(item)
    } else {
      references.push(item)
    }
  }

  return { contains, references }
}

/**
 * Finds the closest populated layer before the target. A global add creates a
 * layer after the current outline, so its source is the last populated layer.
 */
export function getExplorerSourceModels(
  layers: RecipeLayer[],
  models: RecipeModel[],
  targetLayerId: string | null,
): RecipeModel[] {
  const targetIndex = targetLayerId
    ? layers.findIndex((layer) => layer.id === targetLayerId)
    : layers.length
  const startIndex = targetIndex < 0 ? layers.length - 1 : targetIndex - 1

  for (let index = startIndex; index >= 0; index -= 1) {
    const layerId = layers[index]?.id
    const layerModels = models.filter((model) => model.layerId === layerId)
    if (layerModels.length > 0) return layerModels
  }

  return []
}
