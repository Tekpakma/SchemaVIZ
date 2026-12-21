# SchemaVIZ architecture layout plan

**Status** — Proposed, 20 December 2026. Documentation only. Start with Phase 0.

**Decision** — Build an opt-in architecture layout engine alongside the existing ELK path. Keep the current engine as the default and rollback path until comparisons on the same inputs justify a switch. Reuse the canvas contracts, measurement, rendering, worker infrastructure and proven algorithms. Own the decisions about grouping, available space, routing and quality in SchemaVIZ.

## Problem and success criteria

The storage overview exposed two distinct failures. A single shared resource can force many siblings into a vertical rank. Packing just the disconnected cards then leaves L-shaped clusters, empty corners and a long line of connected cards. An acceptable outer aspect ratio can still hide both problems inside groups.

A reader should be able to identify the largest groups, see which resources they share and trace an individual relationship at detail zoom. The same rules must work for servers and flavors, network zones, services and unfamiliar Django models. Use graph structure, measured dimensions and explicit user intent. Never select a strategy by template slug, record ID or model name.

The first release targets automatic generated diagrams. Preserve manual geometry, explicit algorithm selections, saved recipes and the existing schema browser. Semantic zoom, aggregation and editing behavior are separate follow-ups. A layout must never silently remove records to improve a score.

## Integration boundary

| Existing code | Plan |
| --- | --- |
| [Generation preview](../frontend/src/features/builder/generationPreviewGraph.ts) and [builder](../frontend/src/features/builder/BuilderPreview.tsx) | Keep measured card sizes, group headers, parentage, edge identities and recipe intent. Capture the graph **before** ELK-specific conversions. Audit edge promotion and deduplication so both engines receive the same renderable graph. |
| [Layout input](../frontend/src/features/canvas/layout.schemas.ts) and [canvas types](../frontend/src/features/canvas/model/types.ts) | Keep `CanvasLayoutInput` in and `CanvasGraphLayoutResult` out. Return absolute node frames and per-edge points and label positions. Keep internal containers and diagnostics out of saved documents. |
| [Server functions](../frontend/src/features/canvas/layout.functions.ts), [canvas hook](../frontend/src/features/canvas/hooks/useCanvasLayout.ts) and [AI SVG](../frontend/src/features/ai/preview/renderGenerationSvg.server.ts) | Introduce one server-side dispatcher at the [layout service](../frontend/src/features/canvas/layout.server.ts). Route both server functions and the direct SVG caller through it. Keep authorization, request validation, fit-to-view and drawing in their current layers. |
| [ELK adapter](../frontend/src/features/canvas/layoutAdapters.ts), [group policies](../frontend/src/features/canvas/groupLayout.ts), [quality guard](../frontend/src/features/canvas/layoutQuality.ts) and [worker](../frontend/src/features/elk/server.ts) | Preserve the legacy path and its existing retry behavior. Reuse policy resolution and coordinate helpers where engine-neutral. Keep ELK graph construction, virtual nodes, options and port handling inside its adapter. |
| [Algorithm choices](../frontend/src/features/elk/algorithms.ts) | Keep Layered, Tree, Force and Radial working. Engine selection starts as an internal experiment setting, independent of the saved algorithm enum. |

Pin the comparison baseline to `frontend-v0.13.20` (`b0770f4`). The local `sharedTargetLayout.ts` prototype and header styling came later. Benchmark that prototype separately. Its early return in the working tree must not silently become part of the baseline. Compare geometry with identical styling first, then evaluate styling independently.

Proposed module boundary under `frontend/src/features/canvas/layout/`:

```text
dispatch.server.ts        chooses one engine, enforces budget and fallback
legacy.server.ts          delegates to the existing ELK implementation
workers/                  shared job protocol, bounded scheduler and worker entry
architecture/
  providers/              placement, packing and routing adapters with capability metadata
  normalize.ts            validates and indexes canvas input
  analyze.ts              containment, components, hubs and dependencies
  plan.ts                 per-container strategies and size alternatives
  place.ts                global coordinates, alignment and routing space
  route.ts                ports, obstacle avoidance, bundles and labels
  evaluate.ts             validity, quality and deterministic selection
benchmarks/               fixtures, replay runner, reports and gallery
```

