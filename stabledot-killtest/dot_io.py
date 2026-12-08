#!/usr/bin/env python3
"""Deterministic DOT intermediate representation, parser, canonicalizer, and constraint emitter."""

from __future__ import annotations

import copy
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple


@dataclass
class DotEdge:
    src: str
    dst: str
    attrs: Dict[str, str] = field(default_factory=dict)

    def sort_key(self) -> Tuple[str, str, Tuple[Tuple[str, str], ...]]:
        return (self.src, self.dst, tuple(sorted(self.attrs.items())))


@dataclass
class DotCluster:
    name: str
    attrs: Dict[str, str] = field(default_factory=dict)
    nodes: List[str] = field(default_factory=list)
    edges: List[DotEdge] = field(default_factory=list)
    rank_groups: List[List[str]] = field(default_factory=list)
    node_attrs: Dict[str, str] = field(default_factory=dict)


@dataclass
class DotGraph:
    name: str = "G"
    graph_attrs: Dict[str, str] = field(default_factory=dict)
    node_attrs: Dict[str, str] = field(default_factory=dict)
    edge_attrs: Dict[str, str] = field(default_factory=dict)
    nodes: Dict[str, Dict[str, str]] = field(default_factory=dict)
    edges: List[DotEdge] = field(default_factory=list)
    clusters: List[DotCluster] = field(default_factory=list)
    rank_groups: List[List[str]] = field(default_factory=list)
    inferred_record_nodes: Set[str] = field(default_factory=set)
    # Optional order preservation for non-canonical raw emission
    node_decl_order: Optional[List[str]] = None
    cluster_decl_order: Optional[List[str]] = None

    def record_nodes(self) -> Set[str]:
        """Return all node IDs whose resolved DOT shape is `record` or `Mrecord`."""
        recs: Set[str] = set(self.inferred_record_nodes)
        root_rec = str(self.node_attrs.get("shape", "")).lower() in ("record", "mrecord")
        clustered_nodes: Set[str] = set()
        for c in self.clusters:
            cl_shape = c.node_attrs.get("shape", self.node_attrs.get("shape", ""))
            cl_rec = str(cl_shape).lower() in ("record", "mrecord")
            for nid in c.nodes:
                clustered_nodes.add(nid)
                explicit = self.nodes.get(nid, {}).get("shape")
                if explicit is not None:
                    if explicit.lower() in ("record", "mrecord"):
                        recs.add(nid)
                elif cl_rec:
                    recs.add(nid)
        for nid, attrs in self.nodes.items():
            explicit = attrs.get("shape")
            if explicit is not None:
                if explicit.lower() in ("record", "mrecord"):
                    recs.add(nid)
            elif nid not in clustered_nodes and root_rec:
                recs.add(nid)
        return recs

    def clone(self) -> "DotGraph":
        return copy.deepcopy(self)

    def node_to_cluster(self) -> Dict[str, str]:
        mapping: Dict[str, str] = {}
        for c in self.clusters:
            for n in c.nodes:
                mapping[n] = c.name
        return mapping

    def all_visible_edges(self) -> List[DotEdge]:
        res = [e for e in self.edges if e.attrs.get("stabledot_invis") != "true" and e.attrs.get("style") != "invis"]
        for c in self.clusters:
            res.extend(
                e for e in c.edges if e.attrs.get("stabledot_invis") != "true" and e.attrs.get("style") != "invis"
            )
        return res

    def all_node_ids(self) -> List[str]:
        s = set(self.nodes.keys())
        for e in self.edges:
            s.add(e.src)
            s.add(e.dst)
        for c in self.clusters:
            s.update(c.nodes)
            for e in c.edges:
                s.add(e.src)
                s.add(e.dst)
        return sorted(s)

    def canonicalize(self) -> "DotGraph":
        g = self.clone()
        g.graph_attrs = dict(sorted(g.graph_attrs.items()))
        g.node_attrs = dict(sorted(g.node_attrs.items()))
        g.edge_attrs = dict(sorted(g.edge_attrs.items()))
        g.nodes = {k: dict(sorted(v.items())) for k, v in sorted(g.nodes.items())}
        g.edges = sorted(
            [DotEdge(e.src, e.dst, dict(sorted(e.attrs.items()))) for e in g.edges],
            key=lambda e: e.sort_key(),
        )
        new_clusters: List[DotCluster] = []
        for c in sorted(g.clusters, key=lambda x: x.name):
            nc = DotCluster(
                name=c.name,
                attrs=dict(sorted(c.attrs.items())),
                node_attrs=dict(sorted(c.node_attrs.items())),
                nodes=sorted(set(c.nodes)),
                edges=sorted(
                    [DotEdge(e.src, e.dst, dict(sorted(e.attrs.items()))) for e in c.edges],
                    key=lambda e: e.sort_key(),
                ),
                rank_groups=sorted([sorted(set(rg)) for rg in c.rank_groups]),
            )
            new_clusters.append(nc)
        g.clusters = new_clusters
        g.rank_groups = sorted([sorted(set(rg)) for rg in g.rank_groups])
        g.inferred_record_nodes = set(self.inferred_record_nodes)
        g.node_decl_order = None
        g.cluster_decl_order = None
        return g


