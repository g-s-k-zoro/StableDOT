#!/usr/bin/env python3
"""Step 1a: Mine 150-250 verified sequential .dot/.gv commit pairs from >= 25 distinct public GitHub repos."""

from __future__ import annotations

import csv
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "stabledot-killtest"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from methods import _tarjan_cycle_nodes
from metrics import render_dot
from real_dot_parser import parse_real_dot

GV_141 = "/home/avalopizzaro/.local/gv12/bin/dot"

SEARCH_QUERIES = [
    ('language:"Graphviz (DOT)"', 1),
    ('language:"Graphviz (DOT)"', 2),
    ('language:"Graphviz (DOT)"', 3),
    ("topic:graphviz", 1),
    ("graphviz digraph", 1),
    ("graphviz state machine", 1),
    ("graphviz dot architecture", 1),
    ("graphviz dependency graph", 1),
]


def _github_search_repos(query: str, page: int = 1, per_page: int = 100) -> List[Dict]:
    q = urllib.parse.quote(query)
    url = f"https://api.github.com/search/repositories?q={q}&sort=stars&order=desc&per_page={per_page}&page={page}"
    req = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "stabledot-research-miner/1.0",
        },
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data.get("items", [])


def collect_candidate_repos(cache_dir: Path, target_repos: int = 350) -> List[Dict]:
    repo_list_path = cache_dir / "candidate_repos_v2.json"
    if repo_list_path.exists():
        cached = json.loads(repo_list_path.read_text(encoding="utf-8"))
        if len(cached) >= target_repos // 2:
            return cached

    seen: Dict[str, Dict] = {}
    # Seed with any already-cloned repos from previous runs first
    old_cache = cache_dir / "candidate_repos.json"
    if old_cache.exists():
        for it in json.loads(old_cache.read_text(encoding="utf-8")):
            fn = it.get("full_name")
            if fn and (cache_dir / "clones" / fn.replace("/", "__")).exists():
                it["dot_primary"] = 0
                seen[fn] = it

    for idx, (q, page) in enumerate(SEARCH_QUERIES):
        if idx > 0:
            time.sleep(6.5)  # Respect unauthenticated search rate limit (10/min)
        try:
            items = _github_search_repos(q, page=page, per_page=100)
        except Exception as exc:
            print(f"  Search query '{q}' (p{page}) warning: {exc}", flush=True)
            continue
        is_dot_lang = "Graphviz (DOT)" in q
        for it in items:
            fn = it.get("full_name")
            if not fn:
                continue
            if it.get("archived") or it.get("fork"):
                continue
            size_kb = int(it.get("size") or 0)
            if size_kb <= 0 or size_kb > 60000:
                continue
            if fn in seen:
                if is_dot_lang:
                    seen[fn]["dot_primary"] = 0
                continue
            lic = (it.get("license") or {}).get("spdx_id") or "NOASSERTION"
            seen[fn] = {
                "full_name": fn,
                "html_url": it.get("html_url", f"https://github.com/{fn}"),
                "clone_url": it.get("clone_url", f"https://github.com/{fn}.git"),
                "license": lic,
                "stars": int(it.get("stargazers_count") or 0),
                "size_kb": size_kb,
                "dot_primary": 0 if is_dot_lang else 1,
            }
        print(f"  Query '{q}' (p{page}): collected total {len(seen)} unique candidate repos", flush=True)
        if len(seen) >= target_repos:
            break

    # Prioritize DOT-primary repos first, then permissive OSI licenses, then stars
    osi_pref = {"MIT", "Apache-2.0", "BSD-3-Clause", "BSD-2-Clause", "ISC", "MPL-2.0", "CC0-1.0", "Unlicense"}
    repos = sorted(
        seen.values(),
        key=lambda r: (r.get("dot_primary", 1), 0 if r["license"] in osi_pref else 1, -r["stars"], r["full_name"]),
    )
    repo_list_path.write_text(json.dumps(repos, indent=2), encoding="utf-8")
    return repos


