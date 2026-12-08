#!/usr/bin/env python3
"""Controlled 120-pair synthetic benchmark generator (4 topologies x 4 edit classes)."""

from __future__ import annotations

import json
import os
import random
from pathlib import Path
from typing import Dict, List, Set, Tuple

from dot_io import DotCluster, DotEdge, DotGraph, parse_dot, serialize_dot
from metrics import LayoutResult, get_graphviz_version, render_dot

SEED = 20261207
TOPOLOGIES = ["dag", "cyclic", "compound", "symmetric"]
EDIT_CLASSES = ["E1", "E2", "E3", "E4"]


def _shuffle_dict(rng: random.Random, d: Dict[str, str]) -> Dict[str, str]:
    keys = list(d.keys())
    rng.shuffle(keys)
    return {k: d[k] for k in keys}


def _gen_layered_dag(
    rng: random.Random,
    n_nodes: int,
    n_layers: int,
    density_mode: str = "medium",
    prefix: str = "n",
) -> Tuple[List[str], List[List[str]], List[Tuple[str, str]]]:
    nodes = [f"{prefix}{i:02d}" for i in range(n_nodes)]
    # Partition nodes across layers: each layer >= 1 node (prefer >=2 in inner layers)
    layers: List[List[str]] = [[] for _ in range(n_layers)]
    idx = 0
    for l in range(n_layers):
        layers[l].append(nodes[idx])
        idx += 1
    while idx < n_nodes:
        l = rng.randrange(n_layers)
        layers[l].append(nodes[idx])
        idx += 1

    edge_set: Set[Tuple[str, str]] = set()
    # Ensure every node in layer > 0 has >= 1 incoming edge from earlier layer
    for l in range(1, n_layers):
        for v in layers[l]:
            prev_l = l - 1 if (l == 1 or rng.random() < 0.75) else rng.randrange(l)
            u = rng.choice(layers[prev_l])
            edge_set.add((u, v))

    # Ensure every node in layer < n_layers-1 has >= 1 outgoing edge
    for l in range(n_layers - 1):
        for u in layers[l]:
            if not any(e[0] == u for e in edge_set):
                next_l = l + 1 if (l + 1 == n_layers - 1 or rng.random() < 0.75) else rng.randrange(l + 1, n_layers)
                v = rng.choice(layers[next_l])
                edge_set.add((u, v))

    # Extra density edges
    target_edges = int(n_nodes * (1.7 if density_mode == "sparse" else 2.4))
    attempts = 0
    while len(edge_set) < target_edges and attempts < target_edges * 10:
        attempts += 1
        l1 = rng.randrange(n_layers - 1)
        l2 = min(n_layers - 1, l1 + (1 if rng.random() < 0.65 else rng.randint(2, 3)))
        if l1 == l2:
            continue
        u = rng.choice(layers[l1])
        v = rng.choice(layers[l2])
        edge_set.add((u, v))

    return nodes, layers, sorted(edge_set)