_DOT_KEYWORDS = {"node", "edge", "graph", "digraph", "subgraph", "strict"}


def _fmt_id(nid: str) -> str:
    if nid.lower() not in _DOT_KEYWORDS and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", nid):
        return nid
    escaped = nid.replace('"', '\\"')
    return f'"{escaped}"'


def _fmt_val(v: str) -> str:
    if v.startswith("<") and v.endswith(">"):
        return v
    if v.lower() not in _DOT_KEYWORDS and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*|-?[0-9]+(\.[0-9]+)?", v):
        return v
    # Preserve existing single-backslash DOT escapes (\N, \n, \l, \") while escaping
    # any quote preceded by an even number of backslashes (0, 2, 4, ...), and prevent
    # an odd trailing backslash from escaping the closing quote.
    escaped = re.sub(
        r'(\\*)"',
        lambda m: m.group(1) + ('\\"' if len(m.group(1)) % 2 == 0 else '"'),
        v,
    )
    m_trail = re.search(r'(\\+)$', escaped)
    if m_trail and len(m_trail.group(1)) % 2 == 1:
        escaped += "\\"
    return f'"{escaped}"'


def _fmt_attrs(attrs: Dict[str, str], sort_keys: bool = True) -> str:
    if not attrs:
        return ""
    items = sorted(attrs.items()) if sort_keys else list(attrs.items())
    inner = ", ".join(f"{_fmt_id(k)}={_fmt_val(v)}" for k, v in items)
    return f" [{inner}]"