def _classify_edit(gt, gt1) -> str:
    vt = set(gt.nodes.keys())
    v1 = set(gt1.nodes.keys())
    et = {(e.src, e.dst) for e in gt.all_visible_edges()}
    e1 = {(e.src, e.dst) for e in gt1.all_visible_edges()}
    ct = gt.node_to_cluster()
    c1 = gt1.node_to_cluster()

    v_add = v1 - vt
    v_del = vt - v1
    e_add = e1 - et
    e_del = et - e1
    c_moved = {n for n in (vt & v1) if ct.get(n) != c1.get(n)}

    if not v_add and not v_del and not e_add and not e_del and not c_moved:
        return "E1"
    if (v_add or e_add) and not v_del and not e_del and not c_moved:
        # Check if new edges introduce a new cycle
        cyc_t = _tarjan_cycle_nodes(gt)
        cyc_1 = _tarjan_cycle_nodes(gt1)
        if not (cyc_1 - cyc_t):
            return "E2"
        return "E4"
    if (v_del or e_del) and not v_add and not e_add and not c_moved:
        return "E3"
    return "E4"


def _size_bucket(n_nodes: int) -> str:
    if n_nodes <= 20:
        return "small"
    if n_nodes <= 50:
        return "medium"
    return "large"


def _clone_and_extract_repo(
    repo: Dict,
    clones_dir: Path,
    pairs_dir: Path,
    seen_hashes: Set[str],
    max_per_repo: int = 10,
    max_per_file: int = 4,
) -> List[Dict]:
    slug = repo["full_name"].replace("/", "__")
    rdir = clones_dir / slug
    if not rdir.exists():
        try:
            proc = subprocess.run(
                ["git", "clone", "--filter=blob:none", "--no-checkout", "--quiet", repo["clone_url"], str(rdir)],
                capture_output=True,
                text=True,
                timeout=25,
            )
            if proc.returncode != 0:
                shutil.rmtree(rdir, ignore_errors=True)
                return []
        except Exception:
            shutil.rmtree(rdir, ignore_errors=True)
            return []

    # Find all .dot/.gv files touched by >= 2 commits
    try:
        log_out = subprocess.check_output(
            ["git", "-C", str(rdir), "log", "--name-only", "--pretty=format:COMMIT:%H", "--", "*.dot", "*.gv"],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=15,
        )
    except Exception:
        return []

    file_commits: Dict[str, List[str]] = {}
    cur_sha = ""
    for ln in log_out.splitlines():
        ln = ln.strip()
        if not ln:
            continue
        if ln.startswith("COMMIT:"):
            cur_sha = ln[7:]
        elif cur_sha and (ln.endswith(".dot") or ln.endswith(".gv")):
            lst = file_commits.setdefault(ln, [])
            if cur_sha not in lst:
                lst.append(cur_sha)

    # Filter files with >= 2 commits (note git log gives newest->oldest, reverse to chronological)
    multi_files = [(fp, list(reversed(shas))) for fp, shas in file_commits.items() if len(shas) >= 2]
    if not multi_files:
        return []

    os.environ["STABLEDOT_DOT_BIN"] = GV_141
    extracted: List[Dict] = []

    for fp, shas in multi_files:
        if len(extracted) >= max_per_repo:
            break
        file_pairs = 0
        for i in range(len(shas) - 1):
            if len(extracted) >= max_per_repo or file_pairs >= max_per_file:
                break
            sha_prev, sha_curr = shas[i], shas[i + 1]
            try:
                src_t = subprocess.check_output(
                    ["git", "-C", str(rdir), "show", f"{sha_prev}:{fp}"],
                    text=True,
                    errors="replace",
                    stderr=subprocess.DEVNULL,
                    timeout=10,
                )
                src_1 = subprocess.check_output(
                    ["git", "-C", str(rdir), "show", f"{sha_curr}:{fp}"],
                    text=True,
                    errors="replace",
                    stderr=subprocess.DEVNULL,
                    timeout=10,
                )
            except Exception:
                continue

            if src_t == src_1 or len(src_t) > 100_000 or len(src_1) > 100_000:
                continue

            gt = parse_real_dot(src_t)
            gt1 = parse_real_dot(src_1)
            if gt is None or gt1 is None:
                continue

            nv_t, nv_1 = len(gt.nodes), len(gt1.nodes)
            ne_t, ne_1 = len(gt.all_visible_edges()), len(gt1.all_visible_edges())
            if not (8 <= nv_t <= 120 and 8 <= nv_1 <= 120):
                continue
            if ne_t < 4 or ne_1 < 4:
                continue
            surv = len(set(gt.nodes.keys()) & set(gt1.nodes.keys()))
            if surv < 6:
                continue

            lt = render_dot(src_t, timeout=5.0)
            lt1 = render_dot(src_1, timeout=5.0)
            if not lt.ok or not lt1.ok:
                continue

            # Deduplicate identical pairs across repos/branches
            h = hashlib.sha256((src_t.strip() + "\n---\n" + src_1.strip()).encode("utf-8")).hexdigest()[:16]
            if h in seen_hashes:
                continue
            seen_hashes.add(h)

            edit_cls = _classify_edit(gt, gt1)
            has_clusters = bool(gt.clusters or gt1.clusters)
            has_cycles = bool(_tarjan_cycle_nodes(gt) or _tarjan_cycle_nodes(gt1))

            pid = f"gh_{len(seen_hashes):04d}_{slug[:24]}"
            p_t = pairs_dir / f"{pid}_Gt.dot"
            p_1 = pairs_dir / f"{pid}_Gt1.dot"
            p_t.write_text(src_t, encoding="utf-8")
            p_1.write_text(src_1, encoding="utf-8")

            extracted.append(
                {
                    "pair_id": pid,
                    "repo": repo["full_name"],
                    "repo_url": repo["html_url"],
                    "license": repo["license"],
                    "file_path": fp,
                    "sha_prev": sha_prev,
                    "sha_curr": sha_curr,
                    "n_nodes_t": nv_t,
                    "n_nodes_t1": nv_1,
                    "n_edges_t": ne_t,
                    "n_edges_t1": ne_1,
                    "n_surviving": surv,
                    "has_clusters": int(has_clusters),
                    "has_cycles": int(has_cycles),
                    "edit_class": edit_cls,
                    "size_bucket": _size_bucket(nv_1),
                    "rankdir": lt1.rankdir,
                    "gt_path": str(p_t),
                    "gt1_path": str(p_1),
                }
            )
            file_pairs += 1

    return extracted


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    cache_dir = root / "cache" / "github_miner"
    clones_dir = cache_dir / "clones"
    pairs_dir = root / "data_raw" / "github_pairs"
    for d in (cache_dir, clones_dir, pairs_dir):
        d.mkdir(parents=True, exist_ok=True)

    print("Collecting candidate GitHub repositories...", flush=True)
    repos = collect_candidate_repos(cache_dir, target_repos=350)
    print(f"Found {len(repos)} candidate repositories.", flush=True)

    # Clear previous partial .dot exports so manifest stays consistent
    for old_dot in pairs_dir.glob("gh_*.dot"):
        old_dot.unlink()

    all_pairs: List[Dict] = []
    seen_hashes: Set[str] = set()
    distinct_repos: Set[str] = set()

    for idx, repo in enumerate(repos):
        if len(all_pairs) >= 220 and len(distinct_repos) >= 30:
            break
        if idx >= 260 and len(all_pairs) >= 150 and len(distinct_repos) >= 25:
            break
        extracted = _clone_and_extract_repo(
            repo, clones_dir, pairs_dir, seen_hashes, max_per_repo=10, max_per_file=4
        )
        if extracted:
            distinct_repos.add(repo["full_name"])
            all_pairs.extend(extracted)
            print(
                f"  [{idx+1}/{len(repos)}] {repo['full_name']} ({repo['license']}): "
                f"+{len(extracted)} pairs (total={len(all_pairs)}, repos={len(distinct_repos)})",
                flush=True,
            )

    manifest_json = pairs_dir / "github_manifest.json"
    manifest_json.write_text(
        json.dumps(
            {
                "total_pairs": len(all_pairs),
                "distinct_repos": len(distinct_repos),
                "pairs": all_pairs,
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    from collections import Counter
    print(f"\n=== Mining Complete: {len(all_pairs)} pairs from {len(distinct_repos)} distinct repos ===")
    print("Edit classes:", Counter(p["edit_class"] for p in all_pairs))
    print("Size buckets:", Counter(p["size_bucket"] for p in all_pairs))
    print("Clusters:", sum(p["has_clusters"] for p in all_pairs), "| Cycles:", sum(p["has_cycles"] for p in all_pairs))


if __name__ == "__main__":
    main()
