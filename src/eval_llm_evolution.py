#!/usr/bin/env python3
"""Step 2: Controlled Multi-Turn LLM Architecture Evolution Benchmark (30 sequences x 5 turns = 150 transitions).
Requires an actual LLM API key (GEMINI_API_KEY or OPENAI_API_KEY) or local OpenAI-compatible endpoint (LLM_BASE_URL).
Will NOT fabricate LLM outputs if no LLM backend is configured."""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "stabledot-killtest"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from dot_io import DotCluster, DotEdge, DotGraph, serialize_dot
from evaluate import _stats_summary, compute_hv_4d
from evaluate_v2 import NORM_HV_REF
from github_miner import _classify_edit
from methods import run_sequential_step
from metrics import compute_pair_metrics, get_graphviz_version, normalized_pareto_vec, render_dot
from real_dot_parser import parse_real_dot

SYSTEM_PROMPT = (
    "You are a software architect editing a Graphviz digraph (.dot) diagram. "
    "Apply the user's requested architectural change while preserving existing node IDs for unchanged components. "
    "Output ONLY valid Graphviz DOT code inside a ```dot ... ``` fenced block, with no extra commentary."
)

TURN_TEMPLATES = [
    ("T1_add", "Add a new component '{add_comp}' connected between '{u}' and '{v}' (and add a monitoring edge from '{add_comp}' to '{mon}')."),
    ("T2_refactor", "Clean up and standardize the formatting, indentation, and styling of the DOT file for readability without changing the logical nodes or edges."),
    ("T3_feedback", "Add a feedback/retry edge from '{fb_src}' back to '{fb_dst}' to handle transient failures."),
    ("T4_cluster_move", "Move component '{move_node}' into '{dst_cluster}' (or reorganize grouping if unclustered) to reflect updated service ownership."),
    ("T5_deprecate", "Remove deprecated component '{del_node}' and reroute any incoming/outgoing dependencies directly around it."),
]


