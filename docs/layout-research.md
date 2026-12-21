# Layout research and experiment map

Part of the [architecture layout plan](architecture-layout-plan.md). This is a living shortlist of published methods. All SchemaVIZ adaptations below are hypotheses. No candidate has won a comparison or been selected as a dependency.

## How to use this map

Start with a failure in a saved diagram. Pick the smallest relevant idea, identify the stage it changes, and compare it against the retained winner on identical inputs. Keep the diagrams and scores for rejected approaches. Revisit them when a new graph family or constraint changes the trade-off.

For each experiment record the paper, implementation and license if applicable, the mechanism borrowed, changes to the original assumptions, the comparison manifest, human decision, runtime and known failure cases. Keep separate records for the **method**, the **implementation** and the **configuration**. For example, changing a layout library and its routing defaults together cannot tell us whether placement improved.

## First experiments for the storage failure

Use a synthetic hierarchy with nine uneven groups, mixed connected and independent cards, and a shared destination. Vary the number of destinations, group sizes and label lengths without changing the model names. Include a second family of hosts connected to shared services and a held-out graph with unfamiliar labels.

| Round | Retained comparison | Challenger B | Challenger C | What to inspect |
| --- | --- | --- | --- | --- |
| 1. Group shape | Current eligible placement | Aligned rows with measured card sizes | Bottom-up group shapes with top-down allocation | Worst group's empty corners, header fit and readable text at overview zoom |
| 2. Routes | Winning frames, existing comparison router | Independent orthogonal paths around obstacles | Shared corridors for equivalent connections with explicit branch points | Trace one card to its destination, then identify a card that does **not** connect to it |
| 3. Stability | Accepted configuration on the original and edited graph | Reuse unchanged group positions | Allow limited neighbor movement to reduce crossings | Add a card and move a link. Measure displacement of unaffected groups, route changes and latency. |

Use the same router for all placements in round 1. Freeze frames for round 2. If a provider cannot separate placement and routing, label it a whole-pipeline comparison and keep it out of the isolated vote. Only compare eligible variants. A/B is sufficient when a third variant would duplicate the second. Re-run the combined winners end to end because a locally better packing may leave too little routing space.

The release remains a separate reference. If it violates a hard check, keep its failure visible and mark the first passing challenger as provisional until human approval. A tie keeps the previously accepted configuration. If none pass, retain the failure case and continue the investigation.

## HOLA comparison

**Question.** Does separating a network core from its branches help readers trace dependencies in nested diagrams? Start after the Phase 0 replay runner can compare two saved outputs.

