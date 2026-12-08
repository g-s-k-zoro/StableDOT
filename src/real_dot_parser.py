#!/usr/bin/env python3
"""Robust parser for real-world Graphviz digraph files using `dot -Tcanon` normalization."""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "stabledot-killtest"))
from dot_io import DotCluster, DotEdge, DotGraph


def _get_dot_bin() -> str:
    return os.environ.get("STABLEDOT_DOT_BIN", "/home/avalopizzaro/.local/gv12/bin/dot")


def canonicalize_via_dot(dot_src: str, timeout: float = 5.0) -> Optional[str]:
    """Use Graphviz `dot -Tcanon` to strip comments, expand edge chains, and validate syntax."""
    try:
        proc = subprocess.run(
            [_get_dot_bin(), "-Tcanon"],
            input=dot_src,
            text=True,
            capture_output=True,
            timeout=timeout,
        )
        if proc.returncode != 0 or not proc.stdout.strip():
            return None
        return proc.stdout
    except Exception:
        return None


def _tokenize_canon_body(text: str) -> List[str]:
    """Split a `dot -Tcanon` body inside `{ ... }` into top-level statements/sub-blocks."""
    stmts: List[str] = []
    buf: List[str] = []
    depth = 0
    in_quote = False
    html_depth = 0
    bracket_depth = 0
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if in_quote:
            buf.append(ch)
            if ch == "\\" and i + 1 < n:
                i += 1
                buf.append(text[i])
            elif ch == '"':
                in_quote = False
        elif html_depth > 0:
            buf.append(ch)
            if ch == "<":
                html_depth += 1
            elif ch == ">":
                html_depth -= 1
        else:
            if ch == '"':
                in_quote = True
                buf.append(ch)
            elif ch == "<" and bracket_depth > 0:
                html_depth = 1
                buf.append(ch)
            elif ch == "[":
                bracket_depth += 1
                buf.append(ch)
            elif ch == "]":
                bracket_depth = max(0, bracket_depth - 1)
                buf.append(ch)
            elif ch == "{":
                depth += 1
                buf.append(ch)
            elif ch == "}":
                depth -= 1
                buf.append(ch)
                if depth == 0:
                    stmts.append("".join(buf).strip())
                    buf = []
            elif ch == ";" and depth == 0 and bracket_depth == 0:
                s = "".join(buf).strip()
                if s:
                    stmts.append(s)
                buf = []
            else:
                buf.append(ch)
        i += 1
    rem = "".join(buf).strip()
    if rem:
        stmts.append(rem)
    return stmts


def _split_top_level_attrs(attr_block: str) -> Dict[str, str]:
    """Parse `[k1=v1, k2="v2", k3=<...>]` preserving HTML and quoted values cleanly."""
    out: Dict[str, str] = {}
    i = 0
    n = len(attr_block)
    while i < n:
        while i < n and attr_block[i] in " \t\r\n,;":
            i += 1
        if i >= n:
            break
        # Read key
        k_start = i
        while i < n and attr_block[i] not in "= \t\r\n,;":
            i += 1
        key = attr_block[k_start:i].strip()
        while i < n and attr_block[i] in " \t\r\n":
            i += 1
        if i >= n or attr_block[i] != "=":
            if key:
                out[key] = "true"
            continue
        i += 1  # skip '='
        while i < n and attr_block[i] in " \t\r\n":
            i += 1
        if i >= n:
            break
        if attr_block[i] == '"':
            v_start = i
            i += 1
            while i < n:
                if attr_block[i] == "\\" and i + 1 < n:
                    i += 2
                    continue
                if attr_block[i] == '"':
                    i += 1
                    break
                i += 1
            raw = attr_block[v_start + 1 : i - 1].replace('\\"', '"')
            out[key] = raw
        elif attr_block[i] == "<":
            v_start = i
            hd = 1
            i += 1
            while i < n and hd > 0:
                if attr_block[i] == "<":
                    hd += 1
                elif attr_block[i] == ">":
                    hd -= 1
                i += 1
            out[key] = attr_block[v_start:i]  # keep '<...>' verbatim
        else:
            v_start = i
            while i < n and attr_block[i] not in ",;\t\r\n ":
                i += 1
            out[key] = attr_block[v_start:i].strip()
    return out


