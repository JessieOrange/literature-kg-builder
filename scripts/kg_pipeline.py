#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""literature-kg-builder 的确定性流水线脚本（仅依赖 Python 标准库）。

子命令：
  read-input     读取并校验输入文件（corpus-manifest/material/primary/secondary/…）
  validate-graph 校验图谱节点与边的 provenance 与结构
  query          在图谱上执行结构化查询（按类型/关系/对齐组）
  assemble       组装 result.json / graph.json / alignment.json / queries.json

所有命令输出 JSON 到 stdout；错误也以 JSON 返回（status=error），绝不静默失败。
"""
import argparse
import json
import sys
from pathlib import Path

REQUIRED_NODE_FIELDS = ("node_id", "name", "type", "source_id", "paragraph_id", "quote")
REQUIRED_EDGE_FIELDS = ("edge_id", "source_node", "target_node", "relation", "source_id", "paragraph_id", "quote")
VALID_NODE_TYPES = {"researcher", "material", "method", "task", "metric", "conclusion"}
VALID_RELATIONS = {"uses", "compares", "outperforms", "supports", "contradicts", "applies_to", "reports", "evaluates"}


def _emit(obj):
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def _load_json(path):
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"文件不存在: {path}")
    with p.open(encoding="utf-8") as f:
        return json.load(f)


def _count_paragraphs(obj):
    """尽力从各种 JATS 结构里数出段落。返回 (paragraph_count, 探测到的键)。"""
    if isinstance(obj, list):
        return len(obj), "list"
    if isinstance(obj, dict):
        for k in ("paragraphs", "body", "sections", "content", "items", "entries"):
            if k in obj and isinstance(obj[k], (list, dict)):
                inner = obj[k]
                if isinstance(inner, list):
                    return len(inner), k
                return _count_paragraphs(inner)
        # 深一层探测
        for k, v in obj.items():
            if isinstance(v, list) and v and isinstance(v[0], dict):
                return len(v), k
    return 0, None


# --------------------------------------------------------------------------- #
# read-input
# --------------------------------------------------------------------------- #
def cmd_read_input(args):
    files = args.files or [
        "corpus-manifest.json",
        "material.json",
        "primary-material.json",
        "secondary-material.json",
        "secondary-publisher.xml",
    ]
    report = {"status": "ok", "files": []}
    for fn in files:
        p = Path(args.dir) / fn if args.dir else Path(fn)
        entry = {"file": fn, "exists": p.exists()}
        if not p.exists():
            report["files"].append(entry)
            continue
        entry["size_bytes"] = p.stat().st_size
        if fn.endswith(".json"):
            try:
                obj = json.loads(p.read_text(encoding="utf-8", errors="replace"))
                entry["json"] = True
                if isinstance(obj, dict):
                    entry["top_keys"] = sorted(obj.keys())[:20]
                elif isinstance(obj, list):
                    entry["json_type"] = "list"
                    entry["items"] = len(obj)
                n, key = _count_paragraphs(obj)
                entry["paragraphs"] = n
                entry["paragraph_key"] = key
            except Exception as exc:  # noqa: BLE001
                entry["json"] = False
                entry["error"] = f"{type(exc).__name__}: {exc}"
        else:
            entry["json"] = False
            try:
                txt = p.read_text(encoding="utf-8", errors="replace")
                entry["lines"] = len(txt.splitlines())
            except Exception as exc:  # noqa: BLE001
                entry["error"] = f"{type(exc).__name__}: {exc}"
        report["files"].append(entry)
    _emit(report)
    return 0


# --------------------------------------------------------------------------- #
# validate-graph
# --------------------------------------------------------------------------- #
def cmd_validate_graph(args):
    nodes = _load_json(args.nodes)
    edges = _load_json(args.edges)
    nlist = nodes.get("nodes", nodes) if isinstance(nodes, dict) else nodes
    elist = edges.get("edges", edges) if isinstance(edges, dict) else edges

    issues = []
    node_ids = {}
    for n in nlist:
        nid = n.get("node_id")
        if not nid:
            issues.append({"kind": "node_missing_id", "node": n.get("name", "?")})
            continue
        if nid in node_ids:
            issues.append({"kind": "duplicate_node_id", "node_id": nid})
        node_ids[nid] = n
        for f in REQUIRED_NODE_FIELDS:
            if not n.get(f):
                issues.append({"kind": "missing_field", "node_id": nid, "field": f})
        if n.get("type") not in VALID_NODE_TYPES:
            issues.append({"kind": "unknown_node_type", "node_id": nid, "type": n.get("type")})

    edge_ids = set()
    for e in elist:
        eid = e.get("edge_id")
        if not eid:
            issues.append({"kind": "edge_missing_id"})
            continue
        if eid in edge_ids:
            issues.append({"kind": "duplicate_edge_id", "edge_id": eid})
        edge_ids.add(eid)
        for f in REQUIRED_EDGE_FIELDS:
            if not e.get(f):
                issues.append({"kind": "missing_field", "edge_id": eid, "field": f})
        if e.get("relation") not in VALID_RELATIONS:
            issues.append({"kind": "unknown_relation", "edge_id": eid, "relation": e.get("relation")})
        for endpoint in (e.get("source_node"), e.get("target_node")):
            if endpoint and endpoint not in node_ids:
                issues.append({"kind": "dangling_edge", "edge_id": eid, "endpoint": endpoint})

    _emit({
        "status": "ok",
        "nodes": len(nlist),
        "edges": len(elist),
        "issues": len(issues),
        "issue_list": issues,
    })
    return 0


# --------------------------------------------------------------------------- #
# query
# --------------------------------------------------------------------------- #
def cmd_query(args):
    nodes = _load_json(args.nodes)
    edges = _load_json(args.edges)
    nlist = nodes.get("nodes", nodes) if isinstance(nodes, dict) else nodes
    elist = edges.get("edges", edges) if isinstance(edges, dict) else edges

    queries = []
    # Q1: 各类型实体
    by_type = {}
    for n in nlist:
        by_type.setdefault(n.get("type", "?"), []).append(n.get("node_id"))
    queries.append({
        "query": "按实体类型列出全部节点",
        "result_nodes": by_type,
        "evidence": [{"node_id": n.get("node_id"), "source_id": n.get("source_id"),
                      "paragraph_id": n.get("paragraph_id"), "quote": n.get("quote")}
                     for n in nlist],
    })
    # Q2: 各关系类型
    by_rel = {}
    for e in elist:
        by_rel.setdefault(e.get("relation", "?"), []).append({
            "edge_id": e.get("edge_id"),
            "pair": [e.get("source_node"), e.get("target_node")],
        })
    queries.append({
        "query": "按关系类型列出全部边（方向）",
        "result_edges": by_rel,
        "evidence": [{"edge_id": e.get("edge_id"), "source_id": e.get("source_id"),
                      "paragraph_id": e.get("paragraph_id"), "quote": e.get("quote")}
                     for e in elist],
    })
    # Q3: 跨源（两篇论文都有节点）的类型
    per_src = {}
    for n in nlist:
        per_src.setdefault(n.get("source_id", "?"), set()).add(n.get("node_id"))
    queries.append({
        "query": "各 source_id 的节点覆盖",
        "result": {k: len(v) for k, v in per_src.items()},
    })
    _emit({"status": "ok", "queries": queries})
    return 0


# --------------------------------------------------------------------------- #
# assemble
# --------------------------------------------------------------------------- #
def cmd_assemble(args):
    nodes = _load_json(args.nodes)
    edges = _load_json(args.edges)
    alignment = _load_json(args.alignment) if Path(args.alignment).exists() else {}
    queries = _load_json(args.queries) if Path(args.queries).exists() else {}
    corpus = _load_json(args.corpus) if Path(args.corpus).exists() else {}

    nlist = nodes.get("nodes", nodes) if isinstance(nodes, dict) else nodes
    elist = edges.get("edges", edges) if isinstance(edges, dict) else edges
    alist = alignment.get("alignment", alignment) if isinstance(alignment, dict) else alignment

    result = {
        "case_id": args.case_id or "unknown",
        "status": "success" if (nlist and elist) else "partial",
        "task_type": "literature_knowledge_graph",
        "corpus": corpus,
        "graph": {"nodes": nlist, "edges": elist},
        "alignment": alist,
        "queries": queries,
        "uncertainty": [],
        "change_log": [],
    }

    out_dir = Path(args.out) if args.out else Path(".")
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "graph.json").write_text(
        json.dumps({"nodes": nlist, "edges": elist}, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "alignment.json").write_text(json.dumps(alist, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "queries.json").write_text(json.dumps(queries, ensure_ascii=False, indent=2), encoding="utf-8")

    _emit({"status": "ok", "result_path": str(out_dir / "result.json"),
           "nodes": len(nlist), "edges": len(elist)})
    return 0


def main():
    p = argparse.ArgumentParser(description="literature-kg-builder 确定性流水线")
    sub = p.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("read-input", help="读取并校验输入文件")
    r.add_argument("--dir", help="输入文件所在目录")
    r.add_argument("files", nargs="*", help="指定文件（缺省用标准清单）")
    r.set_defaults(func=cmd_read_input)

    v = sub.add_parser("validate-graph", help="校验图谱结构")
    v.add_argument("--nodes", required=True)
    v.add_argument("--edges", required=True)
    v.set_defaults(func=cmd_validate_graph)

    q = sub.add_parser("query", help="结构化查询")
    q.add_argument("--nodes", required=True)
    q.add_argument("--edges", required=True)
    q.set_defaults(func=cmd_query)

    a = sub.add_parser("assemble", help="组装输出")
    a.add_argument("--case-id", required=True)
    a.add_argument("--nodes", required=True)
    a.add_argument("--edges", required=True)
    a.add_argument("--alignment", required=True)
    a.add_argument("--queries", required=True)
    a.add_argument("--corpus", required=True)
    a.add_argument("--out", required=True)
    a.set_defaults(func=cmd_assemble)

    args = p.parse_args()
    try:
        return args.func(args)
    except Exception as exc:  # noqa: BLE001
        _emit({"status": "error", "error": f"{type(exc).__name__}: {exc}"})
        return 1


if __name__ == "__main__":
    sys.exit(main())
