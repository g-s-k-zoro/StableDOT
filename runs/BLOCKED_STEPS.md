# Experimental Blockers & Resolution Log

## Step 2: Multi-Turn LLM Architecture Evolution Benchmark
- **Status:** `RESOLVED` (completed `30 × 5 = 150` transitions on `gemini-3.5-flash-lite`)
- **Previous Blocker (Resolved):** Initially blocked because no LLM API key or local GPU/`ollama` endpoint existed in WSL/Windows. User subsequently supplied `GEMINI_API_KEY` safely in `/home/avalopizzaro/.env`.
- **Model Availability Notes Observed During Execution:**
  1. `gemini-4-hydrogen` (`thinkingLevel=LOW`): Returned `HTTP 503 UNAVAILABLE` ("experiencing high demand") across repeated probes (`task-740`, `task-753`).
  2. `gemini-3-flash-preview` (`thinkingLevel=LOW`): Completed `4/30` scenarios (`llm_seq_00..03`, `20` transitions, `0` retries, `26,415` tokens, cached under `runs/llm_raw/gemini-3-flash-preview/`) before hitting Free Tier daily cap (`HTTP 429`, `generate_content_free_tier_requests, limit: 20`).
  3. `gemini-3.5-flash-lite` (`thinkingLevel=LOW`, `temperature=0.0`): Cleared all `30/30` scenarios (`150/150` transitions valid, `2` syntax retries, `177,991` total tokens, raw logs cached under `runs/llm_raw/gemini-3.5-flash-lite/`) and generated `T7_llm_multiturn.csv`, `llm_scenarios_manifest.json`, and `fig7_llm_drift_curve.svg`.