def _unquote_id(tok: str) -> str:
    tok = tok.strip()
    if tok.startswith('"') and tok.endswith('"') and len(tok) >= 2:
        return tok[1:-1].replace('\\"', '"').replace("\\\\", "\\")
    return tok


def _split_node_port(tok: str) -> Tuple[str, str]:
    tok = tok.strip()
    if tok.startswith('"'):
        # Find closing quote
        i = 1
        while i < len(tok):
            if tok[i] == "\\" and i + 1 < len(tok):
                i += 2
                continue
            if tok[i] == '"':
                i += 1
                break
            i += 1
        nid = _unquote_id(tok[:i])
        port = tok[i:]
        return nid, port
    if ":" in tok:
        idx = tok.index(":")
        return tok[:idx], tok[idx:]
    return tok, ""


def _split_stmt_and_attrs(stmt: str) -> Tuple[str, Dict[str, str]]:
    """Split `head [attrs]` at top level."""
    in_q = False
    hd = 0
    i = len(stmt) - 1
    if stmt.endswith("]"):
        # Find matching '[' scanning forward cleanly
        b_start = -1
        bd = 0
        j = 0
        while j < len(stmt):
            ch = stmt[j]
            if in_q:
                if ch == "\\" and j + 1 < len(stmt):
                    j += 2
                    continue
                if ch == '"':
                    in_q = False
            elif hd > 0:
                if ch == "<":
                    hd += 1
                elif ch == ">":
                    hd -= 1
            else:
                if ch == '"':
                    in_q = True
                elif ch == "<" and bd > 0:
                    hd = 1
                elif ch == "[":
                    if bd == 0:
                        b_start = j
                    bd += 1
                elif ch == "]":
                    bd -= 1
            j += 1
        if b_start >= 0 and bd == 0:
            head = stmt[:b_start].strip()
            attrs = _split_top_level_attrs(stmt[b_start + 1 : -1])
            return head, attrs
    return stmt.strip(), {}


def _find_edge_arrow(head: str) -> Optional[int]:
    in_q = False
    i = 0
    while i < len(head) - 1:
        ch = head[i]
        if in_q:
            if ch == "\\" and i + 1 < len(head):
                i += 2
                continue
            if ch == '"':
                in_q = False
        else:
            if ch == '"':
                in_q = True
            elif head[i : i + 2] == "->":
                return i
        i += 1
    return None