def _gen_topology(rng: random.Random, topo: str, n_nodes: int) -> DotGraph:
    g = DotGraph(name="G", node_attrs={"shape": "box", "fontsize": "10"})

    if topo == "dag":
        n_layers = rng.randint(4, 7)
        density = rng.choice(["sparse", "medium"])
        nodes, _, edges = _gen_layered_dag(rng, n_nodes, n_layers, density_mode=density)
        for nid in nodes:
            g.nodes[nid] = {"label": nid}
        for u, v in edges:
            g.edges.append(DotEdge(u, v))

    elif topo == "cyclic":
        n_layers = rng.randint(4, 7)
        density = rng.choice(["sparse", "medium"])
        nodes, layers, edges = _gen_layered_dag(rng, n_nodes, n_layers, density_mode=density)
        edge_set = set(edges)
        n_back = rng.randint(1, 4)
        added = 0
        tries = 0
        while added < n_back and tries < 100:
            tries += 1
            l2 = rng.randint(1, n_layers - 1)
            l1 = rng.randint(0, l2 - 1)
            u = rng.choice(layers[l2])
            v = rng.choice(layers[l1])
            if (u, v) not in edge_set:
                edge_set.add((u, v))
                added += 1
        for nid in nodes:
            g.nodes[nid] = {"label": nid}
        for u, v in sorted(edge_set):
            g.edges.append(DotEdge(u, v))

    elif topo == "compound":
        k_clusters = rng.randint(2, 4)
        # Ensure each cluster has >= 4 nodes
        sizes = [4] * k_clusters
        rem = n_nodes - 4 * k_clusters
        for _ in range(max(0, rem)):
            sizes[rng.randrange(k_clusters)] += 1
        node_offset = 0
        cluster_nodes_list: List[List[str]] = []
        cluster_layers_list: List[List[List[str]]] = []
        for ck in range(k_clusters):
            sz = sizes[ck]
            c_layers_cnt = min(4, max(2, sz // 3))
            c_nodes, c_layers, c_edges = _gen_layered_dag(
                rng, sz, c_layers_cnt, density_mode="sparse", prefix=f"c{ck}_n"
            )
            # Re-index cleanly or keep c{ck}_nXX
            c_nodes_global = [f"n{node_offset + i:02d}" for i in range(sz)]
            remap = {c_nodes[i]: c_nodes_global[i] for i in range(sz)}
            node_offset += sz

            cl = DotCluster(
                name=f"cluster_{ck}",
                attrs={"label": f"Module {ck}", "style": "rounded"},
                nodes=list(c_nodes_global),
                edges=[DotEdge(remap[u], remap[v]) for u, v in c_edges],
            )
            g.clusters.append(cl)
            for nid in c_nodes_global:
                g.nodes[nid] = {"label": nid}
            cluster_nodes_list.append(c_nodes_global)
            cluster_layers_list.append([[remap[x] for x in lyr] for lyr in c_layers])

        # Cross-cluster edges (3-8 edges)
        n_cross = rng.randint(3, 8)
        existing = {(e.src, e.dst) for c in g.clusters for e in c.edges}
        tries = 0
        added = 0
        while added < n_cross and tries < 200:
            tries += 1
            c1 = rng.randrange(k_clusters)
            c2 = rng.randrange(k_clusters)
            if c1 == c2:
                continue
            # Prefer forward macro-cluster direction most of the time, occasional reverse
            if c1 > c2 and rng.random() < 0.7:
                c1, c2 = c2, c1
            u = rng.choice(cluster_nodes_list[c1])
            v = rng.choice(cluster_nodes_list[c2])
            if (u, v) not in existing and (v, u) not in existing:
                existing.add((u, v))
                g.edges.append(DotEdge(u, v))
                added += 1

    elif topo == "symmetric":
        # Build symmetric / near-symmetric tree + diamond forks of exact size n_nodes
        # Start with root n00, 2-3 mirrored branches, plus optional reconvergence diamonds
        nodes = [f"n{i:02d}" for i in range(n_nodes)]
        for nid in nodes:
            g.nodes[nid] = {"label": nid}
        k_branches = rng.choice([2, 3])
        # Build one canonical branch template of size ~ (n_nodes - 2) // k_branches
        # plus optional shared sink/diamond bridges
        has_sink = rng.random() < 0.7
        avail = n_nodes - 1 - (1 if has_sink else 0)
        per_branch = avail // k_branches
        extra = avail - per_branch * k_branches

        # Template edges on indices 0..per_branch-1
        tmpl_edges: List[Tuple[int, int]] = []
        # Binary/diamond tree structure inside branch
        for idx in range(1, per_branch):
            parent = (idx - 1) // 2
            tmpl_edges.append((parent, idx))
        # Add 1-2 diamond merges inside template if large enough
        if per_branch >= 5:
            tmpl_edges.append((1, per_branch - 1))
            if per_branch >= 7:
                tmpl_edges.append((2, per_branch - 1))

        edge_set: Set[Tuple[str, str]] = set()
        cursor = 1
        branch_nodes: List[List[str]] = []
        for b in range(k_branches):
            b_nodes = nodes[cursor : cursor + per_branch]
            cursor += per_branch
            branch_nodes.append(b_nodes)
            if b_nodes:
                edge_set.add((nodes[0], b_nodes[0]))
                for u_i, v_i in tmpl_edges:
                    edge_set.add((b_nodes[u_i], b_nodes[v_i]))
                if has_sink:
                    # Connect branch leaves to sink
                    has_out = {u_i for u_i, _ in tmpl_edges}
                    for i_loc in range(per_branch):
                        if i_loc not in has_out:
                            edge_set.add((b_nodes[i_loc], nodes[-1]))

        # Attach any leftover nodes symmetrically/near-symmetrically
        for r_idx in range(extra):
            extra_node = nodes[cursor + r_idx]
            target_b = branch_nodes[r_idx % k_branches]
            parent = target_b[-1] if target_b else nodes[0]
            edge_set.add((parent, extra_node))
            if has_sink:
                edge_set.add((extra_node, nodes[-1]))

        # Optional 1-2 cross-branch diamond links on same depth to create near-symmetry
        if per_branch >= 3 and k_branches >= 2 and rng.random() < 0.5:
            edge_set.add((branch_nodes[0][1], branch_nodes[1][per_branch - 1]))

        for u, v in sorted(edge_set):
            g.edges.append(DotEdge(u, v))

    # Shuffle declaration order in G_t so raw DOT isn't already canonical!
    _randomize_declaration_order(rng, g)
    return g


def _randomize_declaration_order(rng: random.Random, g: DotGraph) -> None:
    all_n = list(g.nodes.keys())
    rng.shuffle(all_n)
    g.node_decl_order = all_n
    rng.shuffle(g.edges)
    for c in g.clusters:
        rng.shuffle(c.nodes)
        rng.shuffle(c.edges)
    if g.clusters:
        c_names = [c.name for c in g.clusters]
        rng.shuffle(c_names)
        g.cluster_decl_order = c_names
    for nid in list(g.nodes.keys()):
        g.nodes[nid] = _shuffle_dict(rng, g.nodes[nid])


def _all_edges_set(g: DotGraph) -> Set[Tuple[str, str]]:
    s = {(e.src, e.dst) for e in g.edges}
    for c in g.clusters:
        s.update((e.src, e.dst) for e in c.edges)
    return s


def _apply_edit(
    rng: random.Random,
    gt: DotGraph,
    topo: str,
    edit_class: str,
    lt: LayoutResult,
    pair_idx: int,
) -> Tuple[DotGraph, Dict]:
    g1 = gt.clone()
    meta: Dict = {"edit_class": edit_class, "ops": []}

    if edit_class == "E1":
        # Pure isomorphic re-serialization
        _randomize_declaration_order(rng, g1)
        meta["ops"].append("shuffle_declarations")
        return g1, meta

    node_to_cluster = g1.node_to_cluster()
    existing_edges = _all_edges_set(g1)

    if edit_class == "E2":
        # Add 1-3 nodes and 2-5 edges (bridge nodes + cross-layer shortcuts)
        k_add_nodes = rng.randint(1, 3)
        k_add_edges = rng.randint(max(2, k_add_nodes + 1), 5)
        rank_groups = lt.rank_groups if lt.ok and lt.rank_groups else [sorted(g1.nodes.keys())]

        max_num = max(
            [int(n[1:]) for n in g1.nodes if n.startswith("n") and n[1:].isdigit()] + [len(g1.nodes)]
        )
        added_nodes: List[str] = []
        for i in range(k_add_nodes):
            new_id = f"n{max_num + 1 + i:02d}"
            g1.nodes[new_id] = {"label": new_id}
            added_nodes.append(new_id)
            if g1.node_decl_order is not None:
                pos = rng.randint(0, len(g1.node_decl_order))
                g1.node_decl_order.insert(pos, new_id)

            # Assign to a cluster if compound
            target_cluster: DotCluster | None = None
            if g1.clusters:
                target_cluster = rng.choice(g1.clusters)
                target_cluster.nodes.append(new_id)
                pool = [x for x in target_cluster.nodes if x != new_id]
            else:
                pool = [x for x in g1.nodes if x not in added_nodes]

            # Connect as bridge or branch
            if len(pool) >= 2:
                # Pick u from earlier rank, v from later rank if possible
                pool_sorted = sorted(pool, key=lambda x: lt.ranks.get(x, 0) if lt.ok else 0)
                u = rng.choice(pool_sorted[: max(1, len(pool_sorted) // 2)])
                v = rng.choice(pool_sorted[max(0, len(pool_sorted) // 2) :])
                if u == v:
                    v = rng.choice([x for x in pool if x != u])
                for src, dst in [(u, new_id), (new_id, v)]:
                    if target_cluster is not None:
                        target_cluster.edges.append(DotEdge(src, dst))
                    else:
                        g1.edges.append(DotEdge(src, dst))
                    existing_edges.add((src, dst))
                    meta["ops"].append(f"add_edge:{src}->{dst}")
            meta["ops"].append(f"add_node:{new_id}")

        # Add remaining cross-layer shortcut edges up to k_add_edges
        cur_added_edges = sum(1 for op in meta["ops"] if op.startswith("add_edge:"))
        tries = 0
        while cur_added_edges < k_add_edges and tries < 100:
            tries += 1
            if len(rank_groups) >= 2:
                r1 = rng.randrange(len(rank_groups) - 1)
                r2 = rng.randint(r1 + 1, len(rank_groups) - 1)
                u = rng.choice(rank_groups[r1])
                v = rng.choice(rank_groups[r2])
            else:
                u, v = rng.sample(list(g1.nodes.keys()), 2)
            if u != v and (u, v) not in existing_edges and (v, u) not in existing_edges:
                c_u = g1.node_to_cluster().get(u)
                c_v = g1.node_to_cluster().get(v)
                if c_u is not None and c_u == c_v:
                    for c in g1.clusters:
                        if c.name == c_u:
                            c.edges.append(DotEdge(u, v))
                            break
                else:
                    g1.edges.append(DotEdge(u, v))
                existing_edges.add((u, v))
                meta["ops"].append(f"add_shortcut:{u}->{v}")
                cur_added_edges += 1

    elif edit_class == "E3":
        # Delete 1-3 nodes OR 2-4 edges
        mode = "nodes" if (len(g1.nodes) >= 18 and rng.random() < 0.55) else "edges"
        if mode == "nodes":
            k_del = rng.randint(1, min(3, len(g1.nodes) - 15))
            # Prefer non-cluster-emptying nodes
            cluster_counts = {c.name: len(c.nodes) for c in g1.clusters}
            candidates = list(g1.nodes.keys())
            rng.shuffle(candidates)
            deleted: Set[str] = set()
            for nid in candidates:
                if len(deleted) >= k_del:
                    break
                cname = node_to_cluster.get(nid)
                if cname is not None and cluster_counts[cname] <= 3:
                    continue
                deleted.add(nid)
                if cname is not None:
                    cluster_counts[cname] -= 1
                meta["ops"].append(f"del_node:{nid}")
            for nid in deleted:
                g1.nodes.pop(nid, None)
                if g1.node_decl_order is not None and nid in g1.node_decl_order:
                    g1.node_decl_order.remove(nid)
            g1.edges = [e for e in g1.edges if e.src not in deleted and e.dst not in deleted]
            for c in g1.clusters:
                c.nodes = [n for n in c.nodes if n not in deleted]
                c.edges = [e for e in c.edges if e.src not in deleted and e.dst not in deleted]
        else:
            all_e_refs: List[Tuple[str, int, DotEdge]] = [("top", i, e) for i, e in enumerate(g1.edges)]
            for ci, c in enumerate(g1.clusters):
                for i, e in enumerate(c.edges):
                    all_e_refs.append((c.name, i, e))
            k_del = rng.randint(2, min(4, max(2, len(all_e_refs) // 4)))
            chosen = rng.sample(all_e_refs, k_del)
            del_top = {idx for loc, idx, _ in chosen if loc == "top"}
            del_cl: Dict[str, Set[int]] = {}
            for loc, idx, e in chosen:
                meta["ops"].append(f"del_edge:{e.src}->{e.dst}")
                if loc != "top":
                    del_cl.setdefault(loc, set()).add(idx)
            g1.edges = [e for i, e in enumerate(g1.edges) if i not in del_top]
            for c in g1.clusters:
                bad = del_cl.get(c.name, set())
                c.edges = [e for i, e in enumerate(c.edges) if i not in bad]

    elif edit_class == "E4":
        # Disruptive structural edits: cycle, edge reversal, rank conflict, or cluster move
        if topo == "compound":
            variants = ["cluster_move", "rank_conflict", "reverse_edge", "new_cycle"]
        else:
            variants = ["new_cycle", "reverse_edge", "rank_conflict"]
        variant = variants[pair_idx % len(variants)]
        meta["e4_variant"] = variant
        rank_groups = lt.rank_groups if lt.ok and lt.rank_groups else []

        if variant == "cluster_move" and len(g1.clusters) >= 2:
            # Move 1-2 nodes from one cluster to another
            c_src, c_dst = rng.sample(g1.clusters, 2)
            k_move = min(2, max(1, len(c_src.nodes) - 3))
            moved = rng.sample(c_src.nodes, k_move)
            moved_set = set(moved)
            c_src.nodes = [n for n in c_src.nodes if n not in moved_set]
            c_dst.nodes.extend(moved)
            # Move internal edges of c_src touching moved nodes to top-level edges (or c_dst if both moved)
            kept_src_edges = []
            for e in c_src.edges:
                if e.src in moved_set and e.dst in moved_set:
                    c_dst.edges.append(e)
                elif e.src in moved_set or e.dst in moved_set:
                    g1.edges.append(e)
                else:
                    kept_src_edges.append(e)
            c_src.edges = kept_src_edges
            for nid in moved:
                meta["ops"].append(f"move_cluster:{nid}:{c_src.name}->{c_dst.name}")

        elif variant == "rank_conflict" and any(len(rg) >= 2 for rg in rank_groups):
            multi_ranks = [rg for rg in rank_groups if len(rg) >= 2]
            rng.shuffle(multi_ranks)
            added = 0
            for rg in multi_ranks:
                for i in range(len(rg) - 1):
                    u, v = rg[i], rg[i + 1]
                    if (u, v) not in existing_edges and (v, u) not in existing_edges:
                        c_u = node_to_cluster.get(u)
                        c_v = node_to_cluster.get(v)
                        if c_u is not None and c_u == c_v:
                            for c in g1.clusters:
                                if c.name == c_u:
                                    c.edges.append(DotEdge(u, v))
                                    break
                        else:
                            g1.edges.append(DotEdge(u, v))
                        existing_edges.add((u, v))
                        meta["ops"].append(f"rank_conflict:{u}->{v}")
                        added += 1
                        if added >= 2:
                            break
                if added >= 2:
                    break

        elif variant == "reverse_edge":
            # Reverse 1-2 edges (preferring non-self-loops that span ranks)
            pool_top = [(i, e) for i, e in enumerate(g1.edges) if e.src != e.dst]
            pool_cl = [(c, i, e) for c in g1.clusters for i, e in enumerate(c.edges) if e.src != e.dst]
            combined = [("top", None, i, e) for i, e in pool_top] + [("cl", c, i, e) for c, i, e in pool_cl]
            rng.shuffle(combined)
            rev_count = 0
            for kind, c, idx, e in combined:
                if (e.dst, e.src) in existing_edges:
                    continue
                if kind == "top":
                    g1.edges[idx] = DotEdge(e.dst, e.src, dict(e.attrs))
                else:
                    c.edges[idx] = DotEdge(e.dst, e.src, dict(e.attrs))
                existing_edges.add((e.dst, e.src))
                meta["ops"].append(f"reverse:{e.src}->{e.dst}")
                rev_count += 1
                if rev_count >= 2:
                    break

        else:
            # new_cycle: add 1-2 back-edges from deeper rank to shallower rank
            added = 0
            tries = 0
            if len(rank_groups) >= 2:
                while added < 2 and tries < 100:
                    tries += 1
                    r_deep = rng.randint(1, len(rank_groups) - 1)
                    r_shal = rng.randint(0, r_deep - 1)
                    u = rng.choice(rank_groups[r_deep])
                    v = rng.choice(rank_groups[r_shal])
                    if (u, v) not in existing_edges:
                        c_u = node_to_cluster.get(u)
                        c_v = node_to_cluster.get(v)
                        if c_u is not None and c_u == c_v:
                            for c in g1.clusters:
                                if c.name == c_u:
                                    c.edges.append(DotEdge(u, v))
                                    break
                        else:
                            g1.edges.append(DotEdge(u, v))
                        existing_edges.add((u, v))
                        meta["ops"].append(f"back_edge:{u}->{v}")
                        added += 1

        # Fallback if no op succeeded
        if not meta["ops"]:
            nodes_list = sorted(g1.nodes.keys())
            u, v = nodes_list[-1], nodes_list[0]
            g1.edges.append(DotEdge(u, v))
            meta["ops"].append(f"fallback_back_edge:{u}->{v}")

    return g1, meta


def generate_benchmarks(out_dir: Path, seed: int = SEED) -> List[Dict]:
    out_dir.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)
    manifest: List[Dict] = []

    pair_idx = 0
    for t_idx, topo in enumerate(TOPOLOGIES):
        for e_idx, edit_class in enumerate(EDIT_CLASSES):
            cell_count = 8 if (t_idx + e_idx) % 2 == 0 else 7
            for k in range(cell_count):
                n_nodes = rng.randint(18, 41)
                gt = _gen_topology(rng, topo, n_nodes)
                gt_dot = serialize_dot(gt, sort_keys=False)
                lt = render_dot(gt_dot)
                if not lt.ok:
                    raise RuntimeError(f"Generated G_t failed to render at pair {pair_idx}: {lt.error}")

                gt1, edit_meta = _apply_edit(rng, gt, topo, edit_class, lt, pair_idx)
                gt1_dot = serialize_dot(gt1, sort_keys=False)
                lt1 = render_dot(gt1_dot)
                if not lt1.ok:
                    raise RuntimeError(f"Generated G_{{t+1}} failed to render at pair {pair_idx}: {lt1.error}")

                pid = f"pair_{pair_idx:03d}"
                gt_path = out_dir / f"{pid}_Gt.dot"
                gt1_path = out_dir / f"{pid}_Gt1.dot"
                gt_path.write_text(gt_dot, encoding="utf-8")
                gt1_path.write_text(gt1_dot, encoding="utf-8")

                # Verify round-trip parse
                assert len(parse_dot(gt_dot).nodes) == len(gt.nodes)
                assert len(parse_dot(gt1_dot).nodes) == len(gt1.nodes)

                manifest.append(
                    {
                        "pair_id": pid,
                        "index": pair_idx,
                        "topology": topo,
                        "edit_class": edit_class,
                        "n_nodes_t": len(gt.nodes),
                        "n_nodes_t1": len(gt1.nodes),
                        "n_edges_t": len(gt.all_visible_edges()),
                        "n_edges_t1": len(gt1.all_visible_edges()),
                        "n_clusters": len(gt.clusters),
                        "gt_path": str(gt_path),
                        "gt1_path": str(gt1_path),
                        "edit_meta": edit_meta,
                    }
                )
                pair_idx += 1

    meta_out = {
        "seed": seed,
        "graphviz_version": get_graphviz_version(),
        "total_pairs": len(manifest),
        "pairs": manifest,
    }
    (out_dir / "manifest.json").write_text(json.dumps(meta_out, indent=2), encoding="utf-8")
    return manifest


if __name__ == "__main__":
    base = Path(__file__).resolve().parent / "benchmarks"
    pairs = generate_benchmarks(base)
    print(f"Generated {len(pairs)} benchmark pairs in {base}")
    # Print stratification counts
    from collections import Counter

    c = Counter((p["topology"], p["edit_class"]) for p in pairs)
    for t in TOPOLOGIES:
        row = [f"{e}:{c[(t, e)]}" for e in EDIT_CLASSES]
        print(f"  {t:10s} -> " + ", ".join(row))
    v_min = min(min(p["n_nodes_t"], p["n_nodes_t1"]) for p in pairs)
    v_max = max(max(p["n_nodes_t"], p["n_nodes_t1"]) for p in pairs)
    print(f"Node count range across all G_t, G_{{t+1}}: [{v_min}, {v_max}]")
