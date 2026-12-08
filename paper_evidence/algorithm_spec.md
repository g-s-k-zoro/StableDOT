# StableDOT Algorithm Specification

## 1. Candidate Constraint Extraction
Given canonicalized historical graph $G_t$, its rendered `dot` layout $L_t$, and updated graph $G_{t+1}$ over surviving nodes $V_s = V(G_t) \cap V(G_{t+1})$:
- Cluster $y$-coordinates of $L_t$ within tolerance $\epsilon = 5\text{ pt}$ into discrete ordered ranks $R_0, R_1, \dots, R_{K-1}$ (left-to-right by $x$).
- Maintain stateful per-rank sets:
  - `rank_active[r]` $\subseteq R_r$: nodes pinned to `{rank=same; ...}` (scoped inside `cluster_c` if all active nodes belong to `cluster_c`, else top-level with `newrank=true` to avoid Graphviz cluster rank inversion / 14.x segfault).
  - `order_active[r]` $\subseteq R_r$: nodes chained left-to-right via intra-cluster `u -> v [style=invis, minlen=0, stabledot_invis="true"]` edges (respecting cluster boundaries, as `newrank=true` ignores inter-cluster flat edges). Releasing a node $v$ from `order_active[r]` automatically stitches its left neighbor directly to its right neighbor.
- **Safe-Emission Guards (Record Shapes & Empty Clusters):** Graphviz `dot` fails (`returncode=1`, warning `"flat edge between adjacent nodes one of which has a record shape"`) whenever a flat `minlen=0` edge connects adjacent nodes where either endpoint has `shape=record` or `shape=Mrecord` (via per-node attributes or inherited root/cluster `node [shape=...]` defaults), whereas `{rank=same}` remains valid on `record`/`Mrecord` nodes (Probe `P5`). Therefore, all constrained methods exclude `record`/`Mrecord` nodes from `order_active[r]` before emitting `minlen=0` edges while retaining `{rank=same}` eligibility, and skip emitting empty `subgraph cluster_*` wrappers.

## 2. `B4_prefilt` (1-Call Zero-Search Structural Conflict Pre-Filtering)
1. Break directed cycles in $G_t$ and $G_{t+1}$ via deterministic DFS from source/canonical order, then compute longest-path topological ranks $\hat{r}_t(v), \hat{r}_{t+1}(v)$.
2. For each historical rank $R_r$, drop node $v$ from `rank_active[r]` and `order_active[r]` if:
   - $G_{t+1}$ contains a directed edge $(u,v)$ or $(v,u)$ within $R_r$ (direct intra-rank conflict),
   - $v$ changed cluster membership between $G_t$ and $G_{t+1}$,
   - $\hat{r}_{t+1}(v)$ shifted away from the mode predicted rank of $R_r$, or
   - $v$ is an endpoint of a newly introduced cycle/back-edge.
3. Emit surviving `{rank=same}` groups and stitched `minlen=0` intra-cluster chains and render in 1 `dot` call.

## 3. `B6c` (Coupled Conflict-Unit Black-Box Relaxation, Max 20 Calls)
Starting from `B4_prefilt`, maintain the nondominated Pareto archive over normalized objectives $(s_{\text{pos}}, s_{\text{ord}}, q_{\text{cross}}, q_{\text{geom}}) \in [0, 1]^4$ (including `B1` and `B4` endpoints):
- **Atomic Coupled Units** (never relax a single entangled edge while `{rank=same}` still pins the node):
  1. `U_rank(r)`: release `{rank=same}` on rank $r$ while retaining its horizontal `minlen=0` ordering chain.
  2. `U_node(v)`: simultaneously release $v$ from `rank_active` and `order_active` (stitching neighbors).
  3. `U_cross(e1, e2)`: simultaneously release the endpoints of the highest-crossing visible edge pair.
  4. `U_order(r)`: release `order_active` on rank $r$ while keeping `{rank=same}`.
  5. `U_edit(N1)`: release all nodes in the 1-hop edit neighborhood $N_1(\Delta G)$.
  6. `U_cycle_ranks_order_keep` / `rank_free_order_keep`: early escape moves releasing `{rank=same}` on cycle-involved ranks (or globally) while retaining `minlen=0` horizontal ordering.
- At each step, score active ranks/nodes by crossing incidence, rank-inversion/stretch, cycle participation, and $N_1(\Delta G)$, probe the top distinct coupled units, and commit the move maximizing readability gain per unit of stability lost (rejecting catastrophic stability collapses).

## 4. `B6c_guard` (3-Tier Lexicographic Guardrailed Selector)
Over the nondominated archive of `B6c`:
- **Stability Floor:** If $D_{\text{pos}}(\text{B1}) - D_{\text{pos}}(\text{B4}) \ge 0.03$, require $D_{\text{pos}} \le D_{\text{pos}}(\text{B1}) - 0.60\,[D_{\text{pos}}(\text{B1}) - D_{\text{pos}}(\text{B4})]$ and $R_{\text{order}} \ge 0.85$.
- **Distortion Guardrail:** $Q_{\text{area\_dist}} \le 0.35$ and $Q_{\text{ar\_dist}} \le 0.35$.
- **Tier 1:** Minimize $\Delta Q_{\text{cross}}$ (tie-break: distortion + length excess, then $D_{\text{pos}}$) subject to Stability Floor + Distortion Guardrail.
- **Tier 2:** Relax Distortion Guardrail to $\le 0.55$ while keeping Stability Floor; minimize normalized crossing + distortion.
- **Tier 3:** Maximize 4D hypervolume contribution while prohibiting exact `B1` collapse if any candidate achieves $\ge 25\%$ of `B4`'s stability gain without exceeding $2\times$ `B1` crossings.
