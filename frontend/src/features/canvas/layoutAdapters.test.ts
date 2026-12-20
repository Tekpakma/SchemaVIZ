import { describe, expect, it } from 'vitest'
import type { ElkNode } from 'elkjs/lib/elk-api'

import {
  createFallbackEdgeRoute,
  createCanvasLayoutInputFromGraph,
  createElkGraph,
  createGraphLayoutResult,
  createSchemaCanvasGraph,
  getCanvasFlowDirection,
} from './layoutAdapters'
import type {
  CanvasEditableNode,
  CanvasEdge,
  CanvasGroupLayoutPolicy,
  CanvasNode,
} from './model/types'

const baseNode = {
  kind: 'editable',
  shape: 'box',
  layoutMode: 'auto',
  appLabel: 'inventory',
  modelName: 'product',
  lexicalJson: '',
  html: '',
  contentHeight: 0,
  version: 1,
} satisfies Pick<
  CanvasEditableNode,
  | 'kind'
  | 'appLabel'
  | 'contentHeight'
  | 'html'
  | 'layoutMode'
  | 'lexicalJson'
  | 'modelName'
  | 'shape'
  | 'version'
>

describe('layoutAdapters', () => {
  it('derives flow direction from ELK layout options', () => {
    expect(getCanvasFlowDirection()).toBe('LR')
    expect(getCanvasFlowDirection('BT')).toBe('BT')
    expect(getCanvasFlowDirection(undefined, { 'elk.direction': 'LEFT' })).toBe(
      'RL',
    )
    expect(getCanvasFlowDirection(undefined, { 'elk.direction': 'DOWN' })).toBe(
      'TB',
    )
    expect(getCanvasFlowDirection(undefined, { 'elk.direction': 'UP' })).toBe(
      'BT',
    )
  })

  it('creates ELK children and edges from flat canvas state', () => {
    const nodes: Array<CanvasNode> = [
      {
        ...baseNode,
        id: 'a',
        x: 0,
        y: 0,
        width: 100,
        height: 80,
      },
      {
        ...baseNode,
        id: 'b',
        x: 200,
        y: 0,
        width: 100,
        height: 80,
      },
    ]
    const edges: Array<CanvasEdge> = [
      {
        id: 'a-b',
        sourceNodeId: 'a',
        targetNodeId: 'b',
        kind: 'default',
      },
    ]

    const graph = createElkGraph(
      createCanvasLayoutInputFromGraph({ nodes, edges }, 'LR'),
    )

    expect(graph.children?.map((node) => node.id)).toEqual(['a', 'b'])
    expect(graph.layoutOptions?.['elk.direction']).toBe('RIGHT')
    expect(graph.children?.[0]?.layoutOptions).toEqual({
      'org.eclipse.elk.portConstraints': 'FIXED_SIDE',
    })
    expect(graph.children?.[0]?.ports?.map((port) => port.id)).toEqual([
      'a:port:LEFT',
      'a:port:RIGHT',
      'a:port:TOP',
      'a:port:BOTTOM',
    ])
    expect(graph.edges).toEqual([
      {
        id: 'a-b',
        sources: ['a:port:RIGHT'],
        targets: ['b:port:LEFT'],
      },
    ])
  })

  it('maps explicit flow direction to ELK direction independent of layout options', () => {
    const nodes: Array<CanvasNode> = [
      {
        ...baseNode,
        id: 'a',
        x: 0,
        y: 0,
        width: 100,
        height: 80,
      },
      {
        ...baseNode,
        id: 'b',
        x: 0,
        y: 200,
        width: 100,
        height: 80,
      },
    ]
    const edges: Array<CanvasEdge> = [
      {
        id: 'a-b',
        sourceNodeId: 'a',
        targetNodeId: 'b',
        kind: 'default',
      },
    ]

    const graph = createElkGraph(
      createCanvasLayoutInputFromGraph({ nodes, edges }, 'TB', {
        'elk.direction': 'LEFT',
      }),
    )

    expect(graph.layoutOptions?.['elk.direction']).toBe('DOWN')
    expect(graph.edges).toEqual([
      {
        id: 'a-b',
        sources: ['a:port:BOTTOM'],
        targets: ['b:port:TOP'],
      },
    ])
  })

  it('omits ancestor-descendant containment edges from ELK layout input', () => {
    const nodes: Array<CanvasNode> = [
      {
        id: 'group',
        kind: 'group',
        shape: 'group',
        layoutMode: 'auto',
        x: 0,
        y: 0,
        width: 220,
        height: 160,
        lexicalJson: '',
        html: '',
        contentHeight: 0,
        version: 1,
      },
      {
        ...baseNode,
        id: 'child',
        parentGroupId: 'group',
        x: 0,
        y: 0,
        width: 100,
        height: 80,
      },
    ]
    const edges: Array<CanvasEdge> = [
      {
        id: 'group-child',
        sourceNodeId: 'group',
        targetNodeId: 'child',
        kind: 'default',
      },
    ]

    const graph = createElkGraph(
      createCanvasLayoutInputFromGraph({ nodes, edges }, 'LR'),
    )

    expect(graph.edges).toEqual([])
  })

  it('delegates group child layout to ELK via SEPARATE_CHILDREN + rectpacking', () => {
    const childNodes: Array<CanvasNode> = Array.from(
      { length: 5 },
      (_, index) => ({
        ...baseNode,
        id: `child-${index + 1}`,
        parentGroupId: 'group',
        x: 0,
        y: 0,
        width: 100,
        height: 80,
      }),
    )
    const nodes: Array<CanvasNode> = [
      {
        id: 'group',
        kind: 'group',
        shape: 'group',
        layoutMode: 'auto',
        x: 0,
        y: 0,
        width: 220,
        height: 160,
        lexicalJson: '',
        html: '',
        contentHeight: 0,
        version: 1,
      },
      ...childNodes,
    ]

    const graph = createElkGraph(
      createCanvasLayoutInputFromGraph({ nodes, edges: [] }, 'LR'),
    )
    const group = graph.children?.[0]

    // Group sizing is now ELK's job — we don't preset width/height so ELK
    // computes them from the rectpacking pass during layout.
    expect(group).toMatchObject({
      id: 'group',
      layoutOptions: {
        'elk.algorithm': 'rectpacking',
        'elk.hierarchyHandling': 'SEPARATE_CHILDREN',
        'elk.aspectRatio': '1.35',
      },
    })
    expect(group?.width).toBeUndefined()
    expect(group?.height).toBeUndefined()
    expect(group?.children?.map((child) => child.id)).toEqual([
      'child-1',
      'child-2',
      'child-3',
      'child-4',
      'child-5',
    ])
  })

  it('uses layered algorithm when group children have internal edges', () => {
    const childNodes: Array<CanvasNode> = Array.from(
      { length: 3 },
      (_, index) => ({
        ...baseNode,
        id: `child-${index + 1}`,
        parentGroupId: 'group',
        x: 0,
        y: 0,
        width: 100,
        height: 80,
      }),
    )
    const nodes: Array<CanvasNode> = [
      {
        id: 'group',
        kind: 'group',
        shape: 'group',
        layoutMode: 'auto',
        x: 0,
        y: 0,
        width: 220,
        height: 160,
        lexicalJson: '',
        html: '',
        contentHeight: 0,
        version: 1,
      },
      ...childNodes,
    ]
    const internalEdge: CanvasEdge = {
      id: 'child-1-child-2',
      sourceNodeId: 'child-1',
      targetNodeId: 'child-2',
      kind: 'relation',
    }

    const graph = createElkGraph(
      createCanvasLayoutInputFromGraph({ nodes, edges: [internalEdge] }, 'LR'),
    )
    const group = graph.children?.[0]

    expect(group?.layoutOptions).toMatchObject({
      'elk.algorithm': 'layered',
      'elk.hierarchyHandling': 'SEPARATE_CHILDREN',
    })
  })

  it('creates fallback routes from flow-direction-based default sides', () => {
    const nodes: Record<string, CanvasNode> = {
      source: {
        ...baseNode,
        id: 'source',
        x: 0,
        y: 0,
        width: 100,
        height: 80,
      },
      target: {
        ...baseNode,
        id: 'target',
        x: 0,
        y: 200,
        width: 100,
        height: 80,
      },
    }
    const edge: CanvasEdge = {
      id: 'source-target',
      sourceNodeId: 'source',
      targetNodeId: 'target',
      kind: 'default',
    }

    expect(
      createFallbackEdgeRoute(edge, nodes, 'TB', { 'elk.direction': 'LEFT' }),
    ).toEqual([
      { x: 50, y: 80 },
      { x: 50, y: 140 },
      { x: 50, y: 200 },
    ])
  })

  it('prefers explicit edge port sides over flow defaults', () => {
    const nodes: Record<string, CanvasNode> = {
      source: {
        ...baseNode,
        id: 'source',
        x: 0,
        y: 0,
        width: 100,
        height: 80,
      },
      target: {
        ...baseNode,
        id: 'target',
        x: 200,
        y: 200,
        width: 100,
        height: 80,
      },
    }
    const edge: CanvasEdge = {
      id: 'source-target',
      sourceNodeId: 'source',
      targetNodeId: 'target',
      kind: 'default',
      sourcePort: {
        side: 'BOTTOM',
      },
      targetPort: {
        side: 'TOP',
      },
    }

    expect(createFallbackEdgeRoute(edge, nodes)).toEqual([
      { x: 50, y: 80 },
      { x: 150, y: 80 },
      { x: 150, y: 200 },
      { x: 250, y: 200 },
    ])
  })

  it('distributes explicit ports across side lanes when slots are assigned', () => {
    const nodes: Record<string, CanvasNode> = {
      source: {
        ...baseNode,
        id: 'source',
        x: 0,
        y: 0,
        width: 100,
        height: 90,
      },
      target: {
        ...baseNode,
        id: 'target',
        x: 200,
        y: 0,
        width: 100,
        height: 90,
      },
    }
    const edge: CanvasEdge = {
      id: 'source-target',
      sourceNodeId: 'source',
      targetNodeId: 'target',
      kind: 'default',
      sourcePort: {
        side: 'RIGHT',
        slot: 0,
        slotCount: 2,
      },
      targetPort: {
        side: 'LEFT',
        slot: 1,
        slotCount: 2,
      },
    }

    expect(createFallbackEdgeRoute(edge, nodes)).toEqual([
      { x: 100, y: 30 },
      { x: 150, y: 30 },
      { x: 150, y: 60 },
      { x: 200, y: 60 },
    ])
  })

  it('accumulates compound node offsets from ELK output', () => {
    const laidOutGraph: ElkNode = {
      id: 'root',
      children: [
        {
          id: 'group',
          x: 40,
          y: 60,
          width: 300,
          height: 220,
          children: [
            {
              id: 'child',
              x: 24,
              y: 36,
              width: 120,
              height: 80,
            },
          ],
        },
      ],
      edges: [
        {
          id: 'edge',
          sources: ['child'],
          targets: ['target'],
          sections: [
            {
              id: 'section',
              startPoint: { x: 164, y: 136 },
              bendPoints: [{ x: 220, y: 136 }],
              endPoint: { x: 220, y: 300 },
            },
          ],
        },
      ],
    }

    expect(createGraphLayoutResult(laidOutGraph)).toEqual({
      nodeFrames: [
        {
          id: 'group',
          x: 40,
          y: 60,
          width: 300,
          height: 220,
        },
        {
          id: 'child',
          x: 64,
          y: 96,
          width: 120,
          height: 80,
        },
      ],
      edgeRoutes: [
        {
          id: 'edge',
          points: [
            { x: 184, y: 136 },
            { x: 220, y: 136 },
            { x: 220, y: 300 },
          ],
        },
      ],
    })
  })

  it('preserves ELK edge label positions as canvas label points', () => {
    const laidOutGraph: ElkNode = {
      id: 'root',
      edges: [
        {
          id: 'edge',
          sources: ['source'],
          targets: ['target'],
          labels: [
            {
              id: 'edge:label',
              text: 'relates',
              x: 150,
              y: 88,
              width: 30,
              height: 14,
            },
          ],
          sections: [
            {
              id: 'section',
              startPoint: { x: 100, y: 100 },
              endPoint: { x: 240, y: 100 },
            },
          ],
        },
      ],
    }

    expect(createGraphLayoutResult(laidOutGraph).edgeRoutes).toEqual([
      {
        id: 'edge',
        labelPoint: { x: 165, y: 95 },
        points: [
          { x: 100, y: 100 },
          { x: 240, y: 100 },
        ],
      },
    ])
  })

  it('omits unused fixed-side ports on compound groups without direct edges to avoid ELK INCLUDE_CHILDREN crashes', () => {
    const groupNode: CanvasNode = {
      id: 'bg',
      kind: 'group',
      shape: 'group',
      layoutMode: 'auto',
      x: 0,
      y: 0,
      width: 220,
      height: 120,
      lexicalJson: '',
      html: '',
      contentHeight: 38,
      groupLayout: { strategy: 'nested' },
      version: 1,
    }
    const appGroup: CanvasNode = {
      ...groupNode,
      id: 'app',
      parentGroupId: 'bg',
    }
    const serverNode: CanvasNode = {
      id: 'srv',
      kind: 'generation',
      shape: 'box',
      layoutMode: 'auto',
      parentGroupId: 'app',
      x: 0,
      y: 0,
      width: 164,
      height: 98,
      lexicalJson: '',
      html: '',
      contentHeight: 0,
      version: 1,
    }
    const flavorNode: CanvasNode = {
      ...serverNode,
      id: 'flv',
      parentGroupId: undefined,
    }
    const elkGraph = createElkGraph({
      nodesById: {
        bg: groupNode,
        app: appGroup,
        srv: serverNode,
        flv: flavorNode,
      },
      nodeOrder: ['bg', 'app', 'srv', 'flv'],
      childIdsByGroupId: { bg: ['app'], app: ['srv'] },
      edgesById: {
        e1: {
          id: 'e1',
          sourceNodeId: 'srv',
          targetNodeId: 'flv',
          kind: 'default',
        },
      },
      edgeOrder: ['e1'],
      flowDirection: 'LR',
    })

    const bgElk = elkGraph.children?.find((c) => c.id === 'bg')
    const appElk = bgElk?.children?.find((c) => c.id === 'app')
    const srvElk = appElk?.children?.find((c) => c.id === 'srv')
    expect(bgElk?.ports).toBeUndefined()
    expect(appElk?.ports).toBeUndefined()
    expect(srvElk?.ports?.length).toBeGreaterThan(0)
  })

  it('separates edge-free infrastructure zones left and edge-bearing apps right inside nested containers', () => {
    const baseGroup: CanvasNode = {
      id: 'bg',
      kind: 'group',
      shape: 'group',
      layoutMode: 'auto',
      x: 0,
      y: 0,
      width: 220,
      height: 120,
      lexicalJson: '',
      html: '',
      contentHeight: 40,
      groupLayout: { strategy: 'nested' },
      version: 1,
    }
    const netGroup: CanvasNode = {
      ...baseGroup,
      id: 'net',
      parentGroupId: 'bg',
      groupLayout: { strategy: 'auto' },
    }
    const appGroup: CanvasNode = {
      ...baseGroup,
      id: 'app',
      parentGroupId: 'bg',
      groupLayout: { strategy: 'nested' },
    }
    const leafBase: CanvasNode = {
      id: 'sub',
      kind: 'generation',
      shape: 'box',
      layoutMode: 'auto',
      parentGroupId: 'net',
      x: 0,
      y: 0,
      width: 228,
      height: 56,
      lexicalJson: '',
      html: '',
      contentHeight: 0,
      version: 1,
    }
    const srvNode: CanvasNode = { ...leafBase, id: 'srv', parentGroupId: 'app' }
    const flvNode: CanvasNode = {
      ...leafBase,
      id: 'flv',
      parentGroupId: undefined,
    }

    const elkGraph = createElkGraph({
      nodesById: {
        bg: baseGroup,
        net: netGroup,
        app: appGroup,
        sub: leafBase,
        srv: srvNode,
        flv: flvNode,
      },
      nodeOrder: ['bg', 'net', 'sub', 'app', 'srv', 'flv'],
      childIdsByGroupId: { bg: ['net', 'app'], net: ['sub'], app: ['srv'] },
      edgesById: {
        e1: {
          id: 'e1',
          sourceNodeId: 'srv',
          targetNodeId: 'flv',
          kind: 'default',
        },
      },
      edgeOrder: ['e1'],
      flowDirection: 'LR',
    })

    const bgElk = elkGraph.children?.find((c) => c.id === 'bg')
    const netElk = bgElk?.children?.find((c) => c.id === 'net')
    const appElk = bgElk?.children?.find((c) => c.id === 'app')
    expect(netElk?.x).toBe(0)
    expect(appElk?.x).toBe(600)
    expect(netElk?.layoutOptions?.['elk.aspectRatio']).toBe('0.72')
  })

  it('ignores placeholder ELK edge label positions so route midpoint fallback can render labels', () => {
    const laidOutGraph: ElkNode = {
      id: 'root',
      edges: [
        {
          id: 'edge',
          sources: ['source'],
          targets: ['target'],
          labels: [
            {
              id: 'edge:label',
              text: 'relates',
              x: 0,
              y: 0,
              width: 30,
              height: 14,
            },
          ],
          sections: [
            {
              id: 'section',
              startPoint: { x: 100, y: 100 },
              endPoint: { x: 240, y: 100 },
            },
          ],
        },
      ],
    }

    expect(createGraphLayoutResult(laidOutGraph).edgeRoutes).toEqual([
      {
        id: 'edge',
        points: [
          { x: 100, y: 100 },
          { x: 240, y: 100 },
        ],
      },
    ])
  })

  it('clips edge route endpoints to node boundaries', () => {
    const laidOutGraph: ElkNode = {
      id: 'root',
      children: [
        {
          id: 'source',
          x: 40,
          y: 60,
          width: 100,
          height: 80,
        },
        {
          id: 'target',
          x: 240,
          y: 60,
          width: 100,
          height: 80,
        },
      ],
      edges: [
        {
          id: 'edge',
          sources: ['source'],
          targets: ['target'],
          sections: [
            {
              id: 'section',
              startPoint: { x: 90, y: 100 },
              bendPoints: [{ x: 160, y: 100 }],
              endPoint: { x: 290, y: 100 },
            },
          ],
        },
      ],
    }

    expect(createGraphLayoutResult(laidOutGraph).edgeRoutes).toEqual([
      {
        id: 'edge',
        points: [
          { x: 140, y: 100 },
          { x: 160, y: 100 },
          { x: 240, y: 100 },
        ],
      },
    ])
  })

  it('shifts routes ELK reports relative to a containing group into canvas space', () => {
    // With INCLUDE_CHILDREN an edge between two children of the same group
    // is re-homed to that group and its section is relative to the group.
    const laidOutGraph: ElkNode = {
      id: 'root',
      children: [
        {
          id: 'group',
          x: 100,
          y: 50,
          width: 300,
          height: 200,
          children: [
            { id: 'a', x: 20, y: 40, width: 60, height: 40 },
            { id: 'b', x: 200, y: 40, width: 60, height: 40 },
          ],
        },
      ],
      edges: [
        {
          id: 'edge',
          sources: ['a'],
          targets: ['b'],
          container: 'group',
          sections: [
            {
              id: 'section',
              startPoint: { x: 80, y: 60 },
              endPoint: { x: 200, y: 60 },
            },
          ],
        },
      ],
    }

    expect(createGraphLayoutResult(laidOutGraph).edgeRoutes).toEqual([
      {
        id: 'edge',
        points: [
          { x: 180, y: 110 },
          { x: 300, y: 110 },
        ],
      },
    ])
  })

  it('adapts schema graph groups, model nodes, and relation kinds', () => {
    const graph = createSchemaCanvasGraph({
      schemaHash: 'hash',
      groups: [{ id: 'inventory', name: 'inventory' }],
      nodes: [
        {
          id: 'inventory.Product',
          name: 'Product',
          group: 'inventory',
          isProxy: false,
          isAbstract: false,
          primaryKey: 'id',
          appLabel: 'inventory',
          modelName: 'product',
          fields: [['id', 'AutoField']],
        },
        {
          id: 'inventory.Category',
          name: 'Category',
          group: 'inventory',
          isProxy: false,
          isAbstract: false,
          primaryKey: 'id',
          appLabel: 'inventory',
          modelName: 'category',
          fields: [['id', 'AutoField']],
        },
      ],
      edges: [
        {
          source: 'inventory.Product',
          target: 'inventory.Category',
          sourceField: 'category',
          isForeignKey: true,
        },
      ],
    })

    expect(graph.nodes.map((node) => node.id)).toEqual([
      'schema-group:inventory',
      'inventory.Product',
      'inventory.Category',
    ])
    expect(graph.nodes[1]?.parentGroupId).toBe('schema-group:inventory')
    expect(graph.nodes[0]?.html).toContain('inventory')
    expect(graph.nodes[0]?.contentHeight).toBeGreaterThan(0)
    expect(graph.edges[0]).toMatchObject({
      sourceNodeId: 'inventory.Product',
      targetNodeId: 'inventory.Category',
      kind: 'foreign-key',
      label: 'category',
    })
  })

  it('decomposes large self-contained nested containers into a balanced multi-column grid with exact canvas-space edge routes', async () => {
    const { default: ELK } = await import('elkjs')
    const elk = new ELK()

    const nodesById: Record<string, CanvasNode> = {}
    const nodeOrder: Array<string> = []
    const childIdsByGroupId: Record<string, Array<string>> = {}
    const edgesById: Record<string, CanvasEdge> = {}
    const edgeOrder: Array<string> = []

    const addNode = (node: CanvasNode) => {
      nodesById[node.id] = node
      nodeOrder.push(node.id)
      if (node.parentGroupId) {
        const list = childIdsByGroupId[node.parentGroupId] ?? []
        list.push(node.id)
        childIdsByGroupId[node.parentGroupId] = list
      }
    }

    const baseGroup = (
      id: string,
      strategy: 'nested' | 'auto',
      parentGroupId?: string,
    ): CanvasNode => ({
      id,
      kind: 'group',
      shape: 'group',
      layoutMode: 'auto',
      ...(parentGroupId ? { parentGroupId } : {}),
      x: 0,
      y: 0,
      width: 220,
      height: 120,
      lexicalJson: '',
      html: '',
      contentHeight: 36,
      groupLayout: { strategy },
      version: 1,
    })

    const leaf = (
      id: string,
      parentGroupId: string,
      width = 148,
      height = 84,
    ): CanvasNode => ({
      id,
      kind: 'generation',
      shape: 'box',
      layoutMode: 'auto',
      parentGroupId,
      x: 0,
      y: 0,
      width,
      height,
      lexicalJson: '',
      html: '',
      contentHeight: 0,
      version: 1,
    })

    addNode(baseGroup('tenant', 'nested'))
    addNode(baseGroup('net', 'auto', 'tenant'))
    for (let s = 0; s < 10; s += 1) {
      addNode(leaf(`subnet_${s}`, 'net', 224, 46))
    }
    addNode(leaf('lb', 'tenant'))

    for (let i = 0; i < 20; i += 1) {
      addNode(baseGroup(`app_${i}`, 'auto', 'tenant'))
      addNode(leaf(`svc_${i}`, `app_${i}`))
      addNode(baseGroup(`stk_${i}`, 'auto', 'tenant'))
      addNode(leaf(`srv_${i}`, `stk_${i}`))
      const edgeId = `e_${i}`
      edgesById[edgeId] = {
        id: edgeId,
        sourceNodeId: `svc_${i}`,
        targetNodeId: `srv_${i}`,
        kind: 'default',
      }
      edgeOrder.push(edgeId)
    }

    const elkGraph = createElkGraph({
      nodesById,
      nodeOrder,
      childIdsByGroupId,
      edgesById,
      edgeOrder,
      flowDirection: 'LR',
    })
    const laidOut = await elk.layout(elkGraph)
    const result = createGraphLayoutResult(laidOut)

    // No virtual layout containers leak into returned canvas node frames.
    expect(
      result.nodeFrames.some((frame) => frame.id.startsWith('__elk_layout__:')),
    ).toBe(false)

    const framesById = Object.fromEntries(
      result.nodeFrames.map((frame) => [frame.id, frame]),
    )
    const tenantFrame = framesById['tenant']
    expect(tenantFrame).toBeDefined()
    const aspect = (tenantFrame?.width ?? 0) / (tenantFrame?.height ?? 1)
    expect(aspect).toBeGreaterThan(1.0)
    expect(aspect).toBeLessThan(2.4)

    // Standalone compact items (e.g. LB) stack cleanly below large zones like `net`
    // within the same column width rather than floating off to the side.
    const netFrame = framesById['net']
    const lbFrame = framesById['lb']
    expect(netFrame).toBeDefined()
    expect(lbFrame).toBeDefined()
    expect(lbFrame!.y).toBeGreaterThanOrEqual(netFrame!.y + netFrame!.height)
    expect(lbFrame!.x).toBeLessThan(netFrame!.x + netFrame!.width)

    // Independent App->Stack components are distributed across multiple columns.
    const appColumns = new Set(
      Array.from({ length: 20 }, (_, i) =>
        Math.round((framesById[`app_${i}`]?.x ?? 0) / 50),
      ),
    )
    expect(appColumns.size).toBeGreaterThanOrEqual(3)

    // Every edge route starts near its real source frame and ends near its real target frame.
    expect(result.edgeRoutes).toHaveLength(20)
    for (let i = 0; i < 20; i += 1) {
      const route = result.edgeRoutes.find((r) => r.id === `e_${i}`)
      const src = framesById[`svc_${i}`]
      const tgt = framesById[`srv_${i}`]
      expect(route?.points.length).toBeGreaterThanOrEqual(2)
      const first = route!.points[0]!
      const last = route!.points[route!.points.length - 1]!
      expect(Math.abs(first.x - (src!.x + src!.width))).toBeLessThanOrEqual(2)
      expect(Math.abs(last.x - tgt!.x)).toBeLessThanOrEqual(2)
      expect(first.y).toBeGreaterThanOrEqual(src!.y - 1)
      expect(first.y).toBeLessThanOrEqual(src!.y + src!.height + 1)
      expect(last.y).toBeGreaterThanOrEqual(tgt!.y - 1)
      expect(last.y).toBeLessThanOrEqual(tgt!.y + tgt!.height + 1)
    }
  })

  it('respects CanvasGroupLayoutPolicy packing overrides (packComponents=off, separateEdgeFree=false)', () => {
    const makeGroup = (
      id: string,
      groupLayout: CanvasGroupLayoutPolicy,
      parentGroupId?: string,
    ): CanvasNode => ({
      id,
      kind: 'group',
      shape: 'group',
      layoutMode: 'auto',
      ...(parentGroupId ? { parentGroupId } : {}),
      x: 0,
      y: 0,
      width: 200,
      height: 100,
      lexicalJson: '',
      html: '',
      contentHeight: 32,
      groupLayout,
      version: 1,
    })

    const leaf = (id: string, parentGroupId: string): CanvasNode => ({
      id,
      kind: 'generation',
      shape: 'box',
      layoutMode: 'auto',
      parentGroupId,
      x: 0,
      y: 0,
      width: 148,
      height: 84,
      lexicalJson: '',
      html: '',
      contentHeight: 0,
      version: 1,
    })

    const buildInput = (tenantPolicy: CanvasGroupLayoutPolicy) => ({
      nodesById: {
        tenant: makeGroup('tenant', { strategy: 'nested', ...tenantPolicy }),
        net: makeGroup('net', { strategy: 'auto' }, 'tenant'),
        sub: leaf('sub', 'net'),
        a1: makeGroup('a1', { strategy: 'auto' }, 'tenant'),
        s1: leaf('s1', 'a1'),
        k1: makeGroup('k1', { strategy: 'auto' }, 'tenant'),
        h1: leaf('h1', 'k1'),
        a2: makeGroup('a2', { strategy: 'auto' }, 'tenant'),
        s2: leaf('s2', 'a2'),
        k2: makeGroup('k2', { strategy: 'auto' }, 'tenant'),
        h2: leaf('h2', 'k2'),
      },
      nodeOrder: [
        'tenant',
        'net',
        'sub',
        'a1',
        's1',
        'k1',
        'h1',
        'a2',
        's2',
        'k2',
        'h2',
      ],
      childIdsByGroupId: {
        tenant: ['net', 'a1', 'k1', 'a2', 'k2'],
        net: ['sub'],
        a1: ['s1'],
        k1: ['h1'],
        a2: ['s2'],
        k2: ['h2'],
      },
      edgesById: {
        e1: {
          id: 'e1',
          sourceNodeId: 's1',
          targetNodeId: 'h1',
          kind: 'default' as const,
        },
        e2: {
          id: 'e2',
          sourceNodeId: 's2',
          targetNodeId: 'h2',
          kind: 'default' as const,
        },
      },
      edgeOrder: ['e1', 'e2'],
      flowDirection: 'LR' as const,
    })

    const disabledGraph = createElkGraph(buildInput({ packComponents: 'off' }))
    const disabledTenant = disabledGraph.children?.find(
      (c) => c.id === 'tenant',
    )
    expect(
      disabledTenant?.children?.some((c) => c.id.startsWith('__elk_layout__:')),
    ).toBe(false)
    expect(disabledGraph.edges?.length).toBe(2)

    const unseparatedGraph = createElkGraph(
      buildInput({ separateEdgeFree: false, componentAspectRatio: 2.0 }),
    )
    const unseparatedTenant = unseparatedGraph.children?.find(
      (c) => c.id === 'tenant',
    )
    expect(
      unseparatedTenant?.children?.some((c) =>
        c.id.startsWith('__elk_layout__:infra:'),
      ),
    ).toBe(false)
    expect(unseparatedTenant?.children?.some((c) => c.id === 'net')).toBe(true)
  })
  it.each([false, true])(
    'balances uneven groups with cross links = %s',
    async (linked) => {
      const { default: ELK } = await import('elkjs')
      const nodes: CanvasNode[] = []
      const group = (id: string, parentGroupId?: string) => {
        nodes.push({
          ...baseNode,
          id,
          parentGroupId,
          kind: 'group',
          shape: 'group',
          width: 380,
          height: 120,
          x: 0,
          y: 0,
          contentHeight: 36,
          styleOverrides: { groupSubtitle: 'Inventory summary'.repeat(5) },
          groupLayout: {
            strategy:
              linked && ['tenant', 'g5', 'g6'].includes(id) ? 'nested' : 'auto',
          },
        })
      }
      group('tenant')
      const counts = [5, 23, 28, 8, 24, 137, 3]
      counts.forEach((count, i) => {
        group('g' + i, 'tenant')
        for (let j = 0; j < count; j++) {
          nodes.push({
            ...baseNode,
            id: i + '-' + j,
            parentGroupId: 'g' + i,
            x: 0,
            y: 0,
            width: 168,
            height: j % 3 === 0 ? 108 : 96,
          })
        }
      })
      const edges: CanvasEdge[] = linked
        ? [
            {
              id: 'link',
              sourceNodeId: '5-0',
              targetNodeId: '6-0',
              kind: 'default',
            },
          ]
        : []
      const input = createCanvasLayoutInputFromGraph({ nodes, edges })
      const result = createGraphLayoutResult(
        await new ELK().layout(createElkGraph(input)),
      )
      const frames = new Map(result.nodeFrames.map((f) => [f.id, f]))
      const root = frames.get('tenant')!
      expect(frames.size).toBe(nodes.length)
      for (const node of nodes) {
        if (!node.parentGroupId) continue
        const parent = frames.get(node.parentGroupId)!
        const child = frames.get(node.id)!
        expect(child.x).toBeGreaterThanOrEqual(parent.x)
        expect(child.y).toBeGreaterThanOrEqual(parent.y + 36)
        expect(child.x + child.width).toBeLessThanOrEqual(
          parent.x + parent.width,
        )
        expect(child.y + child.height).toBeLessThanOrEqual(
          parent.y + parent.height,
        )
      }
      const large = frames.get('g5')!
      expect(large.width / large.height).toBeGreaterThan(0.65)
      expect(result.edgeRoutes).toHaveLength(edges.length)
      if (linked) {
        const points = result.edgeRoutes[0]!.points
        const source = frames.get('5-0')!
        expect(points[0]!.x).toBeCloseTo(source.x + source.width)
        expect(points.at(-1)!.x).toBeCloseTo(frames.get('6-0')!.x)
      }
      expect(root.width / root.height).toBeGreaterThan(0.65)
      expect(root.width / root.height).toBeLessThan(2.5)
    },
  )
})