def build_30_scenarios() -> List[Dict]:
    """Deterministically construct 30 realistic seed graphs (|V| in [12, 26]) across 3 domains + 5-turn prompts."""
    scenarios: List[Dict] = []
    domains = ["cloud_microservices", "ml_data_pipeline", "os_state_machine"]
    for idx in range(30):
        dom = domains[idx // 10]
        var = idx % 10
        g = DotGraph(name="Architecture", node_attrs={"shape": "box", "fontsize": "10"})

        if dom == "cloud_microservices":
            # 3 clusters: Edge/Auth, Core Services, Data/Async
            c0_nodes = ["client", "cdn", "api_gw", "auth_svc"] + ([f"waf_{var}"] if var % 2 == 0 else [])
            c1_nodes = ["order_svc", "payment_svc", "inventory_svc", "notify_svc"] + ([f"billing_{var}"] if var >= 4 else [])
            c2_nodes = ["pg_db", "redis_cache", "kafka_bus", "metrics_db"] + ([f"s3_store_{var}"] if var >= 6 else [])
            for n in c0_nodes + c1_nodes + c2_nodes:
                g.nodes[n] = {"label": n}
            g.clusters = [
                DotCluster("cluster_edge", {"label": "Edge & Auth"}, c0_nodes, [
                    DotEdge("client", "cdn"), DotEdge("cdn", "api_gw"), DotEdge("api_gw", "auth_svc")
                ] + ([DotEdge("cdn", f"waf_{var}"), DotEdge(f"waf_{var}", "api_gw")] if var % 2 == 0 else [])),
                DotCluster("cluster_core", {"label": "Core Services"}, c1_nodes, [
                    DotEdge("order_svc", "payment_svc"), DotEdge("order_svc", "inventory_svc"),
                    DotEdge("payment_svc", "notify_svc")
                ] + ([DotEdge("payment_svc", f"billing_{var}")] if var >= 4 else [])),
                DotCluster("cluster_data", {"label": "Data & Messaging"}, c2_nodes, [
                    DotEdge("kafka_bus", "metrics_db"), DotEdge("pg_db", "redis_cache")
                ] + ([DotEdge("kafka_bus", f"s3_store_{var}")] if var >= 6 else [])),
            ]
            g.edges = [
                DotEdge("api_gw", "order_svc"), DotEdge("api_gw", "inventory_svc"),
                DotEdge("order_svc", "pg_db"), DotEdge("order_svc", "redis_cache"),
                DotEdge("notify_svc", "kafka_bus"), DotEdge("auth_svc", "redis_cache"),
            ]
            params = {
                "add_comp": "rate_limiter", "u": "api_gw", "v": "order_svc", "mon": "metrics_db",
                "fb_src": "notify_svc", "fb_dst": "order_svc",
                "move_node": "notify_svc", "dst_cluster": "cluster_data",
                "del_node": "cdn",
            }
        elif dom == "ml_data_pipeline":
            nodes = [
                "raw_events", "ingest_api", "schema_val", "dedup", "feat_extract",
                "embed_gen", "train_split", "val_split", "trainer", "eval_gate",
                "model_reg", "batch_infer", "serving_api", "drift_mon"
            ] + [f"stage_ext_{k}" for k in range(var % 5)]
            for n in nodes:
                g.nodes[n] = {"label": n}
            c_ing = nodes[:4]
            c_trn = nodes[4:11]
            c_srv = nodes[11:]
            g.clusters = [
                DotCluster("cluster_ingest", {"label": "Ingestion"}, c_ing, [
                    DotEdge("raw_events", "ingest_api"), DotEdge("ingest_api", "schema_val"), DotEdge("schema_val", "dedup")
                ]),
                DotCluster("cluster_train", {"label": "Training"}, c_trn, [
                    DotEdge("feat_extract", "embed_gen"), DotEdge("feat_extract", "train_split"),
                    DotEdge("embed_gen", "val_split"), DotEdge("train_split", "trainer"),
                    DotEdge("val_split", "eval_gate"), DotEdge("trainer", "eval_gate"), DotEdge("eval_gate", "model_reg")
                ]),
                DotCluster("cluster_serve", {"label": "Serving"}, c_srv, [
                    DotEdge("batch_infer", "serving_api"), DotEdge("serving_api", "drift_mon")
                ] + [DotEdge("drift_mon", s) for s in c_srv[3:]]),
            ]
            g.edges = [
                DotEdge("dedup", "feat_extract"), DotEdge("model_reg", "batch_infer"), DotEdge("model_reg", "serving_api")
            ]
            params = {
                "add_comp": "feature_store", "u": "feat_extract", "v": "trainer", "mon": "drift_mon",
                "fb_src": "drift_mon", "fb_dst": "train_split",
                "move_node": "model_reg", "dst_cluster": "cluster_serve",
                "del_node": "dedup",
            }
        else:
            # OS / State-machine diagram (with cycles)
            nodes = [
                "INIT", "BOOT", "IDLE", "READY", "RUNNABLE", "RUNNING",
                "WAIT_IO", "WAIT_LOCK", "PREEMPTED", "SUSPENDED", "ZOMBIE", "CLEANUP", "HALT"
            ] + [f"IRQ_{k}" for k in range(1 + (var % 6))]
            for n in nodes:
                g.nodes[n] = {"label": n}
            g.edges = [
                DotEdge("INIT", "BOOT"), DotEdge("BOOT", "IDLE"), DotEdge("IDLE", "READY"),
                DotEdge("READY", "RUNNABLE"), DotEdge("RUNNABLE", "RUNNING"),
                DotEdge("RUNNING", "WAIT_IO"), DotEdge("RUNNING", "WAIT_LOCK"),
                DotEdge("RUNNING", "PREEMPTED"), DotEdge("PREEMPTED", "RUNNABLE"),
                DotEdge("WAIT_IO", "READY"), DotEdge("WAIT_LOCK", "READY"),
                DotEdge("WAIT_IO", "SUSPENDED"), DotEdge("SUSPENDED", "READY"),
                DotEdge("RUNNING", "ZOMBIE"), DotEdge("ZOMBIE", "CLEANUP"), DotEdge("CLEANUP", "HALT"),
            ] + [DotEdge("RUNNING", f"IRQ_{k}") for k in range(1 + (var % 6))] + [
                DotEdge(f"IRQ_{k}", "PREEMPTED") for k in range(1 + (var % 6))
            ]
            params = {
                "add_comp": "THROTTLED", "u": "READY", "v": "RUNNABLE", "mon": "CLEANUP",
                "fb_src": "CLEANUP", "fb_dst": "IDLE",
                "move_node": "WAIT_LOCK", "dst_cluster": "cluster_wait",
                "del_node": "BOOT",
            }

        dot_src = serialize_dot(g, sort_keys=False)
        turns = [{"turn": i + 1, "type": tname, "prompt": tmpl.format(**params)} for i, (tname, tmpl) in enumerate(TURN_TEMPLATES)]
        scenarios.append({
            "scenario_id": f"llm_seq_{idx:02d}",
            "domain": dom,
            "n_nodes": len(g.nodes),
            "n_edges": len(g.all_visible_edges()),
            "seed_dot": dot_src,
            "turns": turns,
        })
    return scenarios


def _load_dotenv_if_needed() -> None:
    """Safely load key=value pairs from ~/.env or workspace .env without printing values."""
    candidates = [
        Path.home() / ".env",
        Path(__file__).resolve().parent.parent / ".env",
    ]
    for env_path in candidates:
        if not env_path.exists():
            continue
        for raw_line in env_path.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k = k.strip()
            v = v.strip().strip('"').strip("'")
            if k and k not in os.environ and v:
                os.environ[k] = v


def detect_llm_backend() -> Optional[Dict[str, str]]:
    _load_dotenv_if_needed()
    if os.environ.get("GEMINI_API_KEY"):
        return {"provider": "gemini", "model": os.environ.get("STABLEDOT_LLM_MODEL", "gemini-2.5-flash")}
    if os.environ.get("OPENAI_API_KEY"):
        return {"provider": "openai", "model": os.environ.get("STABLEDOT_LLM_MODEL", "gpt-4o-mini")}
    if os.environ.get("LLM_BASE_URL"):
        return {"provider": "openai_compat", "model": os.environ.get("STABLEDOT_LLM_MODEL", "local")}
    return None


def list_gemini_models() -> None:
    import urllib.error
    import urllib.request

    _load_dotenv_if_needed()
    key = os.environ.get("GEMINI_API_KEY", "")
    if not key:
        print("GEMINI_API_KEY missing in env or ~/.env.", file=sys.stderr)
        sys.exit(2)
    req = urllib.request.Request(
        "https://generativelanguage.googleapis.com/v1beta/models?pageSize=200",
        headers={"x-goog-api-key": key},
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        print(f"Gemini models API returned HTTP {exc.code}: {exc.reason}", file=sys.stderr)
        sys.exit(1)
    except Exception as exc:
        print(f"Gemini models API request failed: {type(exc).__name__}", file=sys.stderr)
        sys.exit(1)

    for m in data.get("models", []):
        methods = m.get("supportedGenerationMethods", [])
        if "generateContent" not in methods:
            continue
        name = m.get("name", "").removeprefix("models/")
        disp = m.get("displayName", "")
        thinking = m.get("thinking", False)
        in_lim = m.get("inputTokenLimit", "")
        out_lim = m.get("outputTokenLimit", "")
        print(f"{name:38s} | {disp:34s} | thinking={thinking} | in={in_lim} out={out_lim}")


def call_gemini(
    model: str,
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.0,
    thinking_level: Optional[str] = "LOW",
    max_retries: int = 5,
) -> Dict:
    """Call Gemini generateContent REST API safely with backoff on 429/503."""
    import time
    import urllib.error
    import urllib.request

    key = os.environ.get("GEMINI_API_KEY", "")
    if not key:
        raise RuntimeError("GEMINI_API_KEY not set")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    gen_cfg: Dict = {"temperature": float(temperature)}
    if thinking_level:
        gen_cfg["thinkingConfig"] = {"thinkingLevel": thinking_level.upper()}
    payload = {
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": gen_cfg,
    }
    raw_bytes = json.dumps(payload).encode("utf-8")

    last_err = ""
    for attempt in range(max_retries):
        req = urllib.request.Request(
            url,
            data=raw_bytes,
            headers={"Content-Type": "application/json", "x-goog-api-key": key},
        )
        t0 = time.time()
        try:
            with urllib.request.urlopen(req, timeout=90) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            latency_ms = (time.time() - t0) * 1000.0
            cands = data.get("candidates", [])
            parts = cands[0].get("content", {}).get("parts", []) if cands else []
            # Skip any thought parts if present; join visible text parts
            text_parts = [p.get("text", "") for p in parts if not p.get("thought") and "text" in p]
            text = "\n".join(text_parts).strip()
            return {
                "ok": bool(text),
                "text": text,
                "usage": data.get("usageMetadata", {}),
                "latency_ms": round(latency_ms, 1),
                "finish_reason": cands[0].get("finishReason", "") if cands else "",
                "attempts": attempt + 1,
            }
        except urllib.error.HTTPError as exc:
            body_err = exc.read().decode("utf-8", errors="replace")[:400]
            last_err = f"HTTP {exc.code}: {body_err}"
            if exc.code in (429, 500, 502, 503, 504) and attempt + 1 < max_retries:
                wait_s = min(65.0, 4.0 * (2 ** attempt))
                time.sleep(wait_s)
                continue
            return {"ok": False, "error": last_err, "attempts": attempt + 1}
        except Exception as exc:
            last_err = f"{type(exc).__name__}: {exc}"
            if attempt + 1 < max_retries:
                time.sleep(min(30.0, 3.0 * (2 ** attempt)))
                continue
            return {"ok": False, "error": last_err, "attempts": attempt + 1}
    return {"ok": False, "error": last_err, "attempts": max_retries}


def _extract_fenced_dot(text: str) -> Optional[str]:
    """Extract Graphviz DOT block from markdown fence or raw digraph block."""
    m = re.search(r"```(?:dot|graphviz)?\s*\n(.*?)```", text, flags=re.DOTALL | re.IGNORECASE)
    if m:
        cand = m.group(1).strip()
        if cand:
            return cand
    m2 = re.search(r"((?:strict\s+)?digraph\b.*)", text, flags=re.DOTALL | re.IGNORECASE)
    if m2:
        raw = m2.group(1).strip()
        # Trim up to matching final '}'
        end_idx = raw.rfind("}")
        if end_idx != -1:
            return raw[: end_idx + 1].strip()
    return None


def _generate_valid_dot_turn(
    model: str,
    thinking_level: Optional[str],
    cur_dot: str,
    turn_prompt: str,
    max_syntax_retries: int = 2,
) -> Dict:
    """Call Gemini for a single turn with parse + Graphviz render validation and syntax retries."""
    base_user = (
        "Current Graphviz DOT file:\n```dot\n"
        + cur_dot.strip()
        + "\n```\n\nRequested edit:\n"
        + turn_prompt
    )
    user_msg = base_user
    total_usage = {"promptTokenCount": 0, "candidatesTokenCount": 0, "thoughtsTokenCount": 0, "totalTokenCount": 0}
    total_latency = 0.0
    raw_attempts: List[Dict] = []

    for syn_try in range(max_syntax_retries + 1):
        res = call_gemini(
            model=model,
            system_prompt=SYSTEM_PROMPT,
            user_prompt=user_msg,
            temperature=0.0,
            thinking_level=thinking_level,
            max_retries=7,
        )
        raw_attempts.append(res)
        total_latency += float(res.get("latency_ms") or 0.0)
        u = res.get("usage") or {}
        for k in total_usage:
            total_usage[k] += int(u.get(k) or 0)

        if not res.get("ok"):
            return {
                "ok": False,
                "error": res.get("error", "api_failure"),
                "syntax_retries": syn_try,
                "usage": total_usage,
                "latency_ms": round(total_latency, 1),
                "raw_attempts": raw_attempts,
            }

        dot_cand = _extract_fenced_dot(res["text"])
        err_msg = ""
        if dot_cand is None:
            err_msg = "No ```dot ... ``` block / digraph found in output."
        else:
            parsed = parse_real_dot(dot_cand)
            if parsed is None:
                err_msg = "DOT syntax failed `dot -Tcanon` parsing."
            else:
                lay = render_dot(dot_cand)
                if not lay.ok:
                    err_msg = f"Graphviz render failed: {lay.error}"
                else:
                    return {
                        "ok": True,
                        "dot_src": dot_cand,
                        "raw_text": res["text"],
                        "syntax_retries": syn_try,
                        "usage": total_usage,
                        "latency_ms": round(total_latency, 1),
                        "raw_attempts": raw_attempts,
                    }

        if syn_try < max_syntax_retries:
            user_msg = (
                base_user
                + f"\n\nYour previous DOT output failed validation with error: {err_msg}\n"
                + "Fix the syntax cleanly and output ONLY a valid ```dot ... ``` fenced digraph."
            )

    return {
        "ok": False,
        "error": "exhausted_syntax_retries",
        "syntax_retries": max_syntax_retries,
        "usage": total_usage,
        "latency_ms": round(total_latency, 1),
        "raw_attempts": raw_attempts,
    }


def _plot_fig7(eval_records: List[Dict], out_svg: Path, model_id: str) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    turns = [0, 1, 2, 3, 4, 5]
    methods_plot = [
        ("B0", "B0 (Raw LLM)", "#7f8c8d", "--", "o"),
        ("B1", "B1 (Canonical)", "#3498db", ":", "v"),
        ("B4", "B4 (Static All)", "#c0392b", "-.", "D"),
        ("B4_prefilt", "B4_prefilt", "#e67e22", "-", "s"),
        ("B6a", "B6a (Backward)", "#8e44ad", "--", "^"),
        ("B6c_guard", "B6c_guard (StableDOT)", "#27ae60", "-", "*"),
    ]

    fig, axes = plt.subplots(1, 2, figsize=(11.6, 4.5))
    ax0, ax1 = axes

    # Left panel: Cumulative Drift D_pos (0 -> t)
    for m, lbl, col, ls, mk in methods_plot:
        meds, q25, q75 = [0.0], [0.0], [0.0]
        for t in range(1, 6):
            vals = [
                float(sc["turns"][t - 1]["methods"][m]["cum_metrics"]["d_pos"])
                for sc in eval_records
                if sc["turns"][t - 1]["methods"][m]["cum_metrics"].get("ok", 0.0) > 0.5
                and sc["turns"][t - 1]["methods"][m]["cum_metrics"].get("d_pos") is not None
            ]
            if vals:
                meds.append(float(np.median(vals)))
                q25.append(float(np.percentile(vals, 25)))
                q75.append(float(np.percentile(vals, 75)))
            else:
                meds.append(0.0)
                q25.append(0.0)
                q75.append(0.0)
        lw = 2.6 if m == "B6c_guard" else 1.7
        ms = 9 if m == "B6c_guard" else 5.5
        ax0.plot(turns, meds, label=lbl, color=col, linestyle=ls, marker=mk, linewidth=lw, markersize=ms)
        if m in ("B0", "B6c_guard"):
            ax0.fill_between(turns, q25, q75, color=col, alpha=0.12)

    ax0.axvline(2.0, color="#7f8c8d", linestyle=":", linewidth=1.0, alpha=0.7)
    ax0.text(2.06, 0.01, "T2: Refactor\n(re-serialization)", fontsize=7.5, color="#555555")
    ax0.set_xticks(turns)
    ax0.set_xlabel("LLM Edit Turn $t$")
    ax0.set_ylabel("Cumulative Drift $D_{\\mathrm{pos}}(0 \\to t)$ (lower = better)")
    ax0.set_title(f"Cumulative Multi-Turn Drift ({model_id}, n={len(eval_records)})", fontsize=9.8)
    ax0.grid(True, alpha=0.3)
    ax0.legend(fontsize=7.5, loc="upper left")

    # Right panel: Cumulative Order Retention R_order (0 -> t) & Active/Candidate Ratio (inset/twin)
    for m, lbl, col, ls, mk in methods_plot:
        meds = [1.0]
        for t in range(1, 6):
            vals = [
                float(sc["turns"][t - 1]["methods"][m]["cum_metrics"]["r_order"])
                for sc in eval_records
                if sc["turns"][t - 1]["methods"][m]["cum_metrics"].get("ok", 0.0) > 0.5
                and sc["turns"][t - 1]["methods"][m]["cum_metrics"].get("r_order") is not None
            ]
            meds.append(float(np.median(vals)) if vals else 0.0)
        lw = 2.6 if m == "B6c_guard" else 1.7
        ms = 9 if m == "B6c_guard" else 5.5
        ax1.plot(turns, meds, label=lbl, color=col, linestyle=ls, marker=mk, linewidth=lw, markersize=ms)

    ax1.axvline(2.0, color="#7f8c8d", linestyle=":", linewidth=1.0, alpha=0.7)
    ax1.set_xticks(turns)
    ax1.set_ylim(0.45, 1.03)
    ax1.set_xlabel("LLM Edit Turn $t$")
    ax1.set_ylabel("Cumulative Horizontal Order Retention $R_{\\mathrm{order}}(0 \\to t)$")
    ax1.set_title("Cumulative Ordering Continuity Across 5 Turns", fontsize=9.8)
    ax1.grid(True, alpha=0.3)
    ax1.legend(fontsize=7.5, loc="lower left")

    fig.tight_layout()
    fig.savefig(out_svg, format="svg")
    plt.close(fig)


def evaluate_all_scenarios(
    raw_scenarios: List[Dict],
    gv_ver: str,
    model_id: str,
    thinking_level: str,
    ev_dir: Path,
    raw_dir: Path,
) -> None:
    methods_order = ["B0", "B1", "B2", "B3", "B4", "B4_prefilt", "B6a", "B6c", "B6c_guard"]
    eval_records: List[Dict] = []

    for sc_raw in raw_scenarios:
        g0_dot = sc_raw["seed_dot"]
        g0_raw = parse_real_dot(g0_dot)
        assert g0_raw is not None
        g0_canon = g0_raw.canonicalize()
        s0_canon_dot = serialize_dot(g0_canon, sort_keys=True)
        l0_raw = render_dot(g0_dot)
        l0_canon = render_dot(s0_canon_dot)

        prev_canon_g = g0_canon
        prev_raw_g = g0_raw
        prev_canon_lt = l0_canon
        prev_layouts = {m: (l0_raw if m == "B0" else l0_canon) for m in methods_order}
        anchor0 = {m: (l0_raw if m == "B0" else l0_canon) for m in methods_order}

        turn_evals: List[Dict] = []
        for tr in sc_raw["turns"]:
            if not tr.get("ok"):
                raise RuntimeError(f"Scenario {sc_raw['scenario_id']} turn {tr['turn']} missing valid DOT")
            cur_dot = tr["dot_src"]
            cur_g = parse_real_dot(cur_dot)
            assert cur_g is not None
            cur_canon = cur_g.canonicalize()
            edit_cls = _classify_edit(prev_raw_g, cur_g)

            outcomes = run_sequential_step(
                gt_canon=prev_canon_g,
                gt1_raw_dot=cur_dot,
                gt1_canon=cur_canon,
                prev_layouts=prev_layouts,
                fallback_canon_lt=prev_canon_lt,
            )

            l_b0 = outcomes["B0"].layout
            m_recs: Dict[str, Dict] = {}
            next_prev_layouts: Dict[str, LayoutResult] = {}
            for m in methods_order:
                out = outcomes[m]
                step_m = out.metrics
                cum_m = compute_pair_metrics(anchor0[m], out.layout, l_b0)
                sv = normalized_pareto_vec(step_m)
                cv = normalized_pareto_vec(cum_m)
                m_recs[m] = {
                    "step_metrics": step_m,
                    "cum_metrics": cum_m,
                    "step_hv": compute_hv_4d([sv], NORM_HV_REF) if sv is not None else 0.0,
                    "cum_hv": compute_hv_4d([cv], NORM_HV_REF) if cv is not None else 0.0,
                    "dot_calls": out.dot_calls,
                    "active_constraints": out.active_constraints,
                    "candidate_constraints": out.candidate_constraints,
                }
                next_prev_layouts[m] = out.layout

            prev_layouts = next_prev_layouts
            prev_canon_g = cur_canon
            prev_raw_g = cur_g
            prev_canon_lt = outcomes["B1"].layout

            turn_evals.append({
                "turn": tr["turn"],
                "type": tr["type"],
                "edit_class": edit_cls,
                "syntax_retries": tr.get("syntax_retries", 0),
                "usage": tr.get("usage", {}),
                "latency_ms": tr.get("latency_ms", 0.0),
                "n_nodes": len(cur_g.nodes),
                "n_edges": len(cur_g.all_visible_edges()),
                "methods": m_recs,
            })

        eval_records.append({
            "scenario_id": sc_raw["scenario_id"],
            "domain": sc_raw["domain"],
            "turns": turn_evals,
        })

    (raw_dir / "llm_eval_results.json").write_text(json.dumps(eval_records, indent=2), encoding="utf-8")

    # Flatten transitions for T7_llm_multiturn.csv
    all_tr = [
        (sc["scenario_id"], tr)
        for sc in eval_records
        for tr in sc["turns"]
    ]
    slices: List[Tuple[str, str, List[Tuple[str, Dict]]]] = [
        (f"T{t}", eval_records[0]["turns"][t - 1]["type"], [(sc["scenario_id"], sc["turns"][t - 1]) for sc in eval_records])
        for t in range(1, 6)
    ]
    slices.append(("ALL_TURNS", "T1-T5", all_tr))
    e1_tr = [(sid, tr) for sid, tr in all_tr if tr["edit_class"] == "E1"]
    if e1_tr:
        slices.append(("E1_ISO_TURNS", "isomorphic_E1", e1_tr))
    t2_e1 = [(sid, tr) for sid, tr in all_tr if tr["turn"] == 2 and tr["edit_class"] == "E1"]
    if t2_e1:
        slices.append(("T2_E1_REFACTOR", "T2_isomorphic_E1", t2_e1))

    t7_rows = []
    for scope_lbl, ttype, subset in slices:
        n_sub = len(subset)
        for m in methods_order:
            out_lbl = "B6c_best" if m == "B6c" else m
            ok_step = [tr["methods"][m]["step_metrics"] for _, tr in subset if tr["methods"][m]["step_metrics"].get("ok", 0.0) > 0.5]
            ok_cum = [tr["methods"][m]["cum_metrics"] for _, tr in subset if tr["methods"][m]["cum_metrics"].get("ok", 0.0) > 0.5]
            shvs = [float(tr["methods"][m]["step_hv"]) for _, tr in subset]
            chvs = [float(tr["methods"][m]["cum_hv"]) for _, tr in subset]
            act_c = [float(tr["methods"][m]["active_constraints"]) for _, tr in subset]
            cnd_c = [float(tr["methods"][m]["candidate_constraints"]) for _, tr in subset]

            sdp = _stats_summary([float(x["d_pos"]) for x in ok_step if x["d_pos"] is not None])
            sro = _stats_summary([float(x["r_order"]) for x in ok_step if x["r_order"] is not None])
            sdc = _stats_summary([float(x["delta_cross"]) for x in ok_step if x["delta_cross"] is not None])
            sad = _stats_summary([float(x["q_area_dist"]) for x in ok_step if x["q_area_dist"] is not None])
            shv = _stats_summary(shvs)

            cdp = _stats_summary([float(x["d_pos"]) for x in ok_cum if x["d_pos"] is not None])
            crr = _stats_summary([float(x["r_rank"]) for x in ok_cum if x["r_rank"] is not None])
            cro = _stats_summary([float(x["r_order"]) for x in ok_cum if x["r_order"] is not None])
            chv = _stats_summary(chvs)

            t7_rows.append([
                scope_lbl, ttype, out_lbl, n_sub, round(1.0 - len(ok_step) / max(1, n_sub), 4),
                round(sdp["med"] or 0.0, 4), round(sdp["iqr"] or 0.0, 4),
                round(sro["med"] or 1.0, 4), round(sdc["med"] or 0.0, 1), round(sad["med"] or 0.0, 4),
                round(shv["med"] or 0.0, 4), round(shv["mean"] or 0.0, 4),
                round(cdp["med"] or 0.0, 4), round(cdp["iqr"] or 0.0, 4), round(cdp["p90"] or 0.0, 4),
                round(crr["med"] or 1.0, 4), round(cro["med"] or 1.0, 4),
                round(chv["med"] or 0.0, 4), round(chv["mean"] or 0.0, 4),
                round(float(np.median(act_c)) if act_c else 0.0, 1),
                round(float(np.median(cnd_c)) if cnd_c else 0.0, 1),
            ])

    with (ev_dir / "tables" / "T7_llm_multiturn.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow([
            "turn_scope", "turn_type", "method", "n", "fail_rate",
            "step_d_pos_med", "step_d_pos_iqr", "step_r_order_med", "step_delta_cross_med",
            "step_q_area_dist_med", "step_norm_hv_med", "step_norm_hv_mean",
            "cum_d_pos_med", "cum_d_pos_iqr", "cum_d_pos_p90", "cum_r_rank_med", "cum_r_order_med",
            "cum_norm_hv_med", "cum_norm_hv_mean", "active_c_med", "cand_c_med",
        ])
        w.writerows(t7_rows)

    _plot_fig7(eval_records, ev_dir / "figures" / "fig7_llm_drift_curve.svg", model_id=model_id)

    # Export clean llm_scenarios_manifest.json (zero raw secrets, clean summary)
    from collections import Counter
    edit_counts = Counter(tr["edit_class"] for _, tr in all_tr)
    t2_all = [tr for _, tr in all_tr if tr["turn"] == 2]
    t2_e1_list = [tr for tr in t2_all if tr["edit_class"] == "E1"]
    t2_b0_drift = sum(
        1 for tr in t2_e1_list if float(tr["methods"]["B0"]["step_metrics"].get("d_pos") or 0.0) > 0.01
    )
    e1_b0_drift = sum(
        1 for _, tr in e1_tr if float(tr["methods"]["B0"]["step_metrics"].get("d_pos") or 0.0) > 0.01
    )
    usage_totals = {"prompt_tokens": 0, "candidates_tokens": 0, "thoughts_tokens": 0, "total_tokens": 0}
    total_retries = 0
    for sc in eval_records:
        for tr in sc["turns"]:
            total_retries += int(tr.get("syntax_retries", 0))
            u = tr.get("usage") or {}
            usage_totals["prompt_tokens"] += int(u.get("promptTokenCount") or 0)
            usage_totals["candidates_tokens"] += int(u.get("candidatesTokenCount") or 0)
            usage_totals["thoughts_tokens"] += int(u.get("thoughtsTokenCount") or 0)
            usage_totals["total_tokens"] += int(u.get("totalTokenCount") or 0)

    manifest_obj = {
        "provider": "gemini",
        "model_id": model_id,
        "temperature": 0.0,
        "thinking_level": thinking_level,
        "system_prompt": SYSTEM_PROMPT,
        "graphviz_version": gv_ver,
        "n_scenarios": len(eval_records),
        "n_transitions": len(all_tr),
        "total_syntax_retries": total_retries,
        "usage_totals": usage_totals,
        "edit_class_counts": dict(edit_counts),
        "turn2_total": len(t2_all),
        "turn2_isomorphic_e1_count": len(t2_e1_list),
        "turn2_e1_b0_drift_over_0_01": t2_b0_drift,
        "all_e1_b0_drift_over_0_01": e1_b0_drift,
        "scenarios": [
            {
                "scenario_id": sc["scenario_id"],
                "domain": sc["domain"],
                "seed_nodes": len(parse_real_dot(sc["seed_dot"]).nodes),
                "turns": [
                    {
                        "turn": tr["turn"],
                        "type": tr["type"],
                        "edit_class": ev["edit_class"],
                        "syntax_retries": tr.get("syntax_retries", 0),
                    }
                    for tr, ev in zip(sc["turns"], ev_sc["turns"])
                ],
            }
            for sc, ev_sc in zip(raw_scenarios, eval_records)
        ],
    }
    (ev_dir / "datasets" / "llm_scenarios_manifest.json").write_text(json.dumps(manifest_obj, indent=2), encoding="utf-8")
    print(
        f"Saved T7_llm_multiturn.csv, llm_scenarios_manifest.json, fig7_llm_drift_curve.svg | "
        f"edit_counts={dict(edit_counts)} | retries={total_retries} | tokens={usage_totals['total_tokens']}",
        flush=True,
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="Validate 30 seed scenarios & prompts without calling an LLM.")
    parser.add_argument("--list-models", action="store_true", help="List available Gemini generateContent models safely.")
    parser.add_argument("--probe", action="store_true", help="Run 1 live API probe on llm_seq_00 Turn 1.")
    parser.add_argument("--eval-only", action="store_true", help="Recompute T7/manifest/fig7 from cached runs/llm_raw/*.json.")
    parser.add_argument("--sleep-s", type=float, default=1.5, help="Pause between API requests to stay friendly to rate limits.")
    parser.add_argument("--model", default=os.environ.get("STABLEDOT_LLM_MODEL", "gemini-3-flash-preview"))
    parser.add_argument("--thinking-level", default="LOW", choices=["LOW", "MEDIUM", "HIGH", "NONE"])
    args = parser.parse_args()

    if args.list_models:
        list_gemini_models()
        return

    os.environ["STABLEDOT_DOT_BIN"] = "/home/avalopizzaro/.local/gv12/bin/dot"
    scenarios = build_30_scenarios()
    for sc in scenarios:
        res = render_dot(sc["seed_dot"])
        if not res.ok:
            raise RuntimeError(f"Seed scenario {sc['scenario_id']} failed dot render: {res.error}")

    if args.dry_run:
        print(f"Dry-run OK: {len(scenarios)} scenarios x 5 turns = {len(scenarios)*5} transitions validated on Graphviz 14.1.2.")
        return

    _load_dotenv_if_needed()
    root = Path(__file__).resolve().parent.parent
    raw_dir = root / "runs" / "llm_raw" / args.model.replace("/", "_")
    ev_dir = root / "paper_evidence"
    raw_dir.mkdir(parents=True, exist_ok=True)
    gv_ver = get_graphviz_version("/home/avalopizzaro/.local/gv12/bin/dot")

    if args.probe:
        sc = scenarios[0]
        tl = None if args.thinking_level == "NONE" else args.thinking_level
        res = call_gemini(
            model=args.model,
            system_prompt=SYSTEM_PROMPT,
            user_prompt=sc["seed_dot"] + "\n\nEdit instruction:\n" + sc["turns"][0]["prompt"],
            temperature=0.0,
            thinking_level=tl,
            max_retries=3,
        )
        print("Probe result ok:", res.get("ok"), "attempts:", res.get("attempts"), "latency_ms:", res.get("latency_ms"))
        print("Usage:", res.get("usage"))
        if not res.get("ok"):
            print("Error:", res.get("error"))
        else:
            print("Output head:\n", res["text"][:400])
        return

    if not args.eval_only:
        key = os.environ.get("GEMINI_API_KEY", "")
        if not key:
            print(
                "BLOCKED: Step 2 requires GEMINI_API_KEY in env or ~/.env. Refusing to fabricate LLM outputs.",
                file=sys.stderr,
            )
            sys.exit(2)

    tl = None if args.thinking_level == "NONE" else args.thinking_level
    raw_scenarios: List[Dict] = []

    for idx, sc in enumerate(scenarios):
        cache_p = raw_dir / f"{sc['scenario_id']}.json"
        if cache_p.exists():
            cached = json.loads(cache_p.read_text(encoding="utf-8"))
            if (
                cached.get("model_id") == args.model
                and cached.get("thinking_level") == args.thinking_level
                and len(cached.get("turns", [])) == 5
                and all(t.get("ok") for t in cached["turns"])
            ):
                raw_scenarios.append(cached)
                print(f"  [{idx+1}/{len(scenarios)}] {sc['scenario_id']} (cached)", flush=True)
                continue

        if args.eval_only:
            raise RuntimeError(f"--eval-only specified but missing valid cache for {sc['scenario_id']}")

        cur_dot = sc["seed_dot"]
        turn_logs: List[Dict] = []
        for tspec in sc["turns"]:
            out = _generate_valid_dot_turn(
                model=args.model,
                thinking_level=tl,
                cur_dot=cur_dot,
                turn_prompt=tspec["prompt"],
                max_syntax_retries=2,
            )
            if not out.get("ok"):
                raise RuntimeError(
                    f"LLM call failed on {sc['scenario_id']} turn {tspec['turn']}: {out.get('error')}"
                )
            cur_dot = out["dot_src"]
            turn_logs.append({
                "turn": tspec["turn"],
                "type": tspec["type"],
                "prompt": tspec["prompt"],
                "ok": True,
                "dot_src": cur_dot,
                "raw_text": out["raw_text"],
                "syntax_retries": out["syntax_retries"],
                "usage": out["usage"],
                "latency_ms": out["latency_ms"],
            })
            if args.sleep_s > 0:
                time.sleep(args.sleep_s)

        sc_rec = {
            "scenario_id": sc["scenario_id"],
            "domain": sc["domain"],
            "model_id": args.model,
            "temperature": 0.0,
            "thinking_level": args.thinking_level,
            "seed_dot": sc["seed_dot"],
            "turns": turn_logs,
        }
        cache_p.write_text(json.dumps(sc_rec, indent=2), encoding="utf-8")
        raw_scenarios.append(sc_rec)
        tot_tok = sum(int(t["usage"].get("totalTokenCount") or 0) for t in turn_logs)
        tot_ret = sum(int(t.get("syntax_retries", 0)) for t in turn_logs)
        print(
            f"  [{idx+1}/{len(scenarios)}] {sc['scenario_id']} ({sc['domain']}): "
            f"5/5 turns valid | retries={tot_ret} | tokens={tot_tok}",
            flush=True,
        )

    print(f"Evaluating 30 x 5 sequential transitions on {gv_ver}...", flush=True)
    evaluate_all_scenarios(
        raw_scenarios=raw_scenarios,
        gv_ver=gv_ver,
        model_id=args.model,
        thinking_level=args.thinking_level,
        ev_dir=ev_dir,
        raw_dir=raw_dir,
    )


if __name__ == "__main__":
    main()