These names describe responsibilities. Extract modules as the first working comparison needs them. Avoid a second canvas model or a second rendering stack.

## Reusable algorithm providers

**Reuse first.** The architecture engine must build, run and pass its own tests without ELK.js. Keep ELK installed in the host for existing templates, rollback and the benchmark baseline. Only the dispatcher can select the legacy path. The candidate must report unsupported cases explicitly so an ELK result cannot be counted as its own.

Separate a layout method from the library implementing it. A directed component can use a layered method through Dagre, while a dense component can use fCoSE through Cytoscape.js. The same diagram can use both, with SchemaVIZ arranging the enclosing groups and routing links between them. Keep the existing canvas and SVG renderers. No provider owns the application graph, theme, viewport or saved recipe.

### Where to put the abstraction

| Responsibility | Contract |
| --- | --- |
| Host adapter | Translate canvas data into plain, versioned geometry. Keep ELK option keys, Cytoscape collections, framework objects and worker handles outside the core. Pass measured sizes, containment, ordering, ports and hard constraints explicitly. |
| Planner | Match each subproblem to a provider by declared capabilities, measured quality and budget. Reject unsupported hard constraints before execution. Use a deterministic tie-breaker. |
| Placement provider | Accept a component and available bounds. Return local frames or an explicit unsupported outcome. Normalize center coordinates to top-left frames, preserve IDs and verify measured dimensions. Report any supplied routes separately. |
| Packing provider | Accept measured rectangles and feasible size alternatives. Return container dimensions and offsets. Preserve internal geometry when moving rigid components. |
| Routing provider | Accept final frames, obstacles, ports and original edge IDs. Return paths and label anchors. Reuse a placement provider's routes only if they remain valid after composition. |
| Validator and evaluator | Apply the same geometry checks, scoring, timing and visual comparisons to every provider. Reject missing constraints, partial output and non-finite positions. |

Define small interfaces for each capability. A library may supply one or several. Keep the first implementation to the capabilities exercised by the first fixtures. Each adapter declares its ID, pinned version, supported features, determinism controls, cancellation behavior and a validated options schema. Load only selected providers inside the worker. Use an allowlisted registry. Fixture data can select a registered provider but cannot load arbitrary code.

### First experiments

