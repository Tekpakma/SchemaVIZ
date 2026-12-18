/**
 * Two-tier LRU cache (in-memory + localStorage) for template preview thumbnails.
 *
 * After a Konva canvas renders on the home screen, we capture a compact WebP/PNG
 * snapshot via `stage.toDataURL()` and persist it keyed by
 * `templateId:updatedAt:variant:theme`. Subsequent mounts and full page reloads
 * render a plain `<img>` immediately — avoiding ELK layout and Konva setup CPU.
 */

const MAX_MEMORY_ENTRIES = 50
const MAX_STORAGE_ENTRIES = 24
const STORAGE_PREFIX = 'schemaviz:preview:v1:'
const STORAGE_INDEX_KEY = 'schemaviz:preview:v1:__index__'

const cache = new Map<string, string>()

function getStorage(): Storage | null {
  try {
    if (typeof window === 'undefined' || !window.localStorage) return null
    return window.localStorage
  } catch {
    return null
  }
}

function readStorageIndex(storage: Storage): string[] {
  try {
    const raw = storage.getItem(STORAGE_INDEX_KEY)
    if (!raw) return []
    const parsed = JSON.parse(raw)
    return Array.isArray(parsed)
      ? parsed.filter((item): item is string => typeof item === 'string')
      : []
  } catch {
    return []
  }
}

function writeStorageIndex(storage: Storage, keys: string[]): void {
  try {
    storage.setItem(STORAGE_INDEX_KEY, JSON.stringify(keys))
  } catch {
    // Ignore storage quota errors
  }
}

export function getPreviewCacheKey(
  templateId: string,
  updatedAt: string,
  variant: string,
  theme = 'default',
): string {
  return `${templateId}:${updatedAt}:${variant}:${theme}`
}

export function getCachedPreview(key: string): string | null {
  const entry = cache.get(key)
  if (entry) {
    // LRU: move to end so the most recently accessed entry survives eviction
    cache.delete(key)
    cache.set(key, entry)
    return entry
  }

  const storage = getStorage()
  if (!storage) return null
  try {
    const persisted = storage.getItem(`${STORAGE_PREFIX}${key}`)
    if (!persisted) return null
    cache.set(key, persisted)
    return persisted
  } catch {
    return null
  }
}

export function setCachedPreview(key: string, dataUrl: string): void {
  if (cache.has(key)) {
    cache.delete(key)
  } else if (cache.size >= MAX_MEMORY_ENTRIES) {
    const oldest = cache.keys().next().value
    if (oldest !== undefined) cache.delete(oldest)
  }
  cache.set(key, dataUrl)

  const storage = getStorage()
  if (!storage) return

  let index = readStorageIndex(storage).filter((existing) => existing !== key)
  index.push(key)
  while (index.length > MAX_STORAGE_ENTRIES) {
    const evicted = index.shift()
    if (evicted) {
      try {
        storage.removeItem(`${STORAGE_PREFIX}${evicted}`)
      } catch {
        // Ignore
      }
    }
  }

  // Try writing; on QuotaExceededError evict oldest entries until it fits.
  while (index.length > 0) {
    try {
      storage.setItem(`${STORAGE_PREFIX}${key}`, dataUrl)
      writeStorageIndex(storage, index)
      return
    } catch {
      const evicted = index.shift()
      if (!evicted || evicted === key) {
        writeStorageIndex(storage, index)
        return
      }
      try {
        storage.removeItem(`${STORAGE_PREFIX}${evicted}`)
      } catch {
        // Ignore
      }
    }
  }
}
