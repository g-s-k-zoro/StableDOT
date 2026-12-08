# Failure Taxonomy & Limitations (Synthetic, GitHub, ELK, and LLM Multi-Turn)

## 1. Stage 0 Synthetic Benchmark (120 pairs, Graphviz 14.1.2 & 2.43.0)
Across **90 structural edits (`E2–E4`)** on **Graphviz 14.1.2**, **47 Hard Conflict Cases** were identified (`48` on Graphviz 2.43.0).

### Anti-Collapse & Guardrail Outcomes
- **Collapse-to-`B1` on Hard Conflicts (`B6c_guard`):** `4/47` (`8.5%`) vs. `5/47` (`10.6%`) for unguarded `B6c_best` (`7/47`, `14.9%` for v1 `B6a`). Pairs: `['pair_045', 'pair_072', 'pair_084', 'pair_088']`.
- **Guardrail Tier Usage (14.1.2 Hard Conflicts):** `tier1 = 32`, `tier2 = 6`, `tier3 = 9`.
- **Genuine Intermediate Win Rate (`B6c_guard`):** `18/47` (`38.3%`); unguarded `B6c_best`: `14/47` (`29.8%`); `B6c_arch` discovered: `20/47` (`42.6%`).
- **Deliberate Guardrail Trade-off (Synthetic):** On `E2–E4` (and `47` Hard Conflicts), `B6c_guard` trades a small single-point HV dip vs. unguarded `B6c_best` (`0.5490` vs. `0.5920` mean on `E2–E4`; `0.4574` vs. `0.4922` on Hard Conflicts) in order to cut collapses to `B1` (`10.6% -> 8.5%`) and lift Genuine Intermediate Wins (`29.8% -> 38.3%`).

### Quantified Failure Modes on `B6c_guard` (14.1.2 Hard Conflicts)
1. **Cluster / `newrank=true` Expressiveness Ceiling (Compound Graphs):**
   - `compound_E2-E4` median `D_pos` for `B4` is `0.077` vs `B1`'s `0.133`. Because Graphviz `newrank=true` ignores inter-cluster horizontal ordering edges (`T1_graphviz_semantics.csv`), whole clusters can still swap horizontally on structural edits regardless of constraints (e.g., `pair_072`).
2. **Residual Geometry Distortion (`q_area_dist > 0.35` or `q_ar_dist > 0.35`):** `13/47` pairs (`['pair_027', 'pair_040', 'pair_041', 'pair_042', 'pair_044', 'pair_046', 'pair_048', 'pair_049']`). Occurs primarily on dense cyclic graphs (`cyclic`, `E4`) where even `B1` differs in height from `B0` due to cycle-breaking sensitivity.
3. **Stability Floor Misses:** `1/47` pairs (`['pair_024']`).
4. **Incomplete Crossing Reduction (`< 40%` of `B4` excess crossings cut):** `18/47` pairs (`['pair_010', 'pair_011', 'pair_018', 'pair_021', 'pair_022', 'pair_024', 'pair_040', 'pair_042']`), often where `B4` had few excess crossings (`delta_cross = 3–5`) or `dot`'s `mincross` heuristic jumps globally.

---

## 2. Step 1: Real-World GitHub Corpus (201 pairs across 43 repos, Graphviz 14.1.2)
- **Corpus & Declaration-Order Regime (`B0`-Base):** `201` valid pairs (`E1: 78`, `E2: 37`, `E3: 5`, `E4: 81`; clusters: `40`, cycles: `74`; small: `109`, medium: `62`, large: `30`). On in-place GitHub commits where developers already curate declaration order, constrained methods (`B2`–`B6c`) emit constraints directly onto the developer's raw DOT (`B0`-base via AST-guided splicing), while alphabetical canonicalization (`B1`) is kept as a standalone baseline (`B1` destroys preserved order on `E1`, dropping HV mean from `0.9625` (`B0`) to `0.7530` (`B1`)).
- **Safe-Emission Guards (`shape=record` & Empty Clusters) vs. Remaining `B4` Failures:**
  - Previously, naive `minlen=0` flat ordering edges incident to `shape=record`/`Mrecord` nodes (`50/201`) and empty `cluster_*` subgraphs (`1/201`) caused `51/201` (`25.4%`) crashes (`P5_record_flat_edge` in `T1_graphviz_semantics.csv`).
  - After universally excluding `record`/`Mrecord` nodes from synthetic `minlen=0` flat ordering chains and skipping empty clusters, **`B2`, `B4_prefilt`, `B6a`, `B6c_best`, and `B6c_guard` achieve `0/201` (`0.0%`) failures**.
  - Naive static `B4` (`7/201 = 3.48%` ALL, `7/123 = 5.69%` `E2–E4`) and `B3` (`8/201 = 3.98%` ALL, `8/123 = 6.50%` `E2–E4`) still fail on **`7` (`8` for `B3`) real-world `shape=record` pairs** because emitting `{rank=same}` without filtering intra-rank visible edges flattens pre-existing real directed edges between `shape=record` nodes (`Error: lost <u > <v> edge`). `B4_prefilt` eliminates this crash completely (`0.0%` fail rate) by dropping intra-rank edges.