def _parse_block(
    stmts: List[str],
    g: DotGraph,
    cluster: Optional[DotCluster] = None,
    inherited_node_defaults: Optional[Dict[str, str]] = None,
) -> None:
    cur_node_defaults: Dict[str, str] = dict(inherited_node_defaults or {})

    def _record_node_shape(nid: str, explicit_attrs: Dict[str, str]) -> None:
        eff_shape = explicit_attrs.get("shape", cur_node_defaults.get("shape", ""))
        if str(eff_shape).lower() in ("record", "mrecord"):
            g.inferred_record_nodes.add(nid)

    for st in stmts:
        if not st:
            continue
        if st.endswith("}") and "{" in st:
            brace_idx = st.index("{")
            prefix = st[:brace_idx].strip()
            inner = st[brace_idx + 1 : -1].strip()
            inner_stmts = _tokenize_canon_body(inner)
            if prefix.lower().startswith("subgraph "):
                sub_name = _unquote_id(prefix[len("subgraph ") :].strip())
                if sub_name.startswith("cluster"):
                    cl = DotCluster(name=sub_name)
                    _parse_block(inner_stmts, g, cluster=cl, inherited_node_defaults=cur_node_defaults)
                    if cl.nodes or cl.edges or cl.rank_groups:
                        g.clusters.append(cl)
                    continue
            # Check if it's a rank=same / anonymous subgraph block
            sub_g_attrs: Dict[str, str] = {}
            sub_nodes: List[str] = []
            is_rank_block = False
            for ist in inner_stmts:
                ih, ia = _split_stmt_and_attrs(ist)
                if ih == "graph" and "rank" in ia:
                    is_rank_block = True
                    sub_g_attrs.update(ia)
                elif _find_edge_arrow(ih) is None and ih not in ("graph", "node", "edge") and not ih.endswith("}"):
                    nid, _ = _split_node_port(ih)
                    sub_nodes.append(nid)
            if is_rank_block and sub_g_attrs.get("rank") == "same" and len(sub_nodes) >= 2:
                for nid in sub_nodes:
                    g.nodes.setdefault(nid, {})
                    _record_node_shape(nid, g.nodes[nid])
                if cluster is not None:
                    cluster.rank_groups.append(sub_nodes)
                else:
                    g.rank_groups.append(sub_nodes)
            else:
                _parse_block(inner_stmts, g, cluster=cluster, inherited_node_defaults=cur_node_defaults)
            continue

        head, attrs = _split_stmt_and_attrs(st)
        if head == "graph":
            if cluster is not None:
                cluster.attrs.update(attrs)
            else:
                g.graph_attrs.update(attrs)
            continue
        if head == "node":
            cur_node_defaults.update(attrs)
            if cluster is not None:
                cluster.node_attrs.update(attrs)
            else:
                g.node_attrs.update(attrs)
            continue
        if head == "edge":
            if cluster is None:
                g.edge_attrs.update(attrs)
            continue

        arrow = _find_edge_arrow(head)
        if arrow is not None:
            src_raw = head[:arrow].strip()
            dst_raw = head[arrow + 2 :].strip()
            src, sp = _split_node_port(src_raw)
            dst, dp = _split_node_port(dst_raw)
            g.nodes.setdefault(src, {})
            g.nodes.setdefault(dst, {})
            _record_node_shape(src, g.nodes[src])
            _record_node_shape(dst, g.nodes[dst])
            edge = DotEdge(src=src, dst=dst, attrs=attrs)
            if cluster is not None:
                cluster.edges.append(edge)
                if src not in cluster.nodes:
                    cluster.nodes.append(src)
                if dst not in cluster.nodes:
                    cluster.nodes.append(dst)
            else:
                g.edges.append(edge)
            continue

        # Node declaration
        nid, _ = _split_node_port(head)
        if nid:
            cur = g.nodes.get(nid, {})
            cur.update(attrs)
            g.nodes[nid] = cur
            _record_node_shape(nid, cur)
            if cluster is not None and nid not in cluster.nodes:
                cluster.nodes.append(nid)


def parse_real_dot(dot_src: str) -> Optional[DotGraph]:
    """Parse an arbitrary valid Graphviz `digraph` into DotGraph via `dot -Tcanon`."""
    # Reject undirected graphs cleanly
    stripped = re.sub(r"/\*.*?\*/", "", dot_src, flags=re.DOTALL)
    stripped = re.sub(r"//.*", "", stripped)
    if not re.search(r"\bdigraph\b", stripped, flags=re.IGNORECASE):
        return None

    canon = canonicalize_via_dot(dot_src)
    if canon is None:
        return None

    m = re.search(r"\bdigraph\b\s*([^\{]*)\{", canon)
    if not m:
        return None
    gname = _unquote_id(m.group(1).strip()) or "G"
    body_start = m.end()
    body_end = canon.rfind("}")
    if body_end <= body_start:
        return None
    body = canon[body_start:body_end]

    g = DotGraph(name=gname)
    stmts = _tokenize_canon_body(body)
    _parse_block(stmts, g, cluster=None)
    return g
