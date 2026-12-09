# StableDOT Algorithm Specification

## 1. Candidate Constraint Extraction
Given canonicalized historical graph $G_t$, its rendered `dot` layout $L_t$, and updated graph $G_{t+1}$ over surviving nodes $V_s = V(G_t) \cap V(G_{t+1})$:
- Cluster $y$-coordinates of $L_t$ within tolerance $\epsilon = 5\text{ pt}$ into discrete ordered ranks $R_0, R_1, \dots, R_{K-1}$ (left-to-right by $x$).
- Maintain stateful per-rank sets:
  - `rank_active[r]` $\subseteq R_r$: nodes pinned to `{rank=same; ...}` (scoped inside `cluster_c` if all active nodes belong to `cluster_c`, else top-level with `newrank=true` to avoid Graphviz cluster rank inversion / 14.x segfault).
  - `order_active[r]` $\subseteq R_r$: nodes chained left-to-right via intra-cluster `u -> v [style=invis, minlen=0, stabledot_invis="true"]` edges (respecting cluster boundaries, as `newrank=true` ignores inter-cluster flat edges). Releasing a node $v$ from `order_active[r]` automatically stitches its left neighbor directly to its right neighbor.
- **Safe-Emission Guard (Record Shapes).** Graphviz `dot` returns `rc=1` (`Warning: flat edge between adjacent nodes one of which has a record shape`, `Error: lost <u> <v> edge`) in two cases, on both 2.43.0 and 14.1.2: (P5a) an invisible `minlen=0` edge incident to a `shape=record`/`Mrecord` node, whether the shape is set per node or inherited from a root/cluster `node [shape=...]` default; (P5c) a `{rank=same}` group that holds two record nodes joined by an existing directed edge, because the existing edge becomes flat. `{rank=same}` on unconnected record nodes is valid (P5b, `rc=0`). All constrained methods therefore exclude record nodes from `order_active[r]` before emitting `minlen=0` chains. `B4_prefilt` additionally drops nodes with intra-rank visible edges, which removes P5c. Static `B3`/`B4` keep `{rank=same}` groups unfiltered and fail on 8/7 GitHub pairs (see `failure_taxonomy.md`). Empty `subgraph cluster_*` wrappers are not emitted; we did not find a pair where they alone cause a failure.

## 2. `B4_prefilt` (1-Call Zero-Search Structural Conflict Pre-Filtering)
1. Break directed cycles in $G_t$ and $G_{t+1}$ via deterministic DFS from source/canonical order, then compute longest-path topological ranks $\hat{r}_t(v), \hat{r}_{t+1}(v)$.
2. For each historical rank $R_r$, drop node $v$ from `rank_active[r]` and `order_active[r]` if:
   - $G_{t+1}$ contains a directed edge $(u,v)$ or $(v,u)$ within $R_r$ (direct intra-rank conflict),
   - $v$ changed cluster membership between $G_t$ and $G_{t+1}$,
   - $\hat{r}_{t+1}(v)$ shifted away from the mode predicted rank of $R_r$, or
   - $v$ is an endpoint of a newly introduced cycle/back-edge.
3. Emit surviving `{rank=same}` groups and stitched `minlen=0` intra-cluster chains and render in 1 `dot` call.

## 3. `B6c` (Coupled Conflict-Unit Black-Box Relaxation, at most 20 search renders)
**Seeding.** The archive starts with `B1` (canonical mode) or raw `B0` (GitHub declaration-order mode), `B4`, and `B4_prefilt`. The `B4_prefilt` render is search call 1. Search stops at 20 renders.

**Atomic coupled units** (a node is never released from `rank=same` alone while its ordering edge remains):
1. `U_rank(r)`: release `{rank=same}` on rank `r`, keep the `minlen=0` chain. Top 2 ranks per iteration.
2. `U_node(v)`: release `v` from `rank_active` and `order_active`; its neighbors are stitched. Top 2 nodes per iteration.
3. `U_cross(e1,e2)`: release both endpoints of the first crossing edge pair.
4. `U_order(r)`: release `order_active` on the top conflicted rank, keep `{rank=same}`.
5. `U_edit(N1)`: release all nodes in the 1-hop neighborhood of the edit. Allowed while calls <= 6.
6. Early escape units (allowed while calls <= 4): release `{rank=same}` on cycle-involved ranks, or on all ranks, and keep the ordering chains.
A proposal whose constraint signature was already rendered is skipped.

