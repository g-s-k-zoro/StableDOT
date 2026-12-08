# StableDOT Kill-Test v2 Report (Anti-Collapse & Distortion Audit)

**Verdict:** `CONDITIONAL GO (Algorithm Paper — Coupled Black-Box Relaxation)`

> B6c_archive achieves 41.7% Genuine Intermediate Win Rate (B6c_best=31.2%, beats B4_prefilt=27.1%; collapse-to-B1=14.6%), and outperforms {B1,B4,B4_prefilt} on normalized 4D HV (+5.8% E2-E4, med diff +0.0101, p=2.41e-13; Hard Conflicts +9.5%, med diff +0.0336). Note: B6c_best selection still collapses on 14.6% of hard cases (e.g. pair_102) and Graphviz >= 10.x verification remains an open blocker.

- **Graphviz Version:** `dot - graphviz version 2.43.0 (0)` *(Open Blocker: no Graphviz >= 10.x / 12.x binary available in Ubuntu 22.04 apt/WSL without source build; must verify on >= 10.x before any paper submission)*
- **Evaluation Runtime:** 164.1s across 120 pairs
- **Normalized 4D Pareto Hypervolume:** $[0, 1]^4$ space $(s_{\text{pos}}, s_{\text{ord}}, q_{\text{cross}}, q_{\text{geom}})$ with reference point `(0.0, 0.0, 0.0, 0.0)`

## 1. Step 1 Root-Cause Forensics (v1 Problem Cases)