- **GitHub `E2–E4` & Hard Conflict Outcomes (Anchored Against `B0`):**
  - Across `123` structural `E2–E4` pairs, `B6c_guard` improves HV over all standalone baselines (`0.6067` mean vs. `B0` `0.5751`, `B1` `0.4572`, `B4` `0.4392`, `p = 7.742e-13` vs. `B4`; `B4_prefilt` `0.4807`, `p = 4.95e-08`), while `B6c_arch` (`0.6724` mean) outperforms `Static3_{B0,B4,PF}` (`0.6625` mean, `32W/91T/0L`, `p = 2.93e-07`) and `B6a_arch` (`0.6264`, `63W/39T/21L`, `p = 1.271e-06`).
  - On the **`46/123` GitHub Hard Conflicts** anchored against `B0`: `B6c_guard` reduces Collapse-to-`B0` (`24/46 = 52.2%` vs. `30/46 = 65.2%` for `B6c_best` and `26/46 = 56.5%` for `B6a`) and lifts Genuine Intermediate Wins to `3/46` (`6.5%` vs. `0/46` for `B4_prefilt`, `1/46` for `B6a`/`B6c_best`). On Hard Conflicts, `B6c_guard` (`0.3554` mean HV) trades slightly lower HV than raw `B0` (`0.3837`, `p = 0.09436`) because `B0` already starts near-optimal on many clean Git commits, while `B6c_arch` (`0.4838`) improves over `Static3_{B0,B4,PF}` (`0.4610`, `20W/26T/0L`, `p = 6.899e-05`).

---

## 3. Step 3: White-Box ELK Layered (`elkjs 0.12.2`) Limitations
- Evaluated `ELK_stateless`, `ELK_model_order`, and `ELK_interactive` across all `120` Synthetic pairs and `201` valid GitHub pairs (`fail_rate = 0.0` across all slices after respecting ELK's nested hierarchy configuration rules).
- **ELK Hierarchy/Option Coupling Found:** Under `elk.hierarchyHandling=INCLUDE_CHILDREN`, `ELK_model_order` throws `UnsupportedConfigurationException` if `considerModelOrder.strategy` is also specified on child cluster nodes, whereas `ELK_interactive` throws `UnsupportedGraphException` unless child clusters also set `INTERACTIVE` strategies matching `root`.
- **Quality Trade-off:** `ELK_interactive` matches `B6c_guard` stability on Synthetic `E2–E4` (`D_pos = 0.0645`, `R_order = 1.0`) but suffers `+18.5` median excess crossings (`q_cross = 59.0` vs. `40.5`) and `q_area_dist = 0.2904` (GitHub `E2–E4`: `+8.0` excess crossings, `q_area_dist = 0.4386`). Meanwhile `ELK_model_order` maintains low crossings (`delta_cross = 0.0`) at the cost of much higher drift (`D_pos = 0.1640` Synthetic, `0.1530` GitHub `E2–E4`).
- **Scope Note:** `ELK` runs from mapped DOT topology/node dimensions and does not natively express DOT `rank=same`, `style=invis`, `minlen`, `weight`, `constraint`, `newrank`, `shape`, `fontsize`, or ports (`env_and_versions.json`).

---

## 4. Step 2: Multi-Turn LLM Architecture Evolution Benchmark (`30 × 5 = 150` Transitions)
- **Model & Execution Provenance:** Executed deterministically across all `30` scenarios $\times$ `5` turns (`150` transitions) using `gemini-3.5-flash-lite` (`temperature=0.0`, `thinkingLevel=LOW`, `0` thoughts tokens recorded in usage metadata, `93,456` prompt + `84,535` candidate = `177,991` total tokens, `2/150` syntax retries). *(Earlier probes with `gemini-4-hydrogen` returned `HTTP 503 UNAVAILABLE` high-demand errors and `gemini-3-flash-preview` hit the Free Tier `20 RPD` cap after 4/30 scenarios.)*
- **Isomorphic Refactoring Drift (`E1`):** `30/30` Turn-2 formatting refactors and `39/150` (`26.0%`) total transitions were topologically isomorphic (`E1`). Even at `temperature=0`, raw LLM output (`B0`) exhibited `D_pos > 0.01` drift on `4/30` (`13.3%`) Turn-2 refactors (`6/39 = 15.4%` across all `E1` turns); styling/padding edits inside Turn 2 also shifted canonical `B1` slightly (`step_d_pos_med = 0.0034`).
- **Cumulative Multi-Turn Findings (`0 -> t`, `ALL_TURNS`, `n=150`):**
  - `B6c_guard` achieves low cumulative drift (`cum_d_pos_med = 0.0641`, `p90 = 0.2069`) vs. `B0` (`0.1239`, `p90 = 0.2529`), `B1` (`0.0868`), `B4` (`0.1346`), and `B4_prefilt` (`0.1385`), and the highest guarded cumulative normalized HV (`0.5336` mean vs. `B0` `0.5047`, `B1` `0.4774`, `B4` `0.4142`).
  - At Turn 5 (`T5_deprecate`), naive static `B4` accumulates distortion/drift across turns (`cum_d_pos_med = 0.1609`, `cum_norm_hv_med = 0.0973`), whereas `B6c_guard` maintains `cum_d_pos_med = 0.1120` (`cum_norm_hv_med = 0.3935`) with only `5.0 / 9.5` median active constraints (zero constraint bloat over turns).
  - **Deliberate Guardrail Trade-off (Step 2 LLM Multi-Turn, `T7`):** `B2` achieves slightly lower median cumulative displacement (`0.0556` vs. `0.0641` for `B6c_guard`) by pinning horizontal ordering unconditionally, whereas `B6c_guard` achieves much lower step-wise area distortion (`0.0283` vs. `0.1116` for `B2`) and higher cumulative mean HV (`0.5336` vs. `0.5172`).