**Candidate ranking** (computed on the current layout; only nodes that still carry an active rank or order constraint are scored). For node `v`: `c(v)` = visible crossings on its edges; `sigma(v)` = sum over its visible edges of 2 if the edge points against rank order (`rank(dst) < rank(src)`) and 1 if it spans >= 2 ranks; `eps(v) = 1` if `v` in `N1(dG)`; `kappa(v) = 1` if `v` is on a cycle of `G_{t+1}` (Tarjan).
- Node score: `2 c(v) + 1.5 sigma(v) + 2 eps(v) + 1.5 kappa(v)`; nodes with score 0 are dropped; sorted by (-score, name).
- Rank score of `r`: sum over its constrained nodes of `c(v) + 1.5 sigma(v) + 2 eps(v) + 1.5 kappa(v)`, plus 2 if the current layout is distorted (`Q_area_dist >= 0.20` or `Q_ar_dist >= 0.25` or `Q_len >= 1.12` or render failed); a rank is kept if its score is > 0 or the layout is distorted; sorted by (-score, rank index).
- `U_cross` uses the visible edge pair with the most mutual crossings (ties by edge names).

**Scores** (all in [0,1]; `D_cap = 0.35`; `b0_cross` = crossings of the `B0` reference):
- `s_pos = clip(1 - D_pos/0.35, 0, 1)`; `s_ord = R_order`; `S = 0.65 s_pos + 0.35 s_ord`.
- `q_cross = 1/(1 + max(0, dQ_cross)/max(5, b0_cross))`; `q_geom = exp(-(Q_area_dist) - 0.5 Q_ar_dist - max(0, Q_len - 1))`; `R = 0.55 q_cross + 0.45 q_geom`.

**Move selection.** Let `cur` be the current point and `cand` a probed candidate. A candidate is *eligible* if `R(cand) > R(cur) + 0.005`, `S(cand) >= 0.60 S(cur)`, and `D_pos(cand) - D_pos(cur) <= 0.10`. Among eligible candidates, pick the one with the largest ratio `(R(cand) - R(cur)) / max(0.02, S(cur) - S(cand))`; the comparison is strict `>`, so the first candidate wins ties. If none is eligible, a fallback accepts a candidate with `S(cand) >= 0.45 S(cur)` and `R(cand) - R(cur) >= 0.03`. Every rendered point is added to the nondominated archive over `(s_pos, s_ord, q_cross, q_geom)`.
**Stopping.** Stop when `q_cross >= 0.96` and `q_geom >= 0.92`, when no constraint is active, or when no eligible or fallback move exists.

**`B6c_best` (operating point 1, balanced utility).** From the archive pick the point that maximizes `U = 0.5 S + 0.5 R + 0.2 min(S, R)`. Ties go to the point with fewer active constraints.

## 4. `B6c_guard` (operating point 2, anti-collapse 3-tier selector)
Over the same archive, with `g = D_pos(B1) - D_pos(B4)` (on GitHub the anchor is `B0`):
- **Stability floor** (applies when `g >= 0.03`): `D_pos <= D_pos(B1) - 0.60 g` and `R_order >= 0.85`.
- **Distortion cap:** `Q_area_dist <= 0.35` and `Q_ar_dist <= 0.35`.
- **Tier 1:** minimize `dQ_cross` (tie-break: distortion plus length excess, then `D_pos`) subject to floor and cap.
- **Tier 2:** relax the cap to `0.55`, keep the floor; minimize normalized crossings plus distortion.
- **Tier 3:** maximize 4D hypervolume contribution; exact `B1` collapse is prohibited if any candidate reaches `>= 25%` of `B4`'s stability gain with at most `2x` `B1` crossings.
`B6c_best` and `B6c_guard` read the same archive and cost the same renders. They differ only in the final selector. `T10_sensitivity.csv` varies the floor (`0.50/0.60/0.70 g`), the distortion cap (`0.25/0.35/0.45`), and the HV drift mapping.
