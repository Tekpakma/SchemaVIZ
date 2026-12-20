import type { ElkNode } from 'elkjs/lib/elk-api'
import type { CanvasLayoutInput } from './layout.schemas'

// Bound work across the whole tree, including virtual ELK containers.
const MAX_CHILDREN_VISITED = 4096
const TARGET = 1.5

// The longest scaled side determines fit-to-screen zoom. Penalize wasted
// area too, so a square with lots of whitespace cannot win on ratio alone.
function cost(width: number, height: number) {
  return Math.max(width / TARGET, height) ** 2 + (width * height) / TARGET
}

function stretched(width: number, height: number) {
  return width < height * 0.65 || width > height * 3
}

/** Try a bounded shelf layout on the measured rectangles, without rerouting.
 * ELK stores each component's routes relative to its own container. Stop at
 * the first container with edges so its entire drawing moves as one unit.
 */
export function balanceLayout(
  root: ElkNode,
  input: CanvasLayoutInput,
): ElkNode {
  if (
    input.nodeOrder.length > MAX_CHILDREN_VISITED ||
    !root.width ||
    !root.height ||
    !stretched(root.width, root.height) ||
    root.edges?.length ||
    root.layoutOptions?.['elk.algorithm'] !== 'layered'
  )
    return root

  let remaining = MAX_CHILDREN_VISITED
  function visit(node: ElkNode, depth: number): ElkNode {
    const original = node.children
    if (
      depth > 64 ||
      remaining < 0 ||
      !original?.length ||
      node.edges?.length ||
      !node.width ||
      !node.height ||
      (node !== root && node.layoutOptions?.['elk.algorithm'] !== 'rectpacking')
    )
      return node
    const model = input.nodesById[node.id]
    const policy = model?.kind === 'group' ? model.groupLayout : undefined
    if (
      policy?.packComponents === 'off' ||
      policy?.aspectRatio ||
      policy?.componentAspectRatio
    )
      return node
    remaining -= original.length
    if (remaining < 0) return node

    const children = original.map((child) => visit(child, depth + 1))
    if (
      remaining < 0 ||
      (!stretched(node.width, node.height) &&
        children.every((c, i) => c === original[i]))
    )
      return node
    // Preserve measured padding including header space. Virtual wrappers
    // need no canvas-specific knowledge.
    let left = Infinity,
      top = Infinity,
      right = 0,
      bottom = 0
    let area = 0
    const gap = Number(node.layoutOptions?.['elk.spacing.nodeNode'] ?? 28)
    if (!Number.isFinite(gap) || gap < 0) return node
    for (const [i, child] of original.entries()) {
      if (
        !child.width ||
        !child.height ||
        child.x === undefined ||
        child.y === undefined
      )
        return node
      left = Math.min(left, child.x)
      top = Math.min(top, child.y)
      right = Math.max(right, child.x + child.width)
      bottom = Math.max(bottom, child.y + child.height)
      const block = children[i]!
      area += (block.width! + gap) * (block.height! + gap)
    }
    const padX = left + Math.max(0, node.width - right)
    const padY = top + Math.max(0, node.height - bottom)
    // Score using dimensions only. Allocate positions for the winner once.
    function pack(limit: number, placed?: ElkNode[]) {
      let x = 0,
        y = 0,
        rowHeight = 0,
        used = 0
      for (const child of children) {
        if (x && x + child.width! > limit) {
          y += rowHeight + gap
          x = rowHeight = 0
        }
        placed?.push({ ...child, x: left + x, y: top + y })
        used = Math.max(used, x + child.width!)
        x += child.width! + gap
        rowHeight = Math.max(rowHeight, child.height!)
      }
      return {
        width: Math.max(used + padX, model?.width ?? 0),
        height: Math.max(y + rowHeight + padY, model?.height ?? 0),
      }
    }
    let bestLimit = 0
    let score = cost(node.width, node.height)
    for (const factor of [1, 0.8, 1.25]) {
      const limit = Math.sqrt(area * TARGET) * factor
      const { width, height } = pack(limit)
      const candidate = cost(width, height)
      if (
        candidate < score &&
        width * height <= node.width * node.height * 1.15
      ) {
        bestLimit = limit
        score = candidate
      }
    }
    if (!bestLimit) return node
    const placed: ElkNode[] = []
    return { ...node, ...pack(bestLimit, placed), children: placed }
  }
  return visit(root, 0)
}