def serialize_dot(g: DotGraph, sort_keys: bool = False) -> str:
    lines: List[str] = [f"digraph {_fmt_id(g.name)} {{"]
    ga_items = sorted(g.graph_attrs.items()) if sort_keys else list(g.graph_attrs.items())
    for k, v in ga_items:
        lines.append(f"  {_fmt_id(k)}={_fmt_val(v)};")
    if g.node_attrs:
        lines.append(f"  node{_fmt_attrs(g.node_attrs, sort_keys)};")
    if g.edge_attrs:
        lines.append(f"  edge{_fmt_attrs(g.edge_attrs, sort_keys)};")

    cluster_nodes = set()
    for c in g.clusters:
        cluster_nodes.update(c.nodes)

    node_order = g.node_decl_order if (not sort_keys and g.node_decl_order is not None) else (
        sorted(g.nodes.keys()) if sort_keys else list(g.nodes.keys())
    )
    for nid in node_order:
        if nid in cluster_nodes:
            continue
        attrs = g.nodes.get(nid, {})
        lines.append(f"  {_fmt_id(nid)}{_fmt_attrs(attrs, sort_keys)};")

    clusters_list = (
        sorted(g.clusters, key=lambda c: c.name)
        if sort_keys
        else (
            sorted(g.clusters, key=lambda c: g.cluster_decl_order.index(c.name))
            if g.cluster_decl_order
            else g.clusters
        )
    )
    for c in clusters_list:
        if not c.nodes and not c.edges and not c.rank_groups:
            continue
        lines.append(f"  subgraph {_fmt_id(c.name)} {{")
        ca_items = sorted(c.attrs.items()) if sort_keys else list(c.attrs.items())
        for k, v in ca_items:
            lines.append(f"    {_fmt_id(k)}={_fmt_val(v)};")
        if c.node_attrs:
            lines.append(f"    node{_fmt_attrs(c.node_attrs, sort_keys)};")
        cnodes = sorted(c.nodes) if sort_keys else c.nodes
        for nid in cnodes:
            attrs = g.nodes.get(nid, {})
            lines.append(f"    {_fmt_id(nid)}{_fmt_attrs(attrs, sort_keys)};")
        cedges = sorted(c.edges, key=lambda e: e.sort_key()) if sort_keys else c.edges
        for e in cedges:
            lines.append(f"    {_fmt_id(e.src)} -> {_fmt_id(e.dst)}{_fmt_attrs(e.attrs, sort_keys)};")
        cranks = sorted(c.rank_groups) if sort_keys else c.rank_groups
        for rg in cranks:
            if len(rg) >= 2:
                lines.append(f"    {{rank=same; {'; '.join(_fmt_id(x) for x in rg)};}}")
        lines.append("  }")

    edges_list = sorted(g.edges, key=lambda e: e.sort_key()) if sort_keys else g.edges
    for e in edges_list:
        lines.append(f"  {_fmt_id(e.src)} -> {_fmt_id(e.dst)}{_fmt_attrs(e.attrs, sort_keys)};")

    ranks_list = sorted(g.rank_groups) if sort_keys else g.rank_groups
    for rg in ranks_list:
        if len(rg) >= 2:
            lines.append(f"  {{rank=same; {'; '.join(_fmt_id(x) for x in rg)};}}")

    lines.append("}")
    return "\n".join(lines) + "\n"


_ATTR_RE = re.compile(r'([A-Za-z_][A-Za-z0-9_]*)\s*=\s*("(?:[^"\\]|\\.)*"|[^,\s\]]+)')


def _parse_attrs(attr_str: str) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for m in _ATTR_RE.finditer(attr_str):
        k = m.group(1)
        v = m.group(2)
        if v.startswith('"') and v.endswith('"'):
            v = v[1:-1].replace('\\"', '"').replace("\\\\", "\\")
        out[k] = v
    return out