1. **`pair_102` (`symmetric / E2` — collapse to `B1`):** `B4` had $D_{\text{pos}}=0.091$, 34 crossings, $Q_{\text{len}}=2.47$. During `B6a` step 1, dropping `{rank=same}` locks immediately yielded an intermediate layout with **$D_{\text{pos}}=0.072$, 10 crossings** (and step 2 yielded **$D_{\text{pos}}=0.078$, 8 crossings**), and dropping only the modified rank group yielded $D_{\text{pos}}=0.117$, 9 crossings. `B6a` collapsed to `B1` ($D_{\text{pos}}=0.217$, 1 crossing) solely because its unnormalized `_knee_cost` divided $\Delta Q_{\text{cross}}$ by $\max(1, Q_{\text{cross}}^{\text{B0}})=1$, letting a $7\times$ raw crossing ratio outweigh stability.
2. **`pair_099` (`symmetric / E2` — collapse to `B1`):** Releasing the rank containing added nodes yielded $D_{\text{pos}}=0.085$, $R_{\text{order}}=0.952$, 5 crossings (vs. `B4`'s 8 crossings and $D_{\text{pos}}=0.048$), but `B6a` scored 44/48 constraints $\ge 2.0$ and dropped all 44 in a single batch (`drop_hi`), jumping straight to `B1`-like collapse ($D_{\text{pos}}=0.144$, 0 crossings).
3. **`pair_024` (`dag / E4`, back-edges `n31->n14`, `n36->n39`) & `pair_054` (`cyclic / E4`, back-edges `n19->n05`, `n07->n05`) — pancaking & entanglement deadlock:** When new back-edges hit nodes pinned in historical `{rank=same}` groups (`[n00,n14,n11,n20,n21,n39]` on `pair_024`; `[n05,n18,n08,n04,n19]` on `pair_054`), `B4` compressed vertical extent ($Q_{\text{area}}=0.46\text{--}0.48$, $Q_{\text{area\_dist}}=1.07\text{--}1.13$). On `pair_054`, coupled release of that single conflicting rank group recovers $D_{\text{pos}}=0.070$, $R_{\text{order}}=0.964$, crossings $49\to 35$, and un-pancakes area distortion—whereas v1 `B6a` failed because single-edge drops left `{rank=same}` locks intact and `_readability_penalty` rewarded $Q_{\text{area}} < 1$ as zero penalty.
4. **`pair_072` (`compound / E2`):** `B4` barely improved displacement over `B1` ($0.239$ vs. $0.265$) while adding 7 crossings and area distortion ($0.28$); single-constraint drops could not untangle the cluster-level perturbation, so `B6a` stayed at `B4` in v1 (or `drop_all_empty` matched `B1`).
5. **Reporting bug (`98.2%` vs `34.0 / 48.0`):** In v1 `E2-E4`, `B6a`'s per-pair fraction `active/cand` was strongly bimodal: `39/90` pairs retained `100%` of constraints and `~44/90` pruned heavily (mean `71.5%`, IQR `84%`), placing the median of per-pair ratios at `98.2%` while `median(|C_B6a|) / median(|C_B4|) = 34.0 / 48.0 = 70.8%`. Both mean and median(IQR/p90) of per-pair fraction are reported explicitly below.

**Corrected Active Constraint Fractions (E2–E4):** `B4_prefilt` mean=66.9%, med=66.7% (IQR 29.9%); `B6a` mean=71.5%, med=98.2% (IQR 58.2%); `B6c` mean=56.6%, med=61.1% (IQR 66.5%).

## 2. Anti-Collapse & Hard Conflict Scorecard (E2–E4)

Identified **48 / 90 (53.3%) Hard Conflict Cases** (where `B1` is unstable AND `B4` fails readability).

| Metric (on Hard Conflict Cases) | Value | Notes |
|---|---:|---|
| `B6a` Collapse-to-`B1` Rate (v1) | **10/48 (20.8%)** | $|D_{\text{pos}}-D_{\text{pos}}(B1)|<0.01$ & $|\Delta cross|\le 1$ |
| `B6c` Selected Collapse-to-`B1` Rate (v2) | **7/48 (14.6%)** | Same collapse check on `B6c_best` |
| `B4_prefilt` (1-call, 0-search) Solved Rate | **12/48 (25.0%)** | Meets Stability Kept ($\ge 60\%$) & Readability Recovery ($\ge 40\%$) in 1 call |
| `B6a` Genuine Intermediate Win Rate (v1) | 7/48 (14.6%) | Excludes `B1` collapses |
| `B6c_best` Genuine Intermediate Win Rate | **15/48 (31.2%)** | Also beats `B4_prefilt`: **11/48 (22.9%)** |
| `B6c_archive` Discovered Intermediate Win Rate | **20/48 (41.7%)** | Also beats `B4_prefilt`: **13/48 (27.1%)** |

## 3. Normalized `[0,1]^4` Hypervolume & Paired Wilcoxon Tests

### 3.1 Hypervolume Summary (E2–E4 & Hard Conflict Cases)

| Method / Archive | E2–E4 Mean HV | E2–E4 Med HV | Hard Conflicts Mean HV | Hard Conflicts Med HV |
|---|---:|---:|---:|---:|
| `B1` | 0.3348 | 0.2469 | 0.2026 | 0.1348 |
| `B4` | 0.4670 | 0.4810 | 0.3527 | 0.3416 |
| `B4_prefilt` | 0.4350 | 0.4587 | 0.3845 | 0.4047 |
| `Static3_{B1,B4,PF}` | 0.6021 | 0.6569 | 0.4960 | 0.5000 |
| `B6c_best` | 0.5893 | 0.6387 | 0.4882 | 0.4816 |
| `B6a_arch` | 0.5859 | 0.6357 | 0.4914 | 0.4882 |
| `B6c_arch` | 0.6371 | 0.7311 | 0.5433 | 0.5505 |

### 3.2 Paired Wilcoxon Tests on Normalized HV & Individual Metrics

| Scope | Comparison | Metric | Win/Tie/Loss | Med Diff | Rank-Biserial | $p$-value |
|---|---|---|---:|---:|---:|---:|
| E2-E4 | `B4_prefilt_vs_B4` | `norm_HV` | 42/7/41 | +0.0000 | +0.012 | 0.462 |
| E2-E4 | `B6c_best_vs_B4` | `norm_HV` | 67/23/0 | +0.0719 | +1.000 | 1.12e-12 |
| E2-E4 | `B6c_best_vs_B4_prefilt` | `norm_HV` | 78/11/1 | +0.0820 | +0.975 | 1.961e-14 |
| E2-E4 | `B6c_arch_vs_Static3` | `norm_HV` | 66/24/0 | +0.0101 | +1.000 | 2.415e-13 |
| E2-E4 | `B6c_arch_vs_B6a_arch` | `norm_HV` | 70/5/15 | +0.0224 | +0.647 | 4.704e-08 |
| E2-E4 | `B4_prefilt_vs_B4` | `d_pos` | 16/7/67 | +0.0236 | -0.614 | 1.449e-10 |
| E2-E4 | `B4_prefilt_vs_B4` | `delta_cross` | 48/26/16 | -1.0000 | +0.500 | 0.000442 |
| E2-E4 | `B4_prefilt_vs_B4` | `q_area_dist` | 56/13/21 | -0.0359 | +0.455 | 2.65e-05 |
| E2-E4 | `B4_prefilt_vs_B4` | `q_ar_dist` | 57/13/20 | -0.0283 | +0.481 | 2.534e-05 |
| E2-E4 | `B4_prefilt_vs_B4` | `q_len` | 43/7/40 | +0.0000 | +0.036 | 0.2985 |
| E2-E4 | `B6c_vs_B4` | `d_pos` | 32/24/34 | +0.0000 | -0.030 | 0.185 |
| E2-E4 | `B6c_vs_B4` | `delta_cross` | 46/39/5 | -1.0000 | +0.804 | 2.653e-07 |
| E2-E4 | `B6c_vs_B4` | `q_area_dist` | 54/30/6 | -0.0149 | +0.800 | 4.302e-10 |
| E2-E4 | `B6c_vs_B4` | `q_ar_dist` | 52/30/8 | -0.0110 | +0.733 | 4.432e-09 |
| E2-E4 | `B6c_vs_B4` | `q_len` | 45/23/22 | -0.0004 | +0.343 | 0.03316 |
| E2-E4 | `B6c_vs_B4_prefilt` | `d_pos` | 62/11/17 | -0.0088 | +0.570 | 1.396e-08 |
| E2-E4 | `B6c_vs_B4_prefilt` | `delta_cross` | 33/38/19 | +0.0000 | +0.269 | 0.05689 |
| E2-E4 | `B6c_vs_B4_prefilt` | `q_area_dist` | 45/22/23 | -0.0002 | +0.324 | 0.04066 |
| E2-E4 | `B6c_vs_B4_prefilt` | `q_ar_dist` | 43/22/25 | +0.0000 | +0.265 | 0.09054 |
| E2-E4 | `B6c_vs_B4_prefilt` | `q_len` | 55/11/24 | -0.0083 | +0.392 | 1.023e-06 |
| HardConflicts | `B4_prefilt_vs_B4` | `norm_HV` | 25/3/20 | +0.0088 | +0.111 | 0.2382 |
| HardConflicts | `B6c_best_vs_B4` | `norm_HV` | 39/9/0 | +0.1073 | +1.000 | 5.255e-08 |
| HardConflicts | `B6c_best_vs_B4_prefilt` | `norm_HV` | 41/6/1 | +0.0772 | +0.952 | 2.731e-08 |
| HardConflicts | `B6c_arch_vs_Static3` | `norm_HV` | 42/6/0 | +0.0336 | +1.000 | 1.12e-08 |
| HardConflicts | `B6c_arch_vs_B6a_arch` | `norm_HV` | 39/0/9 | +0.0224 | +0.625 | 0.0001611 |
| HardConflicts | `B4_prefilt_vs_B4` | `d_pos` | 11/3/34 | +0.0195 | -0.511 | 3.698e-05 |
| HardConflicts | `B4_prefilt_vs_B4` | `delta_cross` | 31/9/8 | -1.0000 | +0.590 | 0.0006751 |
| HardConflicts | `B4_prefilt_vs_B4` | `q_area_dist` | 31/6/11 | -0.0471 | +0.476 | 0.0003094 |
| HardConflicts | `B4_prefilt_vs_B4` | `q_ar_dist` | 31/6/11 | -0.0362 | +0.476 | 0.0003406 |
| HardConflicts | `B4_prefilt_vs_B4` | `q_len` | 24/3/21 | -0.0013 | +0.067 | 0.8434 |
| HardConflicts | `B6c_vs_B4` | `d_pos` | 17/10/21 | +0.0000 | -0.105 | 0.1028 |
| HardConflicts | `B6c_vs_B4` | `delta_cross` | 31/15/2 | -3.0000 | +0.879 | 5.805e-06 |
| HardConflicts | `B6c_vs_B4` | `q_area_dist` | 33/12/3 | -0.0539 | +0.833 | 1.029e-06 |
| HardConflicts | `B6c_vs_B4` | `q_ar_dist` | 31/12/5 | -0.0345 | +0.722 | 4.486e-06 |
| HardConflicts | `B6c_vs_B4` | `q_len` | 26/9/13 | -0.0041 | +0.333 | 0.06149 |
| HardConflicts | `B6c_vs_B4_prefilt` | `d_pos` | 28/6/14 | -0.0049 | +0.333 | 0.004625 |
| HardConflicts | `B6c_vs_B4_prefilt` | `delta_cross` | 23/14/11 | +0.0000 | +0.353 | 0.02828 |
| HardConflicts | `B6c_vs_B4_prefilt` | `q_area_dist` | 26/12/10 | -0.0072 | +0.444 | 0.04776 |
| HardConflicts | `B6c_vs_B4_prefilt` | `q_ar_dist` | 24/12/12 | -0.0030 | +0.333 | 0.1162 |
| HardConflicts | `B6c_vs_B4_prefilt` | `q_len` | 30/6/12 | -0.0094 | +0.429 | 0.0002948 |

## 4. Stratified Metrics (with Symmetric Distortion & Edge Length Ratio)

Format: `median (IQR / p90)`

| Slice | Method | $D_{\text{pos}}$ ↓ | $R_{\text{order}}$ ↑ | $\Delta Q_{\text{cross}}$ ↓ | $Q_{\text{area\_dist}}$ ↓ | $Q_{\text{ar\_dist}}$ ↓ | $Q_{\text{len}}$ ↓ | normHV ↑ | Calls |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| E1 | `B0` | 0.156 (0.161 / 0.263) | 0.604 (0.632 / 1.000) | 0.0 (0.0 / 0.0) | 0.00 (0.00 / 0.00) | 0.00 (0.00 / 0.00) | 1.00 (0.00 / 1.00) | 0.311 (0.571 / 0.956) | 1.0 (0.0 / 1.0) |
| E1 | `B1` | 0.000 (0.000 / 0.000) | 1.000 (0.000 / 1.000) | 0.0 (2.8 / 8.2) | 0.02 (0.08 / 0.16) | 0.02 (0.07 / 0.16) | 0.99 (0.03 / 1.08) | 0.937 (0.241 / 1.000) | 1.0 (0.0 / 1.0) |
| E1 | `B4` | 0.032 (0.015 / 0.055) | 1.000 (0.000 / 1.000) | 0.0 (4.0 / 8.3) | 0.03 (0.08 / 0.16) | 0.03 (0.08 / 0.16) | 0.99 (0.07 / 1.09) | 0.766 (0.173 / 0.908) | 1.0 (0.0 / 1.0) |
| E1 | `B4_prefilt` | 0.035 (0.040 / 0.111) | 1.000 (0.059 / 1.000) | 0.0 (4.5 / 8.1) | 0.05 (0.07 / 0.16) | 0.05 (0.07 / 0.34) | 0.99 (0.07 / 1.09) | 0.740 (0.280 / 0.902) | 1.0 (0.0 / 1.0) |
| E1 | `B6a` | 0.027 (0.032 / 0.055) | 1.000 (0.000 / 1.000) | 0.0 (2.8 / 7.1) | 0.03 (0.08 / 0.16) | 0.03 (0.08 / 0.16) | 0.99 (0.07 / 1.08) | 0.851 (0.153 / 0.934) | 6.0 (9.0 / 16.1) |
| E1 | `B6c` | 0.000 (0.000 / 0.000) | 1.000 (0.000 / 1.000) | 0.0 (2.8 / 8.2) | 0.01 (0.07 / 0.16) | 0.01 (0.06 / 0.16) | 0.99 (0.03 / 1.08) | 0.962 (0.151 / 1.000) | 6.0 (6.0 / 12.0) |
| E2 | `B0` | 0.196 (0.104 / 0.261) | 0.623 (0.465 / 0.960) | 0.0 (0.0 / 0.0) | 0.00 (0.00 / 0.00) | 0.00 (0.00 / 0.00) | 1.00 (0.00 / 1.00) | 0.265 (0.332 / 0.802) | 1.0 (0.0 / 1.0) |
| E2 | `B1` | 0.212 (0.131 / 0.260) | 0.621 (0.608 / 0.909) | 0.0 (1.8 / 6.1) | 0.02 (0.05 / 0.31) | 0.02 (0.05 / 0.20) | 1.00 (0.06 / 1.05) | 0.178 (0.477 / 0.696) | 1.0 (0.0 / 1.0) |
| E2 | `B4` | 0.055 (0.041 / 0.129) | 1.000 (0.000 / 1.000) | 6.0 (9.5 / 20.0) | 0.10 (0.16 / 0.46) | 0.09 (0.14 / 0.30) | 1.07 (0.12 / 1.19) | 0.474 (0.269 / 0.724) | 1.0 (0.0 / 1.0) |
| E2 | `B4_prefilt` | 0.084 (0.081 / 0.250) | 0.961 (0.142 / 1.000) | 1.5 (7.5 / 20.0) | 0.04 (0.19 / 0.62) | 0.03 (0.12 / 0.28) | 1.04 (0.09 / 1.19) | 0.462 (0.365 / 0.733) | 1.0 (0.0 / 1.0) |
| E2 | `B6a` | 0.077 (0.066 / 0.148) | 0.965 (0.113 / 1.000) | 0.0 (6.2 / 9.9) | 0.04 (0.08 / 0.46) | 0.03 (0.09 / 0.26) | 1.01 (0.07 / 1.07) | 0.656 (0.241 / 0.830) | 7.0 (4.0 / 22.0) |
| E2 | `B6c` | 0.074 (0.062 / 0.159) | 0.978 (0.096 / 1.000) | 0.0 (5.5 / 12.2) | 0.03 (0.11 / 0.28) | 0.02 (0.03 / 0.19) | 1.01 (0.05 / 1.10) | 0.731 (0.334 / 0.845) | 8.0 (6.0 / 19.1) |
| E3 | `B0` | 0.157 (0.158 / 0.259) | 0.801 (0.713 / 0.972) | 0.0 (0.0 / 0.0) | 0.00 (0.00 / 0.00) | 0.00 (0.00 / 0.00) | 1.00 (0.00 / 1.00) | 0.427 (0.642 / 0.804) | 1.0 (0.0 / 1.0) |
| E3 | `B1` | 0.129 (0.129 / 0.251) | 0.848 (0.210 / 0.984) | 0.0 (4.8 / 4.6) | 0.01 (0.07 / 0.27) | 0.01 (0.10 / 0.22) | 0.99 (0.07 / 1.06) | 0.458 (0.460 / 0.792) | 1.0 (0.0 / 1.0) |
| E3 | `B4` | 0.056 (0.044 / 0.138) | 1.000 (0.024 / 1.000) | 1.5 (5.8 / 19.3) | 0.07 (0.15 / 0.50) | 0.07 (0.17 / 0.38) | 1.02 (0.10 / 1.18) | 0.624 (0.382 / 0.774) | 1.0 (0.0 / 1.0) |
| E3 | `B4_prefilt` | 0.092 (0.084 / 0.189) | 0.973 (0.123 / 1.000) | 1.5 (4.0 / 18.5) | 0.04 (0.10 / 0.63) | 0.05 (0.10 / 0.29) | 1.02 (0.10 / 1.17) | 0.502 (0.369 / 0.752) | 1.0 (0.0 / 1.0) |
| E3 | `B6a` | 0.056 (0.051 / 0.116) | 0.997 (0.036 / 1.000) | 1.0 (4.0 / 10.5) | 0.05 (0.13 / 0.36) | 0.05 (0.15 / 0.32) | 1.01 (0.08 / 1.09) | 0.703 (0.260 / 0.837) | 6.5 (9.8 / 17.0) |
| E3 | `B6c` | 0.057 (0.038 / 0.116) | 0.985 (0.030 / 1.000) | 0.0 (4.8 / 10.1) | 0.03 (0.08 / 0.25) | 0.03 (0.11 / 0.27) | 1.00 (0.08 / 1.09) | 0.763 (0.221 / 0.860) | 8.0 (10.5 / 20.0) |
| E4 | `B0` | 0.215 (0.141 / 0.256) | 0.682 (0.690 / 0.965) | 0.0 (0.0 / 0.0) | 0.00 (0.00 / 0.00) | 0.00 (0.00 / 0.00) | 1.00 (0.00 / 1.00) | 0.220 (0.542 / 0.751) | 1.0 (0.0 / 1.0) |
| E4 | `B1` | 0.173 (0.152 / 0.260) | 0.699 (0.503 / 0.974) | 0.0 (3.8 / 7.0) | 0.06 (0.15 / 0.57) | 0.06 (0.15 / 0.57) | 0.99 (0.08 / 1.05) | 0.178 (0.383 / 0.720) | 1.0 (0.0 / 1.0) |
| E4 | `B4` | 0.039 (0.042 / 0.106) | 1.000 (0.000 / 1.000) | 3.5 (11.5 / 29.6) | 0.35 (0.34 / 1.01) | 0.37 (0.28 / 0.80) | 0.91 (0.23 / 1.09) | 0.384 (0.256 / 0.653) | 1.0 (0.0 / 1.0) |
| E4 | `B4_prefilt` | 0.091 (0.160 / 0.261) | 0.953 (0.301 / 1.000) | 2.0 (6.8 / 9.2) | 0.08 (0.25 / 0.49) | 0.08 (0.18 / 0.54) | 1.01 (0.10 / 1.14) | 0.434 (0.477 / 0.680) | 1.0 (0.0 / 1.0) |
| E4 | `B6a` | 0.049 (0.049 / 0.102) | 1.000 (0.027 / 1.000) | 0.0 (7.5 / 20.0) | 0.30 (0.39 / 1.01) | 0.28 (0.33 / 0.80) | 0.94 (0.22 / 1.02) | 0.530 (0.321 / 0.713) | 7.0 (8.5 / 22.2) |
| E4 | `B6c` | 0.064 (0.051 / 0.118) | 0.992 (0.060 / 1.000) | 0.0 (3.8 / 7.9) | 0.08 (0.30 / 0.52) | 0.08 (0.26 / 0.58) | 1.00 (0.09 / 1.04) | 0.638 (0.322 / 0.829) | 8.0 (5.0 / 14.0) |
| E2-E4 | `B0` | 0.202 (0.133 / 0.260) | 0.691 (0.666 / 0.969) | 0.0 (0.0 / 0.0) | 0.00 (0.00 / 0.00) | 0.00 (0.00 / 0.00) | 1.00 (0.00 / 1.00) | 0.276 (0.516 / 0.795) | 1.0 (0.0 / 1.0) |
| E2-E4 | `B1` | 0.166 (0.140 / 0.259) | 0.760 (0.502 / 0.974) | 0.0 (4.0 / 7.0) | 0.03 (0.11 / 0.51) | 0.03 (0.11 / 0.26) | 1.00 (0.07 / 1.06) | 0.247 (0.481 / 0.761) | 1.0 (0.0 / 1.0) |
| E2-E4 | `B4` | 0.053 (0.041 / 0.128) | 1.000 (0.015 / 1.000) | 3.0 (10.8 / 20.1) | 0.14 (0.33 / 0.81) | 0.14 (0.30 / 0.53) | 1.02 (0.19 / 1.17) | 0.481 (0.377 / 0.754) | 1.0 (0.0 / 1.0) |
| E2-E4 | `B4_prefilt` | 0.091 (0.082 / 0.256) | 0.966 (0.150 / 1.000) | 2.0 (6.8 / 18.2) | 0.07 (0.19 / 0.61) | 0.06 (0.15 / 0.38) | 1.02 (0.10 / 1.15) | 0.459 (0.427 / 0.747) | 1.0 (0.0 / 1.0) |
| E2-E4 | `B6a` | 0.060 (0.057 / 0.144) | 0.993 (0.074 / 1.000) | 0.0 (6.0 / 16.2) | 0.08 (0.29 / 0.72) | 0.08 (0.27 / 0.47) | 1.00 (0.10 / 1.07) | 0.636 (0.317 / 0.812) | 7.0 (10.0 / 21.1) |
| E2-E4 | `B6c` | 0.062 (0.048 / 0.148) | 0.986 (0.067 / 1.000) | 0.0 (4.0 / 11.1) | 0.03 (0.14 / 0.49) | 0.03 (0.13 / 0.33) | 1.00 (0.08 / 1.08) | 0.731 (0.341 / 0.860) | 8.0 (5.0 / 19.0) |
| dag_E2-E4 | `B0` | 0.194 (0.129 / 0.261) | 0.722 (0.711 / 0.945) | 0.0 (0.0 / 0.0) | 0.00 (0.00 / 0.00) | 0.00 (0.00 / 0.00) | 1.00 (0.00 / 1.00) | 0.323 (0.501 / 0.703) | 1.0 (0.0 / 1.0) |
| dag_E2-E4 | `B1` | 0.226 (0.113 / 0.259) | 0.652 (0.507 / 0.932) | 0.0 (3.0 / 4.9) | 0.05 (0.10 / 0.14) | 0.05 (0.10 / 0.14) | 1.00 (0.08 / 1.04) | 0.200 (0.367 / 0.621) | 1.0 (0.0 / 1.0) |
| dag_E2-E4 | `B4` | 0.044 (0.025 / 0.075) | 1.000 (0.000 / 1.000) | 3.5 (9.5 / 17.7) | 0.10 (0.46 / 0.97) | 0.10 (0.24 / 0.51) | 1.01 (0.21 / 1.14) | 0.544 (0.284 / 0.757) | 1.0 (0.0 / 1.0) |
| dag_E2-E4 | `B4_prefilt` | 0.067 (0.047 / 0.109) | 1.000 (0.022 / 1.000) | 2.5 (11.2 / 23.3) | 0.09 (0.09 / 0.21) | 0.09 (0.09 / 0.21) | 1.00 (0.06 / 1.14) | 0.599 (0.211 / 0.767) | 1.0 (0.0 / 1.0) |
| dag_E2-E4 | `B6a` | 0.038 (0.028 / 0.085) | 1.000 (0.000 / 1.000) | 2.0 (8.2 / 17.7) | 0.06 (0.47 / 0.97) | 0.06 (0.24 / 0.51) | 1.00 (0.20 / 1.13) | 0.711 (0.221 / 0.787) | 8.5 (5.8 / 17.0) |
| dag_E2-E4 | `B6c` | 0.052 (0.037 / 0.100) | 1.000 (0.013 / 1.000) | 2.5 (6.0 / 14.7) | 0.03 (0.06 / 0.14) | 0.03 (0.06 / 0.14) | 1.01 (0.04 / 1.11) | 0.790 (0.087 / 0.860) | 12.5 (6.0 / 19.9) |
| cyclic_E2-E4 | `B0` | 0.210 (0.084 / 0.242) | 0.531 (0.531 / 0.923) | 0.0 (0.0 / 0.0) | 0.00 (0.00 / 0.00) | 0.00 (0.00 / 0.00) | 1.00 (0.00 / 1.00) | 0.204 (0.276 / 0.664) | 1.0 (0.0 / 1.0) |
| cyclic_E2-E4 | `B1` | 0.228 (0.058 / 0.256) | 0.429 (0.575 / 0.877) | 0.0 (7.5 / 9.4) | 0.19 (0.50 / 0.86) | 0.17 (0.20 / 0.33) | 0.98 (0.26 / 1.10) | 0.080 (0.112 / 0.458) | 1.0 (0.0 / 1.0) |
| cyclic_E2-E4 | `B4` | 0.078 (0.055 / 0.144) | 1.000 (0.007 / 1.000) | 5.0 (18.0 / 66.4) | 0.33 (0.65 / 0.95) | 0.29 (0.27 / 0.63) | 1.00 (0.41 / 1.46) | 0.326 (0.355 / 0.704) | 1.0 (0.0 / 1.0) |
| cyclic_E2-E4 | `B4_prefilt` | 0.086 (0.082 / 0.220) | 0.976 (0.073 / 1.000) | 2.0 (8.0 / 31.6) | 0.22 (0.57 / 0.83) | 0.09 (0.19 / 0.36) | 0.99 (0.24 / 1.13) | 0.461 (0.422 / 0.678) | 1.0 (0.0 / 1.0) |
| cyclic_E2-E4 | `B6a` | 0.078 (0.053 / 0.120) | 1.000 (0.023 / 1.000) | 1.0 (11.0 / 20.0) | 0.19 (0.66 / 0.90) | 0.17 (0.31 / 0.42) | 0.87 (0.29 / 1.08) | 0.549 (0.375 / 0.790) | 7.0 (9.5 / 17.8) |
| cyclic_E2-E4 | `B6c` | 0.067 (0.048 / 0.149) | 0.990 (0.045 / 1.000) | 0.0 (7.5 / 5.0) | 0.21 (0.45 / 0.83) | 0.10 (0.19 / 0.35) | 0.92 (0.26 / 1.09) | 0.492 (0.394 / 0.821) | 8.0 (5.0 / 18.8) |
| compound_E2-E4 | `B0` | 0.138 (0.183 / 0.283) | 0.771 (0.484 / 0.977) | 0.0 (0.0 / 0.0) | 0.00 (0.00 / 0.00) | 0.00 (0.00 / 0.00) | 1.00 (0.00 / 1.00) | 0.463 (0.655 / 0.866) | 1.0 (0.0 / 1.0) |
| compound_E2-E4 | `B1` | 0.109 (0.119 / 0.266) | 0.868 (0.282 / 0.982) | 0.0 (5.8 / 6.9) | 0.00 (0.01 / 0.08) | 0.00 (0.01 / 0.08) | 0.99 (0.05 / 1.06) | 0.465 (0.470 / 0.758) | 1.0 (0.0 / 1.0) |
| compound_E2-E4 | `B4` | 0.070 (0.093 / 0.161) | 0.919 (0.105 / 0.999) | 8.0 (14.8 / 20.0) | 0.08 (0.18 / 0.35) | 0.09 (0.31 / 0.53) | 1.02 (0.12 / 1.14) | 0.457 (0.243 / 0.747) | 1.0 (0.0 / 1.0) |
| compound_E2-E4 | `B4_prefilt` | 0.136 (0.185 / 0.289) | 0.804 (0.567 / 0.977) | 0.0 (12.2 / 19.1) | 0.02 (0.20 / 0.46) | 0.02 (0.15 / 0.62) | 1.04 (0.08 / 1.16) | 0.273 (0.457 / 0.713) | 1.0 (0.0 / 1.0) |
| compound_E2-E4 | `B6a` | 0.074 (0.080 / 0.161) | 0.919 (0.103 / 1.000) | 1.0 (8.5 / 15.6) | 0.01 (0.14 / 0.33) | 0.01 (0.23 / 0.46) | 1.00 (0.09 / 1.06) | 0.587 (0.331 / 0.776) | 7.0 (1.0 / 8.0) |
| compound_E2-E4 | `B6c` | 0.075 (0.089 / 0.161) | 0.923 (0.118 / 0.991) | 1.5 (7.5 / 15.8) | 0.00 (0.03 / 0.26) | 0.00 (0.03 / 0.44) | 1.00 (0.09 / 1.08) | 0.612 (0.330 / 0.841) | 8.0 (10.2 / 14.0) |
| symmetric_E2-E4 | `B0` | 0.207 (0.105 / 0.259) | 0.700 (0.664 / 0.968) | 0.0 (0.0 / 0.0) | 0.00 (0.00 / 0.00) | 0.00 (0.00 / 0.00) | 1.00 (0.00 / 1.00) | 0.287 (0.412 / 0.788) | 1.0 (0.0 / 1.0) |
| symmetric_E2-E4 | `B1` | 0.115 (0.075 / 0.235) | 0.823 (0.151 / 0.978) | 0.0 (0.5 / 1.0) | 0.01 (0.04 / 0.07) | 0.01 (0.04 / 0.07) | 1.00 (0.04 / 1.05) | 0.457 (0.374 / 0.836) | 1.0 (0.0 / 1.0) |
| symmetric_E2-E4 | `B4` | 0.048 (0.017 / 0.067) | 1.000 (0.000 / 1.000) | 1.0 (4.0 / 8.0) | 0.14 (0.16 / 0.40) | 0.14 (0.23 / 0.45) | 1.02 (0.14 / 1.20) | 0.580 (0.435 / 0.798) | 1.0 (0.0 / 1.0) |
| symmetric_E2-E4 | `B4_prefilt` | 0.098 (0.076 / 0.211) | 0.956 (0.163 / 0.993) | 0.0 (2.5 / 5.0) | 0.02 (0.08 / 0.17) | 0.02 (0.09 / 0.19) | 1.06 (0.09 / 1.21) | 0.387 (0.329 / 0.742) | 1.0 (0.0 / 1.0) |
| symmetric_E2-E4 | `B6a` | 0.060 (0.052 / 0.144) | 0.971 (0.145 / 1.000) | 0.0 (0.0 / 1.0) | 0.03 (0.18 / 0.32) | 0.03 (0.23 / 0.40) | 1.00 (0.06 / 1.02) | 0.688 (0.220 / 0.837) | 7.0 (13.5 / 22.0) |
| symmetric_E2-E4 | `B6c` | 0.055 (0.039 / 0.112) | 0.992 (0.047 / 1.000) | 0.0 (0.0 / 1.0) | 0.02 (0.12 / 0.21) | 0.02 (0.13 / 0.28) | 1.01 (0.04 / 1.06) | 0.760 (0.213 / 0.861) | 8.0 (5.5 / 16.4) |

## 5. Mandatory Visual Audit Dumps (v2)

### 5.1 The 5 v1 Forensic Cases

- **pair_102** (`symmetric` / `E2`): `B1`($D=0.217, c=1$) | `B4`($D=0.091, c=34, ad=0.15, len=2.47$) | `PF`($D=0.117, c=8, ad=0.00, len=1.36$) | `B6c`($D=0.217, c=1, ad=0.00, len=1.04$) — [compare.html](file:////mnt/c/Users/ghana/Desktop/arXivAttempts/stabledot-killtest/results/visual_dump_v2/v1_forensic_5_1_pair_102/compare.html)
- **pair_099** (`symmetric` / `E2`): `B1`($D=0.152, c=0$) | `B4`($D=0.048, c=8, ad=0.14, len=1.38$) | `PF`($D=0.060, c=5, ad=0.19, len=1.23$) | `B6c`($D=0.152, c=0, ad=0.03, len=1.01$) — [compare.html](file:////mnt/c/Users/ghana/Desktop/arXivAttempts/stabledot-killtest/results/visual_dump_v2/v1_forensic_5_2_pair_099/compare.html)
- **pair_024** (`dag` / `E4`): `B1`($D=0.236, c=67$) | `B4`($D=0.035, c=82, ad=1.13, len=0.72$) | `PF`($D=0.090, c=81, ad=0.84, len=0.77$) | `B6c`($D=0.035, c=82, ad=1.13, len=0.72$) — [compare.html](file:////mnt/c/Users/ghana/Desktop/arXivAttempts/stabledot-killtest/results/visual_dump_v2/v1_forensic_5_3_pair_024/compare.html)
- **pair_054** (`cyclic` / `E4`): `B1`($D=0.283, c=28$) | `B4`($D=0.037, c=49, ad=1.07, len=0.72$) | `PF`($D=0.092, c=35, ad=0.81, len=0.76$) | `B6c`($D=0.098, c=33, ad=0.79, len=0.76$) — [compare.html](file:////mnt/c/Users/ghana/Desktop/arXivAttempts/stabledot-killtest/results/visual_dump_v2/v1_forensic_5_4_pair_054/compare.html)
- **pair_072** (`compound` / `E2`): `B1`($D=0.265, c=44$) | `B4`($D=0.239, c=51, ad=0.28, len=0.91$) | `PF`($D=0.265, c=44, ad=0.00, len=0.98$) | `B6c`($D=0.239, c=51, ad=0.28, len=0.91$) — [compare.html](file:////mnt/c/Users/ghana/Desktop/arXivAttempts/stabledot-killtest/results/visual_dump_v2/v1_forensic_5_5_pair_072/compare.html)

### 5.2 Top 5 Genuine Intermediate Wins (`B6c` vs `B1` & `B4_prefilt`)

- **pair_052** (`cyclic` / `E4`): `B1`($D=0.257, c=30$) | `B4`($D=0.105, c=74, ad=0.22, len=1.11$) | `PF`($D=0.256, c=39, ad=0.02, len=0.99$) | `B6c`($D=0.158, c=28, ad=0.07, len=0.92$) — [compare.html](file:////mnt/c/Users/ghana/Desktop/arXivAttempts/stabledot-killtest/results/visual_dump_v2/genuine_wins_5_1_pair_052/compare.html)
- **pair_012** (`dag` / `E2`): `B1`($D=0.247, c=103$) | `B4`($D=0.055, c=113, ad=0.10, len=1.13$) | `PF`($D=0.043, c=115, ad=0.20, len=1.13$) | `B6c`($D=0.052, c=108, ad=0.02, len=1.03$) — [compare.html](file:////mnt/c/Users/ghana/Desktop/arXivAttempts/stabledot-killtest/results/visual_dump_v2/genuine_wins_5_2_pair_012/compare.html)
- **pair_098** (`symmetric` / `E2`): `B1`($D=0.102, c=2$) | `B4`($D=0.070, c=6, ad=0.14, len=1.12$) | `PF`($D=0.108, c=2, ad=0.08, len=1.02$) | `B6c`($D=0.074, c=2, ad=0.03, len=0.99$) — [compare.html](file:////mnt/c/Users/ghana/Desktop/arXivAttempts/stabledot-killtest/results/visual_dump_v2/genuine_wins_5_3_pair_098/compare.html)
- **pair_025** (`dag` / `E4`): `B1`($D=0.261, c=63$) | `B4`($D=0.024, c=62, ad=0.63, len=0.78$) | `PF`($D=0.108, c=68, ad=0.11, len=0.99$) | `B6c`($D=0.102, c=68, ad=0.02, len=1.00$) — [compare.html](file:////mnt/c/Users/ghana/Desktop/arXivAttempts/stabledot-killtest/results/visual_dump_v2/genuine_wins_5_4_pair_025/compare.html)
- **pair_016** (`dag` / `E3`): `B1`($D=0.258, c=41$) | `B4`($D=0.057, c=45, ad=0.31, len=0.98$) | `PF`($D=0.050, c=43, ad=0.09, len=0.97$) | `B6c`($D=0.043, c=43, ad=0.03, len=0.97$) — [compare.html](file:////mnt/c/Users/ghana/Desktop/arXivAttempts/stabledot-killtest/results/visual_dump_v2/genuine_wins_5_5_pair_016/compare.html)

### 5.3 Top 5 Worst Failures of `B6c`

- **pair_119** (`symmetric` / `E4`): `B1`($D=0.108, c=8$) | `B4`($D=0.040, c=11, ad=0.51, len=0.88$) | `PF`($D=0.084, c=8, ad=0.19, len=1.15$) | `B6c`($D=0.115, c=8, ad=0.02, len=1.04$) — [compare.html](file:////mnt/c/Users/ghana/Desktop/arXivAttempts/stabledot-killtest/results/visual_dump_v2/worst_failures_5_1_pair_119/compare.html)
- **pair_102** (`symmetric` / `E2`): `B1`($D=0.217, c=1$) | `B4`($D=0.091, c=34, ad=0.15, len=2.47$) | `PF`($D=0.117, c=8, ad=0.00, len=1.36$) | `B6c`($D=0.217, c=1, ad=0.00, len=1.04$) — [compare.html](file:////mnt/c/Users/ghana/Desktop/arXivAttempts/stabledot-killtest/results/visual_dump_v2/worst_failures_5_2_pair_102/compare.html)
- **pair_088** (`compound` / `E4`): `B1`($D=0.258, c=41$) | `B4`($D=0.298, c=49, ad=0.11, len=1.05$) | `PF`($D=0.256, c=31, ad=0.09, len=1.04$) | `B6c`($D=0.258, c=41, ad=0.00, len=0.97$) — [compare.html](file:////mnt/c/Users/ghana/Desktop/arXivAttempts/stabledot-killtest/results/visual_dump_v2/worst_failures_5_3_pair_088/compare.html)
- **pair_070** (`compound` / `E2`): `B1`($D=0.130, c=82$) | `B4`($D=0.127, c=84, ad=0.01, len=1.12$) | `PF`($D=0.135, c=83, ad=0.03, len=1.10$) | `B6c`($D=0.130, c=82, ad=0.00, len=1.09$) — [compare.html](file:////mnt/c/Users/ghana/Desktop/arXivAttempts/stabledot-killtest/results/visual_dump_v2/worst_failures_5_4_pair_070/compare.html)
- **pair_080** (`compound` / `E3`): `B1`($D=0.114, c=52$) | `B4`($D=0.113, c=64, ad=0.00, len=1.17$) | `PF`($D=0.113, c=65, ad=0.01, len=1.16$) | `B6c`($D=0.114, c=52, ad=0.00, len=1.06$) — [compare.html](file:////mnt/c/Users/ghana/Desktop/arXivAttempts/stabledot-killtest/results/visual_dump_v2/worst_failures_5_5_pair_080/compare.html)

