# Paper Evidence Manifest (Complete Final Bundle: Stages 0, 0.5, 1, 2, 3)

All paths relative to `paper_evidence/`. Strictly curated allowlist with zero scratch or cache files.

| File | Paper Mapping / Claim | Size (B) | SHA256 |
|---|---|---|---|
| `algorithm_spec.md` | Sec 3 (Method): Formal spec of `B4_prefilt`, `B6c` coupled conflict units, `B6c_guard` selector, & `record`/`empty-cluster` safe-emission guards | 4744 | `15563a7c62287aa986f9881c4508400b18e62ce55e1d7fa853b7d49148b95087` |
| `datasets/github_corpus_manifest.csv` | Sec 4 / Step 1: 201 mined GitHub `.dot`/`.gv` commit pairs across 43 distinct repos (`E1–E4`, license/SHA/size provenance) | 53168 | `ae66131a2d796a5c834b4a8d80301e8d43187e62d11da077a95a09a01480eef3` |
| `datasets/llm_scenarios_manifest.json` | Sec 4 / Step 2: 30 multi-turn scenarios × 5 turns (`gemini-3.5-flash-lite`, `temperature=0`, `LOW`, tokens/retries/edit taxonomy) | 25158 | `e1a4cca4bc35b717d54d35aedb8b582a2ad87bf46e9e555019fc586d5d0c80f4` |
| `datasets/synthetic_summary.json` | Sec 4: Synthetic benchmark summary statistics (120 pairs, V/E counts, seed `20261207`) | 702 | `1dfc79a8a7dbd6c8c323fa9a89f0595f63c96fbdbad38781765a775b4cdb7a28` |
| `env_and_versions.json` | Sec 4 (Setup): Exact OS, Python, Graphviz `2.43.0` & `14.1.2`, `elkjs 0.12.2`, seeds, unmapped ELK attrs, Stage 0 gate | 3621 | `d9ce0cc2f38e799c07e2b6db4f73945f039b594aedbb5f2b39a08b3469b969e5` |
| `failure_taxonomy.md` | Sec 6 (Limitations): Quantified failure modes & deliberate guardrail trade-offs across Synthetic (120), GitHub (201), LLM Multi-Turn (150), and ELK | 8468 | `f771abf1ef14e66fa9e0e4f0033432598dab4a516cc3fb81f9f03fcabe1e3a7b` |
| `figures/fig1_pareto_synthetic.svg` | Sec 5 / Fig 1: Synthetic `E2–E4` stability vs crossing frontier & normalized 4D HV bar chart (`B6c_best`, `B6c_guard`, `B6c_arch`) | 77872 | `740231cc56d0f5e694d403fc0f5c3663efb26f0f1866c2554409afda769bda0e` |
| `figures/fig2_case_study_pair102.svg` | Sec 5 / Fig 2: `pair_102` (`symmetric/E2`) non-collapse win (`B6c_guard`) | 112564 | `5c60c35e98de7a188d19e8c54ae5612c1be85f3fe4325a90b12d9b792f60e91c` |
| `figures/fig3_case_study_pair024.svg` | Sec 5 / Fig 3: `pair_024` (`dag/E4`) rank-release un-pancaking (`B6c_guard`) | 157565 | `1a784bf4abe1d477adab6cb43bfd84207fa83b352a8218ad0dfe4165fed154cf` |
| `figures/fig4_case_study_pair052.svg` | Sec 5 / Fig 4: `pair_052` (`cyclic/E4`) flagship crossing & mental-map recovery | 119799 | `9e46bbb691b1fc603dd42ebad52ef758b77e93f30dd6ea2556b738127c59b668` |
| `figures/fig5_failure_compound.svg` | Sec 6 / Fig 5: Honest compound/`newrank` expressiveness failure case | 121511 | `0a685b4ab14c2e94f68a1c76126af6f178957c677b62e20d713548814fc5d45a` |
| `figures/fig6_github_pareto.svg` | Sec 5 / Fig 6: GitHub `E2–E4` Pareto frontier (`B0`-base + record-guard), HV comparison, & selected case studies | 285592 | `9a2a471133757acd44e27604dbce3fca54771212b70931f9c6948e5dcbdd6130` |
| `figures/fig7_llm_drift_curve.svg` | Sec 5 / Fig 7: Cumulative 5-turn LLM layout drift & ordering continuity across `T1–T5` (`gemini-3.5-flash-lite`) | 98903 | `799e51cc70c7d8785c02a61cce7eb6a0ae55e543926083de38f91f8a1ea13bb9` |
| `figures/fig8_elk_vs_stabledot.svg` | Sec 5 / Fig 8: Black-box `StableDOT` vs. white-box `ELK_stateless` / `ELK_model_order` / `ELK_interactive` (`elkjs 0.12.2`) | 86399 | `a3c1eef4af429dcb0a5a55e090c5a78e0569219b4d1bd36d9d96d4553277e0ec` |
| `tables/T1_graphviz_semantics.csv` | Sec 2 / Table 1: Empirical DOT constraint semantics across Graphviz `2.43.0` vs `14.1.2` (`P1–P5_record_flat_edge`) | 1944 | `ed9fda05b98a6b672f0fd61beeb400c2ff0afe4421dd0e765f03dfbef770848f` |
| `tables/T2_synthetic_stratified.csv` | Sec 5 / Table 2: 120 synthetic pairs stratified by `E1–E4` & topology (`Graphviz 14.1.2`, single-point vs `*_arch`) | 13363 | `2432ac37acf4fbb9df3cd31e580aa9ade277a9c2c232cbc5fec638ebd8f5e837` |
| `tables/T3_synthetic_stats_hv.csv` | Sec 5 / Table 3: Synthetic normalized `[0,1]^4` HV, Wilcoxon tests, Hard-Conflict & Anti-Collapse scorecard | 11714 | `93064d9f621b923842b7b1ffd0b336b3cbfaeec51627e90a7fa8dde005da3c9d` |
| `tables/T4_cross_version_gv.csv` | Sec 5 / Table 4: Cross-version sensitivity (`Graphviz 2.43.0` vs `14.1.2`, exact single-point & `*_arch` HV) | 3847 | `85186a94088b4176e33d7d658d484e4a8103477eecefa03a7b7f9d19401e8072` |
| `tables/T5_github_stratified.csv` | Sec 5 / Table 5: 201 GitHub pairs (`B0`-base + record-guard) stratified by `ALL`, `E1–E4`, & size buckets | 11553 | `a723c074b1620e27566d71edb9fd0034aa7f375f2447d8440a71553d3d721d96` |
| `tables/T6_github_stats_hv.csv` | Sec 5 / Table 6: GitHub normalized `[0,1]^4` HV, Wilcoxon tests, & `B0`-anchored Hard-Conflict scorecard | 4526 | `0567224a2928617a221676a80ef2f8bf4c0032574ed4c549a0d030e20a3c9b34` |
| `tables/T7_llm_multiturn.csv` | Sec 5 / Table 7: Step-wise (`t-1->t`) & cumulative (`0->t`) multi-turn LLM evolution metrics (`30 × 5 = 150` transitions) | 9564 | `a037eab0d3c9850a203f19fde10ba9f2ecdb8c9dc3dbf60cd4bd42772b42af47` |
| `tables/T8_elk_comparison.csv` | Sec 5 / Table 8: `Graphviz 14.1.2` (`B0..B6c_guard`) vs `elkjs 0.12.2` (`ELK_stateless`, `ELK_model_order`, `ELK_interactive`) | 3439 | `b7d4bc47210e7caf6970177515c82f60abbadfd663c9970eef41f06fe26a98c6` |
| `tables/T9_runtime_and_ablation.csv` | Sec 5 / Table 9: Measured single-process wall-clock latency (`med`/`p90`), call-budget, & size scaling (`small`/`medium`/`large`) | 5283 | `dc787c0f0de6fae39cc324d6e127504fd51e39d2b36ec8de696367724e82a5c9` |