def parse_dot(dot_text: str) -> DotGraph:
    """Parse structured DOT files emitted by benchmark_gen/dot_io."""
    g = DotGraph()
    lines = [ln.strip() for ln in dot_text.splitlines()]
    in_cluster: Optional[DotCluster] = None

    for ln in lines:
        if not ln or ln.startswith("//") or ln.startswith("#"):
            continue
        if ln.startswith("digraph "):
            m = re.match(r"digraph\s+([A-Za-z0-9_]+)\s*\{", ln)
            if m:
                g.name = m.group(1)
            continue
        if ln == "}":
            if in_cluster is not None:
                g.clusters.append(in_cluster)
                in_cluster = None
            continue
        m_sub = re.match(r"subgraph\s+(cluster_[A-Za-z0-9_]+)\s*\{", ln)
        if m_sub:
            in_cluster = DotCluster(name=m_sub.group(1))
            continue

        ln_clean = ln.rstrip(";").strip()
        # Rank group: {rank=same; a; b}
        m_rank = re.match(r"\{rank=same;\s*([^}]+)\}", ln_clean)
        if m_rank:
            nodes = [x.strip() for x in m_rank.group(1).split(";") if x.strip()]
            if in_cluster is not None:
                in_cluster.rank_groups.append(nodes)
            else:
                g.rank_groups.append(nodes)
            continue

        # Global node / edge defaults
        if ln_clean.startswith("node[") or ln_clean.startswith("node ["):
            g.node_attrs.update(_parse_attrs(ln_clean))
            continue
        if ln_clean.startswith("edge[") or ln_clean.startswith("edge ["):
            g.edge_attrs.update(_parse_attrs(ln_clean))
            continue

        # Edge statement: u -> v [attrs]
        m_edge = re.match(r"^([A-Za-z0-9_]+)\s*->\s*([A-Za-z0-9_]+)(?:\s*\[(.*)\])?$", ln_clean)
        if m_edge:
            src, dst, attr_part = m_edge.group(1), m_edge.group(2), m_edge.group(3) or ""
            attrs = _parse_attrs(attr_part)
            edge = DotEdge(src=src, dst=dst, attrs=attrs)
            if in_cluster is not None:
                in_cluster.edges.append(edge)
            else:
                g.edges.append(edge)
            if src not in g.nodes:
                g.nodes[src] = {}
            if dst not in g.nodes:
                g.nodes[dst] = {}
            continue

        # Graph/cluster attr: key=val
        m_kv = re.match(r'^([A-Za-z_][A-Za-z0-9_]*)\s*=\s*("(?:[^"\\]|\\.)*"|[^\s;]+)$', ln_clean)
        if m_kv:
            k, v = m_kv.group(1), m_kv.group(2)
            if v.startswith('"') and v.endswith('"'):
                v = v[1:-1].replace('\\"', '"').replace("\\\\", "\\")
            if in_cluster is not None:
                in_cluster.attrs[k] = v
            else:
                g.graph_attrs[k] = v
            continue

        # Node statement: nid [attrs]
        m_node = re.match(r"^([A-Za-z0-9_]+)(?:\s*\[(.*)\])?$", ln_clean)
        if m_node:
            nid, attr_part = m_node.group(1), m_node.group(2) or ""
            attrs = _parse_attrs(attr_part)
            existing = g.nodes.get(nid, {})
            existing.update(attrs)
            g.nodes[nid] = existing
            if in_cluster is not None and nid not in in_cluster.nodes:
                in_cluster.nodes.append(nid)
            continue

    return g


def _scan_raw_dot_spans(raw_dot: str) -> Tuple[Optional[int], Optional[int], Dict[str, int]]:
    """Find outer digraph opening '{' index, outer closing '}' index, and cluster closing '}' indices."""
    n = len(raw_dot)
    i = 0
    depth = 0
    in_q = False
    html_d = 0
    bracket_d = 0
    outer_open: Optional[int] = None
    outer_close: Optional[int] = None
    cluster_closes: Dict[str, int] = {}
    depth_to_cluster: Dict[int, str] = {}
    last_tokens: List[str] = []

    while i < n:
        ch = raw_dot[i]
        if in_q:
            if ch == "\\" and i + 1 < n:
                i += 2
                continue
            if ch == '"':
                in_q = False
            i += 1
            continue
        if html_d > 0:
            if ch == "<":
                html_d += 1
            elif ch == ">":
                html_d -= 1
            i += 1
            continue
        # Comments outside quotes
        if ch == "/" and i + 1 < n and raw_dot[i + 1] == "/":
            nl = raw_dot.find("\n", i + 2)
            i = n if nl == -1 else nl + 1
            continue
        if ch == "/" and i + 1 < n and raw_dot[i + 1] == "*":
            end = raw_dot.find("*/", i + 2)
            i = n if end == -1 else end + 2
            continue
        if ch == "#" and (i == 0 or raw_dot[i - 1] == "\n"):
            nl = raw_dot.find("\n", i + 1)
            i = n if nl == -1 else nl + 1
            continue

        if ch == '"':
            # Record quoted token cleanly for subgraph "cluster_x"
            j = i + 1
            while j < n:
                if raw_dot[j] == "\\" and j + 1 < n:
                    j += 2
                    continue
                if raw_dot[j] == '"':
                    break
                j += 1
            tok = raw_dot[i + 1 : j].replace('\\"', '"')
            last_tokens.append(tok)
            if len(last_tokens) > 4:
                last_tokens.pop(0)
            i = j + 1
            continue
        if ch == "<" and bracket_d > 0:
            html_d = 1
            i += 1
            continue
        if ch == "[":
            bracket_d += 1
            i += 1
            continue
        if ch == "]":
            bracket_d = max(0, bracket_d - 1)
            i += 1
            continue
        if ch == "{":
            depth += 1
            if outer_open is None and depth == 1:
                outer_open = i
            elif len(last_tokens) >= 2 and last_tokens[-2].lower() == "subgraph":
                cname = last_tokens[-1]
                if cname.startswith("cluster"):
                    depth_to_cluster[depth] = cname
            last_tokens.clear()
            i += 1
            continue
        if ch == "}":
            if depth in depth_to_cluster:
                cname = depth_to_cluster.pop(depth)
                cluster_closes[cname] = i
            if depth == 1 and outer_close is None:
                outer_close = i
            depth = max(0, depth - 1)
            last_tokens.clear()
            i += 1
            continue
        if ch.isalnum() or ch in ("_", ".", "-", ":"):
            j = i
            while j < n and (raw_dot[j].isalnum() or raw_dot[j] in ("_", ".", "-", ":")):
                j += 1
            last_tokens.append(raw_dot[i:j])
            if len(last_tokens) > 4:
                last_tokens.pop(0)
            i = j
            continue
        if ch in (";", "="):
            last_tokens.clear()
        i += 1

    return outer_open, outer_close, cluster_closes


