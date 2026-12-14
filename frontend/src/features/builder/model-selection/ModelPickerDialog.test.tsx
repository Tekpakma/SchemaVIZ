/** @vitest-environment jsdom */

import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import type { ModelInfoShort } from '@/api/contracts'
import { ModelExplorerDialog } from './ModelPickerDialog'

vi.mock('@tanstack/react-query', async (importOriginal) => ({
  ...(await importOriginal()),
  useQuery: (options: { queryKey: string[] }) => {
    const modelName = options.queryKey.at(-1)
    return {
      data: {
        relations:
          modelName === 'server'
            ? [
                {
                  name: 'environment',
                  displayLabel: 'Hosting Environment',
                  preferred: true,
                  relatedModel: 'infra.environment',
                  relatedName: 'servers',
                  reverse: false,
                  type: 'ForeignKey',
                },
              ]
            : [],
      },
      isError: false,
      isFetching: false,
    }
  },
}))

vi.mock('react-i18next', () => ({
  useTranslation: () => ({
    t: (key: string, values?: Record<string, string | number>) => {
      const labels: Record<string, string> = {
        'builder.modelExplorer.addToLayer': `Add to ${values?.layer}`,
        'builder.modelExplorer.allModels': `All (${values?.count})`,
        'builder.modelExplorer.alreadyAdded': 'Added',
        'builder.modelExplorer.back': 'Back',
        'builder.modelExplorer.containsRelations': 'Contains / Has many (1 → N)',
        'builder.modelExplorer.coreModels': `Core (${values?.count})`,
        'builder.modelExplorer.description': 'Explore relations first.',
        'builder.modelExplorer.directRelations': 'Direct relations',
        'builder.modelExplorer.exploreFrom': 'Explore from',
        'builder.modelExplorer.forward': 'outgoing',
        'builder.modelExplorer.loadingRelations': 'Loading relations',
        'builder.modelExplorer.noRelations': 'No relations',
        'builder.modelExplorer.noSearchResults': 'No results',
        'builder.modelExplorer.noSelection': 'Select a model',
        'builder.modelExplorer.preferred': 'Recommended',
        'builder.modelExplorer.quickAdd': `Quick-add ${values?.model}`,
        'builder.modelExplorer.referenceRelations': 'References / Uses (N → 1)',
        'builder.modelExplorer.relationsError': 'Relation error',
        'builder.modelExplorer.reverse': 'incoming',
        'builder.modelExplorer.search': 'Search models',
        'builder.modelExplorer.selectHint': 'Select a model to explore.',
        'builder.modelExplorer.targetLayer': `Target: ${values?.layer}`,
        'builder.modelExplorer.title': 'Model explorer',
      }
      return labels[key] ?? key
    },
  }),
}))

const models: ModelInfoShort[] = [
  {
    abstract: false,
    appLabel: 'infra',
    appVerboseName: 'Infrastructure',
    category: 'Compute',
    dbTable: 'infra_server',
    description: 'OS virtual machine running workloads.',
    displayName: 'Compute Host',
    managed: true,
    modelName: 'server',
    tier: 'core',
    verboseName: 'Server',
    verboseNamePlural: 'Servers',
  },
  {
    abstract: false,
    appLabel: 'infra',
    appVerboseName: 'Infrastructure',
    category: 'Organization',
    dbTable: 'infra_environment',
    displayName: 'Deployment Environment',
    managed: true,
    modelName: 'environment',
    tier: 'core',
    verboseName: 'Environment',
    verboseNamePlural: 'Environments',
  },
  {
    abstract: false,
    appLabel: 'infra',
    appVerboseName: 'Infrastructure',
    category: 'Network',
    dbTable: 'infra_nw_port',
    displayName: 'Network Interface',
    managed: true,
    modelName: 'nw_port',
    tier: 'advanced',
    verboseName: 'nw_port',
    verboseNamePlural: 'nw_ports',
  },
]

describe('ModelExplorerDialog', () => {
  afterEach(() => cleanup())

  it('explores a related model with readable labels before explicitly adding it', () => {
    const onPickModel = vi.fn()

    render(
      <ModelExplorerDialog
        addedModelIds={new Set(['infra.server'])}
        models={models}
        open
        sourceModelIds={['infra.server']}
        targetLayerLabel="L2"
        onOpenChange={vi.fn()}
        onPickModel={onPickModel}
      />,
    )

    // Shows human display names, category sections, description, and preferred relation label
    expect(screen.getByText('OS virtual machine running workloads.')).toBeTruthy()
    expect(screen.getByText('Hosting Environment')).toBeTruthy()
    expect(screen.getByText('Recommended')).toBeTruthy()

    fireEvent.click(
      screen.getByRole('button', {
        name: /Deployment Environment.*Hosting Environment/,
      }),
    )

    expect(onPickModel).not.toHaveBeenCalled()
    expect(screen.getByText('infra.environment')).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'Add to L2' }))

    expect(onPickModel).toHaveBeenCalledWith(models[1])
  })

  it('supports 1-click quick-add and Core vs All model filtering', () => {
    const onPickModel = vi.fn()

    render(
      <ModelExplorerDialog
        addedModelIds={new Set(['infra.server'])}
        models={models}
        open
        sourceModelIds={['infra.server']}
        targetLayerLabel="L2"
        onOpenChange={vi.fn()}
        onPickModel={onPickModel}
      />,
    )

    // Advanced model is hidden in Core view by default
    expect(screen.queryByText('Network Interface')).toBeNull()

    // Switching to All reveals advanced models
    fireEvent.click(screen.getByRole('button', { name: 'All (3)' }))
    expect(screen.getByText('Network Interface')).toBeTruthy()

    // Quick-add adds related model in 1 click without navigating first
    fireEvent.click(
      screen.getByRole('button', { name: 'Quick-add Deployment Environment' }),
    )
    expect(onPickModel).toHaveBeenCalledWith(models[1])
  })
})