Use the [HOLA comparison](layout-research.md#hola-comparison) as the first literature-driven experiment after the replay harness. Compare a pure star with a cyclic core and branches before extending the method to nested diagrams.

1. Reuse the current measured card grid and group packing as isolated candidates. Extract engine-neutral helpers from the shared-target prototype. Keep its narrow topology checks out of the general planner.
2. Compare [Dagre](https://github.com/dagrejs/dagre) directly on directed components with ELK Layered in the lab. Prefer direct library integration when an extra graph conversion adds no useful capability.
3. Exercise [Cytoscape.js headless mode](https://js.cytoscape.org/#core/initialisation) with the [fCoSE extension](https://github.com/iVis-at-Bilkent/cytoscape.js-fcose) for compound graphs and supported leaf constraints. Supply explicit bounds, disable animation and viewport fitting, and verify that the extension sees the measured card dimensions. Test whether headless styling is required. Await layout completion, distinguish cancellation from success and dispose of per-job graph state. Verify Bun worker compatibility and repeated-run stability experimentally.
4. Benchmark routing separately on fixed frames, then compare complete pipelines. If a library fails a requirement, record the failing fixture and compare configuration, composition and a small custom implementation before committing to a rewrite.

### Reproducible selection

Record the provider, library version, options, seed support and adapter revision for each stage and component. Include the resolved selection in the run manifest and geometry cache key. During A/B/C review, hold the other stages constant to isolate one change. For example, compare two placements with the same router and renderer. Save the winning complete configuration and its applicability rules. Replay it on unseen inputs before adoption.

Add contract fixtures for mixed node sizes, asymmetric padding, coordinate conversion, fixed ports, nested groups, disconnected components and unsupported constraints. Include a candidate-only worker build that fails on any direct or transitive ELK import, and run it with legacy fallback disabled. Separately verify host compatibility with both engines installed.

## Worker execution

**Decision** — Run the architecture engine in reusable server-side Bun workers from the first executable prototype. Use the same worker entry point and job protocol for the application and the offline replay CLI. The CLI owns its own workers and never consumes production queue capacity.

**Current boundary.** The [ELK server adapter](../frontend/src/features/elk/server.ts) creates a worker for `elk-worker.min.js`. The [layout service](../frontend/src/features/canvas/layout.server.ts) lazily caches the ELK instance per server process. Graph preparation, quality checks and result conversion still run on the calling thread. The local shared-target shortcut also runs there. Preserve the shipped behavior for baseline measurements and label the prototype separately.

### Execution model

1. **Dispatch.** Keep authorization, input limits, engine selection, cache lookup, request coalescing and queue management on the server. Pass a serializable snapshot of measured geometry, hierarchy, edge intent, label bounds and layout options. Exclude credentials, request objects, raw model payloads and rendering state.
2. **Schedule.** Start with one lazily initialized, reusable architecture worker per process and one active job per worker. Bound the queue by job count and estimated input bytes. Tune concurrency against CPU and memory limits across all server processes in a pod, accounting for the existing ELK worker. Avoid creating workers per request, candidate or group.
3. **Compute.** Run graph indexing, analysis, placement, routing, validation, scoring and result conversion inside the worker. Keep one diagram and its alternatives in the same worker so they reuse indexes. Count adapter conversion, library execution and cleanup against the same budget. Do not create nested worker pools for providers.
4. **Return.** Send the existing `CanvasGraphLayoutResult` plus separate diagnostics to the dispatcher. Verify job ID, worker generation and request revision before resolving a request or caching a result. Only the current revision may update a preview. Release references to completed inputs and drain workers on shutdown.

The versioned protocol should include a ready handshake, a run message with job ID, provider revision, seed, remaining budget and input, a cancel message, and exactly one terminal outcome per caller. Distinguish success, cancellation, overload, timeout, invalid input and worker failure. Keep the public canvas response unchanged. Start with structured cloning and measure transfer cost before adding transferable buffers.

### Backpressure and recovery

- Start the deadline at admission. Queue wait, data transfer, computation and any fallback share that deadline. Drop expired queued jobs. Return a retryable overload outcome when full. Never bypass the queue by running expensive work on the request thread.
- Replace superseded queued previews for the same document and session. Coalesce only identical authorized requests. Detach a cancelled caller without stopping work that another caller still needs.
- Check cancellation between bounded stages. A synchronous loop can prevent a worker from reading messages. Enforce the deadline independently in the dispatcher, terminate an unresponsive worker, discard late replies and replace it with bounded restart backoff. A rejected promise alone does not stop CPU work.
- Route failures through the existing fallback policy once, with time and capacity remaining. Do not retry cancelled jobs or redirect saturation into a second overloaded queue. Preserve the ability to disable the candidate without starting its workers.

### Worker acceptance tests

| Test | Required observation |
| --- | --- |
| Cold start, warm reuse and packaged Bun build | Worker entry resolves in the production image. Repeated jobs reuse a worker. Concurrent first requests do not create duplicate pools. |
| CLI and application parity | The same input, seed and provider revision yield equivalent geometry through both paths. Run with one and multiple workers to detect shared state and ordering bugs. |
| Rapid edits and duplicate requests | Out-of-order completions cannot overwrite a newer preview. Cancelling one subscriber preserves the other subscriber's result. |
| Queue saturation and sustained load | Queue and worker counts stay bounded. Independent lightweight requests remain responsive. Measure event-loop delay and memory recovery after the burst. |
| Crash, stuck computation and shutdown | Inject worker exit and a non-yielding job. Each caller settles once, resources are reclaimed, and the next valid job succeeds. |

Add worker count, runtime version, cold or warm state, queue wait, transfer overhead, compute time, end-to-end latency, cancellations, restarts and fallback reasons to benchmark reports. Record unavailable metrics explicitly for imported outputs. Keep the normal comparison loop warm within a suite. Measure cold CLI startup separately. Include startup in the one-command developer experience measurement.

## How the candidate works

1. **Normalize once.** Build parent, child, endpoint and adjacency indexes. Validate IDs, finite dimensions and acyclic containment. Preserve ordering, direction, explicit ports, header and label bounds. Distinguish containment from dependency edges. Classify unsupported constraints before doing expensive work.
2. **Analyze each container.** Identify connected components, independent siblings, repeated subtrees, high-degree endpoints, cycles and cross-boundary edges. Project links to their owning child groups for planning while retaining the original endpoints for routing. Never let a single external link dictate every sibling's position.
3. **Measure bottom-up.** Produce a small set of feasible width and height pairs per group using measured child sizes, heading clearance, padding and space for connections. Discard alternatives that are worse in both dimensions at comparable quality. Avoid enumerating combinations across the whole tree.
4. **Allocate top-down.** Select compatible child shapes within a viewport or export target. Align similar groups to common rows and columns. Preserve meaningful input order and use stable IDs to break ties. Use the same fixed reference viewport for comparisons. Include the intended output size in the request only when available.
5. **Route after placement.** Use reserved corridors and boundary ports to connect real endpoints. Keep connected sections rigid when reusing local routes. Bundle only compatible segments, retain individual edge IDs, direction, labels, selection and tracing, and separate unrelated paths. If a corridor is too narrow, allow one bounded local adjustment before fallback.
6. **Validate and score.** Reject invalid geometry before considering aesthetics. Compare the first valid result with a bounded alternative only when quality is poor and time remains. Reuse the best valid result. No recursive retries.

### Algorithms to compare

Use the [layout research and experiment map](layout-research.md) to choose methods by observed failure. Compare placement, routing and stability separately, then replay the combined winners. The table below lists starting points. Expand the shortlist as evidence warrants.

| Structure | First candidate | What to verify |
| --- | --- | --- |
| Repeated cards with mixed connectivity | Adaptive grid and shelf packing with measured row heights | Consistent spacing, few empty cells, cards stay aligned even when only some have links |
| Unequal sibling groups | Bounded row partitioning compared with [ELK rectangle packing](https://eclipse.dev/elk/reference/algorithms/org-eclipse-elk-rectpacking.html) in the lab | Use packing on independent rectangles. Apply [squarified treemap](https://irc.cs.sdu.edu.cn/vis/course/papers/SquarifiedTreemaps.pdf) aspect-ratio ideas without resizing cards or implying capacity through area. |
| Directed chains and dependent components | Dagre compared with [ELK Layered](https://eclipse.dev/elk/reference/algorithms/org-eclipse-elk-layered.html) in the lab | Direction, crossing count, fixed ports and routing across hierarchy boundaries |
| Dense compound graphs | [fCoSE](https://ivis-at-bilkent.github.io/cytoscape.js-fcose/) as a benchmark candidate | Constraint support, determinism, drift, runtime and integration costs |
| Shared resources and multiple hubs | Orthogonal routing through gutters, compared with [libavoid](https://www.adaptagrams.org/documentation/namespaceAvoid.html) | Obstacle clearance, junctions, label placement and traceability under fan-in and fan-out |

Evaluate dependency licenses, maintenance, Bun and worker compatibility, native or WASM packaging, memory and cold start before adopting any new library. No dependency is selected by this plan.

## Phase 0 replay and comparison workflow

**Build this before changing placement.** An agent should be able to reproduce a reported defect from one file, compare two outputs offline and identify the affected groups and edges without a browser session, Django, COSMOS credentials or a deployment. A human reviewer should be able to inspect the same evidence visually. The CLI and gallery must read the same run artifacts.

### Inputs and reference outputs

- Accept a versioned fixture containing a measured `CanvasLayoutInput`, viewport, theme, font metrics and seed. Accept raw input JSON from a path or stdin for quick experiments. Validate parent and child indexes, IDs, finite dimensions, ports and edge endpoints before executing an engine. Report invalid fields by JSON path.
- Accept a saved `CanvasGraphLayoutResult` with its input digest and coordinate convention as either side of a comparison. This allows scoring an externally produced or hand-adjusted layout without executing its engine. Reject mismatched inputs and explain the first difference. A screenshot alone is useful as a visual reference but cannot establish accurate geometry, routing or timings.
- Add a development-only capture at the server layout boundary, before any provider transforms or shortcuts. Save input and returned geometry together. Replace identifiers consistently across nodes, parents, ports and edges. Keep measured text boxes, replace private content with synthetic labels and strip HTML, credentials and record payloads. Validate the sanitized replay before sharing. Keep raw captures and generated runs outside version control.
- Preserve two independent references. Freeze results from the shipped provider for regression testing. Allow a separate reviewed design example for desired appearance. A known defect in the shipped output is a reproduction target, never an acceptance criterion.

### Agent commands

Proposed CLI contract from `frontend/`. These examples specify Phase 0 work and are not installed commands. The first command is the normal edit-and-replay loop. The other modes support imported results and broader checks.

```sh
bun run layout:bench compare --input fixtures/layout/shared-target.json --base released --candidate working --out .layout-runs/try-01
bun run layout:bench compare --input case.json --base before.result.json --candidate after.result.json --out .layout-runs/import
bun run layout:bench suite --set smoke --base released --candidate working --changed-only
bun run layout:bench suite --set full --base released --candidate working --seed 42 --repeat 5
bun run layout:bench minimize --run .layout-runs/try-01 --violation edge-through-node
```

- `released` resolves to an immutable manifest and stored results from the pinned revision. Missing references fail explicitly. Never regenerate them from the working tree. `working` resolves to the selected local provider, including uncommitted changes. Record the source revision, change digest, requested provider, actual provider and fallback reason. Until a new provider exists, compare the released path with the isolated prototype.
- One invocation produces a new run directory. Reuse unchanged baseline artifacts by input, provider, configuration and renderer digest. A provider change invalidates all affected candidate results. `--changed-only` filters the report and render work, never the set of tests executed. Timing runs bypass result caches, warm the same worker configuration and alternate execution order.
- Print a short ranked summary and the report path. Offer `--json` for one structured stdout response, with logs on stderr. Exit 0 for pass, 1 for a quality regression or failed invariant, 2 for invalid or incomparable inputs, and 3 for a runner error or timeout. Keep diagnostics for every failure. Missing timing data is unavailable, never zero.

### What one run must return

| Artifact | Purpose |
| --- | --- |
| `manifest.json`, `input.json` | Exact sanitized replay input, schema versions, hashes, seed, environment, options and reproduction command |
| `base.result.json`, `candidate.result.json` | Original frames and routes keyed by stable IDs for comparison, including the actual fallback path |
| `report.json` | Verdict, gate thresholds, metric direction, before/after values, deltas, per-stage timings, violations with IDs and coordinates, and links to artifacts |
| `base.svg`, `candidate.svg`, `overlay.svg` | Local geometry previews at a common scale with headers, obstacles, route bends and problem areas marked |
| `index.html` | Offline gallery with synchronized pan and zoom, fit-to-screen views, fixed-scale crops, worst regressions first and a filter for changed groups |
| `reduced.input.json` | Optional smallest example found within the reduction budget that retains the named failure and relevant topology |

Render geometry locally first. The existing [AI SVG export](../frontend/src/features/ai/preview/renderGenerationSvg.server.ts) calls the backend, so it belongs in an integration check. Separately replay selected fixtures through the real canvas and export paths with pinned fonts and viewport. Compare images and inspect clipping, contrast, labels, arrowheads and selection traces. Use structural checks as the primary signal when antialiasing differs.

### Repeatable improvement loop

1. **Reproduce.** Import or generate a failing fixture, run the baseline twice and confirm stable geometry after canonical ordering and a documented coordinate tolerance. Preserve meaningful sibling order. Separate timing and run IDs from deterministic outputs.
2. **Diagnose.** Rank hard failures first, then the worst local regressions. For example, identify an edge, its offending segment, the crossed node and the parent group. Include a crop and a command that replays this single case.
3. **Change one variable.** Modify one heuristic or compare a bounded parameter sweep. Reuse the same input, seed and rendering settings. Record the hypothesis and the metric expected to change.
4. **Compare.** Check the target family, a different topology and the smoke suite. Reject dropped edges, invalid geometry or hidden fallbacks even if the global score improves. Compare occupancy and legibility inside each group so a good outer ratio cannot hide an L-shaped cluster.
5. **Lock in the result.** Reduce new failures by removing unrelated subtrees and edges while retaining the failure. Add a fixture and a focused assertion. Keep exploratory cases separate from the held-out suite. Updating a reviewed reference requires an explicit accept operation with a reason and a visible diff. Tests and agents must never auto-approve their own output.

### Human review rounds

**Keep the winner and challenge it again.** The offline gallery supports A/B by default and A/B/C when two distinct alternatives are worth reviewing. Start with the released provider as the incumbent. Keep a versioned winner for each graph family, separate from the immutable release baseline and any example of a desired design. The winner must be a reproducible provider revision and configuration that can lay out an unseen graph. A favorite screenshot alone cannot fill that role.

1. **Prepare the round.** The agent proposes one or two challengers, each with a specific hypothesis. For example, try changing group packing in one and shared-edge routing in the other. Run every variant against the same frozen inputs, viewport, seed, fonts and renderer. Cache the incumbent when its inputs match. Run comparisons offline through the bounded worker scheduler. Live requests still execute one selected provider.
2. **Inspect the drawings.** Show anonymous A/B/C panels with synchronized pan, zoom and node selection. Offer fit-to-view, equal-scale detail and a switch to blink between alternatives on smaller screens. Clicking a node highlights its relationships in every panel. Shuffle positions with a recorded seed and keep the mapping stable when reopening a case. Reveal provider names, changes and metrics after the initial visual choice or on request.
3. **Record preferences.** A reviewer can pick a panel, mark a tie, reject all, skip or defer. Capture optional reasons such as alignment, readable headings, less empty space, easier tracing or stability. Allow an annotation on a specific node, group or edge. A reviewer can prefer B's placement and C's routing. Carry that suggestion into a new round as a separately tested candidate.
4. **Review the family.** Summarize wins, losses, ties and skipped cases against the incumbent. Show the worst regressions, hard failures, fallback cases and timing deltas next to the drawings. Never count a fallback to the incumbent as a challenger win. A single case preference is evidence for the next iteration. It does not update the family winner.
5. **Confirm or retain.** Only a human can explicitly accept an eligible family winner after seeing the comparison and recording a reason. Require reproducibility, passing hard checks and the agreed performance and regression limits. Allow feedback on failing candidates but disable acceptance and show why. On a tie, rejection, incomplete review or no decision, retain the incumbent. Agents may prepare the next round and suggest improvements. They cannot accept their own variants.
6. **Repeat.** Start the next round from the accepted revision and settings, with the previous winner available for replay or rollback. Pin the original release as a permanent comparison to detect cumulative drift. A separate human decision after held-out testing and the [promotion gate](#benchmark-gallery-and-acceptance) is required to change the application default.

**Example.** In round 1, the reviewer prefers B on the nine-group storage fixture. B also passes the remaining fan-in cases, so the reviewer accepts it for that family. In round 2, B returns under a shuffled panel label against two new alternatives. One is faster but obscures edge labels. The other is a visual tie. B stays in place. The multi-hub family and deployed default remain unchanged.

**Durable artifacts.** Store an immutable `round.json` with the family, fixture digests, input order, incumbent revision, candidate source snapshots or retrievable commits, parameters, panel mapping and report links. Preserve a reproducible patch for uncommitted code. Keep append-only `decisions.jsonl` entries with reviewer, time, scope, choice, rationale, annotations and previous winner. The offline gallery exports decisions for validated import into the CLI. Persist accepted revisions in a versioned `winners.json` registry, independent of temporary run directories. Reject stale decisions if the incumbent or compared inputs changed. Record rollback as a new decision. Never overwrite the original evidence.

**Review tests.** Verify that a reviewer can resume an unfinished round with identical panel mappings, accept a valid challenger and reproduce its geometry after temporary outputs are cleared. Exercise ties, rejection, skipped cases, failed checks, hidden fallback, stale imports, duplicate decisions and rollback. Verify that no suite, score or automated run can change the registry or production default.

### Test layers and CI

| When | Checks | Evidence |
| --- | --- | --- |
| Each local edit | One fixture, invariant checks, cached reference, optional changed-region renders | Compact JSON and a one-command replay. Aim for under two seconds on a warm 300-card fixture, measured separately from engine latency. |
| Every change to layout code | Unit tests for geometry and metrics, contract parity, smoke fixtures, repeated-run determinism and seeded generated graphs | CI verdict, failed seeds, minimized cases and gallery artifacts |
| Scheduled or before promotion | Held-out families, real renderer comparisons, cold and warm runs, edit stability, concurrency and saturation | Versioned trend report, p95/p99, queue and memory data, fallback rates and visual review |
| Before changing defaults | Authenticated StageDev examples, export parity and rollback rehearsal | Reviewed comparison and a recorded go/no-go decision |

Test the evaluator itself. Inject a missing edge, a shifted endpoint, a header collision, an overlapping sibling, a route crossing a card, a mismatched fixture digest and a forced fallback. Verify the expected IDs and failure codes. Include valid shared segments and nested containment as negative controls. Run a no-change comparison to catch noise in the harness.

**Phase 0 exit test** — From a clean checkout, an agent can run one command on the single-target and multi-target fixtures, open the gallery offline, locate a deliberately injected regression by ID, replay the reduced case and verify that the unchanged reference passes. A second agent can repeat this using only the saved run artifacts. A reviewer can complete an A/B/C round, reopen the winner as the next incumbent and reject both new challengers without losing the previous result. No production engine selection changes are required.


## Benchmark gallery and acceptance

Run the shipped baseline, local prototype and architecture candidate on identical immutable input snapshots. Show side-by-side previews at the same viewport and zoom policy, detail crops, violations, runtime, memory and fallback reason. Keep a fixed seed, fixture version, engine version, theme and font metrics with each result. Use synthetic data in the repository. Strip sensitive text and identifiers from any internal replay data while preserving dimensions and topology.

| Fixture family | Required variations |
| --- | --- |
| Storage-shaped fan-in | 300 volumes, nine uneven groups, one destination. Repeat with multiple destinations, labels, reversed links and explicit ports. |
| Compute and network | 50 servers and five flavors, 20 applications with services, shared subnets, disconnected and empty groups |
| Stress and hierarchy | 100 densely connected nodes, cycles, six nesting levels, 1,000 independent nodes and a 5,000-node stress case |
| Stability and presentation | Add or remove one record, reorder inputs, vary long labels, fonts and card sizes, test LR/RL/TB/BT, light/dark, wide and portrait exports |

**Hard checks** — Exactly one finite, positive frame per visible node. No sibling overlaps, children outside parents, obscured headers, clipped labels or unrelated node intersections. Every renderable edge reaches its real endpoints and obeys explicit ports. Group boundary crossings for legitimate connections are allowed. Validate before displaying or caching a candidate. Record baseline failures separately.

**Quality report** — Measure viewport fit and effective text size, per-group occupancy, row alignment, unused area, crossings, bends, total route length and movement of unchanged nodes. Compare the worst groups as well as overall scores. Exclude intentional shared segments and common endpoints from crossing counts. Use human review for whether a reader can identify groups and follow a link. Freeze scoring weights and regression tolerances after recording the baseline, before evaluating the candidate on held-out graphs.

**Promotion gate** — Require zero hard violations on supported fixtures, deterministic replays, improvement on the storage case and at least one unrelated family, no material regression on the remaining suite, and the agreed performance and fallback limits under load. Report results both with and without fallbacks. An engine that always falls back cannot pass.

## Performance and reliability

Initial warm p95 targets for server layout computation on a documented reference machine, including analysis, placement, routing and validation. These are hypotheses to test, not measured guarantees.

| Visible nodes | Proposed p95 |
| --- | ---: |
| 1–50 | 50 ms |
| 51–250 | 150 ms |
| 251–1,000 | 500 ms |
| 1,001–5,000 | 2 s |
| Over 5,000 | Measure separately and evaluate progressive rendering before enabling |

- Record node count, edge density, depth and label count. Measure cold and warm runs, cache misses and hits, p50/p95/p99, queue time, CPU, peak memory, event-loop delay and end-to-end render time separately. Run single requests, concurrent distinct graphs and bursts of identical requests. Include a sustained saturation test.
- Do one normal pass. Start with at most three cheap shape candidates per group and one local refinement. Use deterministic work limits plus a deadline shared with fallback. Avoid all-pairs geometry scans by indexing obstacles. Do exhaustive scoring off the request path in the gallery.
- Keep expensive work off the server event loop. Bound worker concurrency and queue depth, cancel obsolete previews and verify timed-out work actually stops. Avoid running two complete engines per live request. Compare both offline first.
- Add request coalescing and bounded caching only after profiling. Scope reuse to authorized input. Include graph structure, measured sizes, labels, ports, policies, output target, engine version and prior geometry when relevant. Invalidate affected ancestors and incident routes on edits. Keep the existing preview image cache separate and version it across engine changes.
- On unsupported inputs, choose legacy before running the candidate. On failure, fall back once if budget permits. Otherwise retain the last valid view for the same graph or surface the normal layout error. Never publish partial geometry. Track reasons without raw record contents.

## Delivery sequence

| Phase | Deliverable and exit condition |
| --- | --- |
| 0. Baseline | Implement the [replay workflow](#phase-0-replay-and-comparison-workflow), including offline input/output comparison and evaluator tests. Replay the baseline through its existing worker and exercise the candidate worker protocol with a test provider. Build the [human review rounds](#human-review-rounds) into the gallery. Reproduce the stretched and L-shaped failures. Agree on benchmark machine, load profile and tolerances. No production routing changes. |
| 1. Compatibility | Introduce the dispatcher, legacy adapter and [worker execution model](#worker-execution). Define the [provider contracts](#reusable-algorithm-providers) and verify candidate-only worker startup without ELK in the packaged Bun image. Verify parity on generated previews, manual auto-layout, schema views and SVGs. Keep the candidate disabled by default. |
| 2. Placement | Compare direct and Cytoscape.js-based adapters in the gallery. Implement recursive sizing, component selection and aligned packing. Demonstrate compact groups on unseen graph shapes with no model-specific checks. |
| 3. Routing | Add corridors, ports, obstacles and labels. Test shared resources, multiple hubs, cycles and nested edges. Require endpoint and trace parity before interactive use. |
| 4. Optimization | Profile, cap work, add stability and caching where measurements justify them. Run the full gallery, worker failure tests and concurrent load tests. |
| 5. Opt-in rollout | Enable internal comparison on StageDev for selected generated diagrams. Validate authenticated real examples and exported output. Check latency, errors and fallback frequency. |
| 6. Default switch | After the gates pass and a human explicitly approves the switch, change the default for newly generated automatic layouts. Keep explicit legacy selections and existing saved diagrams stable. Expand coverage separately. Evaluate semantic zoom and aggregation afterward. |

**Rollback** — A server-side switch selects legacy immediately, bypasses candidate caches and requires no template rewrite or data migration. Test this before enabling StageDev. If a persisted Architecture option is later desired, coordinate schema validation, generated API types, builder controls and backward-compatible reads in a separate change.

**First implementation task** — Build the offline comparison command first. Prove that identical saved results pass and that a deliberately broken route fails with the right edge and node IDs. Then connect the pinned provider and the working prototype to two fixtures from the same generator, one shared target and several shared targets. Present the first A/B review with the reports. Use the feedback to select a challenger from the [first research experiments](layout-research.md#first-experiments-for-the-storage-failure).