def inject_constraints_raw_dot(
    raw_dot: str,
    root_ranks: List[List[str]],
    root_edges: List[Tuple[str, str]],
    cluster_ranks: Dict[str, List[List[str]]],
    cluster_edges: Dict[str, List[Tuple[str, str]]],
    needs_newrank: bool = False,
) -> str:
    """Splice rank/order constraints directly into developer raw DOT without reordering declarations."""
    if not needs_newrank and not root_ranks and not root_edges and not cluster_ranks and not cluster_edges:
        return raw_dot

    outer_open, outer_close, cluster_closes = _scan_raw_dot_spans(raw_dot)
    if outer_open is None or outer_close is None:
        return raw_dot

    # Any cluster block not directly matched falls back cleanly to root + newrank=true
    fallback_ranks: List[List[str]] = []
    fallback_edges: List[Tuple[str, str]] = []
    insertions: List[Tuple[int, str]] = []

    for cname in sorted(set(cluster_ranks.keys()) | set(cluster_edges.keys())):
        c_lines: List[str] = []
        for u, v in cluster_edges.get(cname, []):
            c_lines.append(
                f'    {_fmt_id(u)} -> {_fmt_id(v)} [constraint=true, minlen=0, stabledot_invis="true", style=invis];'
            )
        for rg in cluster_ranks.get(cname, []):
            if len(rg) >= 2:
                c_lines.append(f"    {{rank=same; {'; '.join(_fmt_id(x) for x in rg)};}}")
        if not c_lines:
            continue
        if cname in cluster_closes:
            insertions.append((cluster_closes[cname], "\n" + "\n".join(c_lines) + "\n  "))
        else:
            fallback_ranks.extend(cluster_ranks.get(cname, []))
            fallback_edges.extend(cluster_edges.get(cname, []))
            needs_newrank = True

    if needs_newrank:
        insertions.append((outer_open + 1, "\n  newrank=true;\n"))

    root_lines: List[str] = []
    for u, v in root_edges + fallback_edges:
        root_lines.append(
            f'  {_fmt_id(u)} -> {_fmt_id(v)} [constraint=true, minlen=0, stabledot_invis="true", style=invis];'
        )
    for rg in root_ranks + fallback_ranks:
        if len(rg) >= 2:
            root_lines.append(f"  {{rank=same; {'; '.join(_fmt_id(x) for x in rg)};}}")
    if root_lines:
        insertions.append((outer_close, "\n" + "\n".join(root_lines) + "\n"))

    if not insertions:
        return raw_dot

    # Apply insertions from highest offset to lowest so offsets remain exact
    out = raw_dot
    for pos, text in sorted(insertions, key=lambda x: x[0], reverse=True):
        out = out[:pos] + text + out[pos:]
    return out