Read [Kieffer et al., Section 4 and Figures 4–5](https://skieffer.info/publications/kieffer2016hola.pdf) alongside [Adaptagrams doHOLA](https://github.com/mjwybrow/adaptagrams/blob/master/cola/libdialect/hola.cpp). The implementation gives a pure tree a separate symmetric layout. For graphs with a core it uses intermediate routing and planarization to find space for branches before final routing. Test whether reserving corridors during placement reduces later detours.

| Track | Experiment | Decision evidence |
| --- | --- | --- |
| Native reference | Pin an Adaptagrams commit, build settings and options. Run a small offline C++ harness and import frames and routes. | Preserve dimensions, units, IDs and endpoint mapping. Record unsupported features and every conversion. |
| WebAssembly feasibility | If the reference performs well, try the same revision and options in a Bun worker. | Geometry parity, startup, transfer, compute time, memory, cancellation and packaging. Review dependency and distribution terms before shipping. |
| Independent TypeScript | Implement one published mechanism at a time, beginning with peeling and branch attachment. | Isolate the improvement from each mechanism, including the cost of respecting nested groups. |
| Hybrid | Reuse a placement provider for the core, then apply SchemaVIZ branch placement, packing and routing. | Compare with the TypeScript track under the same constraints and renderer. Record the provider for each stage. |

Compare equivalent native and WebAssembly outputs in runtime tests. Reserve visual review slots for distinct drawings. Start with the retained winner and the reference on a supported graph. Add a third challenger once it passes the hard checks.

1. **Pure star.** Use a single shared destination and many leaves. Confirm the empty-core case terminates and compare against an aligned grid. Check whether reviewers can trace one specific leaf.
2. **Core with branches.** Use a cycle with asymmetric trees, unequal card sizes and a high-degree junction. Compare alignment, symmetry and turns on a specified path. Repeat after adding one leaf.
3. **Nested transfer.** Put branches in separate containers, add a second hub, labels and explicit ports. Keep containment separate from the dependency graph used for peeling. Preserve edge direction and original IDs. Exclude flattened projections from the nested vote.
4. **Scale.** Replay seeded sizes of 30, 150, 300 and 1,000 cards. Record timeouts and failed seeds alongside successful runs. Apply the worker and latency gates.

Capture core and branch membership where available alongside the standard run artifacts. If a method only improves cyclic cores, limit eligibility to that topology. Keep the outcome provisional until the human review round.

## Published ideas by failure mode

### Placement and hierarchy

| Problem | Published starting point | SchemaVIZ experiment and rejection condition |
| --- | --- | --- |
| A few large groups force a thin column | [Stockmeyer, Optimal Orientations of Cells in Slicing Floorplan Designs](https://research.ibm.com/publications/optimal-orientations-of-cells-in-slicing-floorplan-designs) | Borrow the combination of width and height choices up a slicing tree. Generate choices by varying grid columns while keeping text upright. Prune dominated shapes with equivalent routing clearance. Reject a compact result that clips headers or starves the router. |
| Branches crowd a small cyclic core | [Kieffer et al., HOLA](https://skieffer.info/publications/kieffer2016hola.pdf) | Separate peripheral trees from the core, align the core and attach branches in available space. Respect containment throughout. A pure star may have no useful core, so compare against the grid on that case. |
| A real tree has unequal node heights | [van der Ploeg, Drawing Non-layered Tidy Trees in Linear Time](https://ir.cwi.nl/pub/21856) | Test contour-based placement of measured subtrees. Use it only on a verified tree or extracted branch. Check that long labels fit and shared children are never duplicated. |
| A link crosses several nested containers | [Sander, Layout of Compound Directed Graphs](https://publikationen.sulb.uni-saarland.de/handle/20.500.11880/25862?locale=en) and [Schulze et al., Drawing Layered Graphs with Port Constraints](https://rtsys.informatik.uni-kiel.de/~biblio/downloads/papers/jvlc13.pdf) | Compare hierarchy-aware ordering with simple projection to sibling groups. Carry port side and order through boundary crossings. Check endpoint identity and crossings inside as well as between groups. |
| Rigid boxes waste the space between irregular components | [Freivalds et al., Polyomino Packing](https://research.lu.lv/en/publications/disconnected-graph-layout-and-the-polyomino-packing-approach/) | Compare coarse occupied-cell masks against rectangle packing for disconnected, unframed components. Treat visible group rectangles, labels and routed segments as occupied. Never interlock visible group frames. |
| A shared grid breaks down on dense compound graphs | [Dwyer et al., Constrained Graph Layout](https://www.sciencedirect.com/science/article/pii/S0012365X08000083) and [fCoSE](https://ieeexplore.ieee.org/document/9477202/) | Compare constrained refinement with direct placement on the same initial positions. Enforce pins and separation, then measure drift, determinism and tail latency. Reject solutions that only work by moving fixed nodes. |

### Routing and interaction

| Problem | Published starting point | SchemaVIZ experiment and rejection condition |
| --- | --- | --- |
| A short route cuts through another card | [Wybrow et al., Orthogonal Connector Routing](https://users.monash.edu/~mwybrow/papers/wybrow-gd-2009.pdf) | Compare sparse gutter search with an orthogonal visibility graph using length and bend costs. Inflate obstacles for line clearance and reserve header areas. Measure graph construction separately from path search. |
| Hundreds of edges enter one destination | [Wybrow et al., Orthogonal Hyperedge Routing](https://research.monash.edu/en/publications/orthogonal-hyperedge-routing/) | Borrow junction placement for compatible fan-in. Shared geometry must preserve original binary edges, arrow direction, independent selection and labels. Reject any apparent connection to an unrelated target. |
| Bundling hides which route is real | [Wallinger et al., Edge-Path Bundling](https://arxiv.org/abs/2108.05467) | Explore topology-aware bundling in overview mode. Compare against unbundled routes and a shared gutter. Ask reviewers to identify both true and false connections before considering a reduction in visual clutter a win. |
| Small edits redraw the whole diagram | [Incremental Connector Routing](https://users.monash.edu/~mwybrow/papers/wybrow-gd-2005.pdf) and [On-line Hierarchical Graph Drawing](https://emden.github.io/_pages/Documentation/NW01.pdf) | Invalidate incident routes and routes intersecting changed obstacles. Preserve unaffected positions where possible. Replay add, remove, resize and undo sequences. Check for stale paths and cumulative drift. |

### Scale, scoring and human evaluation

| Problem | Published starting point | SchemaVIZ experiment and rejection condition |
| --- | --- | --- |
| Large unstructured graphs exceed the budget | [A Multilevel Algorithm for Force-Directed Graph Drawing](https://jgaa-v5.cs.brown.edu/index.php/jgaa/article/view/paper70) | Compare a coarse global sketch followed by local refinement with direct placement. Use only for eligible dense components. Reject runs that lose identity during expansion or violate measured bounds. |
| Optimizing one metric makes another worse | [Multicriteria Scalable Graph Drawing via Stochastic Gradient Descent](https://arxiv.org/abs/2112.01571) | Borrow the separation of competing readability objectives. Show trade-offs among crossings, occupancy, stability and latency. Keep hard checks outside the score. Begin with a few bounded candidates, without introducing a continuous solver. |
| An attractive screenshot is hard to use | [Graph Drawing Aesthetics Created by Users](https://pubmed.ncbi.nlm.nih.gov/21173454/) and [Evaluating Graph Layout Algorithms](https://onlinelibrary.wiley.com/doi/full/10.1111/cgf.15073) | Pair anonymous visual preference with short tasks on unseen diagrams. Record correctness, time and confidence separately. Review cases where preference and task success disagree. |

## Keep the shortlist current

Before adding a new provider, search for the underlying method, its original paper, newer variants, comparison studies and maintained implementations. Check compound-node support, fixed dimensions, port semantics, worker packaging, reproducibility, licensing and memory cost. Add a row only when it introduces a distinct mechanism or a useful comparison. A paper is a source of ideas and evidence. Check permission separately before reusing implementation code.

Tag experiments as proposed, reproduced, shortlisted, accepted for a family or rejected. Link each decision to its fixtures and the [human review round](architecture-layout-plan.md#human-review-rounds). Reopen a decision when the affected requirements or evidence change. Keep research and parameter searches in the lab. Live requests use the chosen configuration within the worker budget.
