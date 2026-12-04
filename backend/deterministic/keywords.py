"""Algorithmic keyword network engine — PURE, zero LLM.

Builds a term co-occurrence graph from SEO keywords + trend terms and ranks
terms with the PageRank formula:

    PR(u) = (1-d)/N + d * sum(PR(v)/L(v)) for v in B_u

Edges come from token-overlap (Jaccard) similarity between terms; isolates
are attached to their best partner so the graph stays connected.
"""
from __future__ import annotations

import re

import networkx as nx

from backend.deterministic import normalize_terms

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_TOP_N = 20


def _tokens(term: str) -> set[str]:
    return set(_TOKEN_RE.findall(term.lower()))


def build_keyword_network(
    keywords: list[object], trend_terms: list[object]
) -> dict:
    """Return {nodes[], edges[], pagerank{term: float}}.

    nodes: top-20 terms by PageRank -> [{id, label, score}]
    edges: weighted edges among the top-20 -> [{source, target, weight}]
    pagerank: score for every input term.
    """
    terms = normalize_terms([*(keywords or []), *(trend_terms or [])])

    if not terms:
        return {"nodes": [], "edges": [], "pagerank": {}}
    if len(terms) == 1:
        t = terms[0]
        return {
            "nodes": [{"id": t, "label": t, "score": 1.0}],
            "edges": [],
            "pagerank": {t: 1.0},
        }

    toks = {t: _tokens(t) for t in terms}
    g = nx.Graph()
    for t in terms:
        g.add_node(t)

    def overlap(a: str, b: str) -> float:
        ta, tb = toks[a], toks[b]
        union = ta | tb
        return len(ta & tb) / len(union) if union else 0.0

    for i in range(len(terms)):
        for j in range(i + 1, len(terms)):
            w = overlap(terms[i], terms[j])
            if w > 0:
                g.add_edge(terms[i], terms[j], weight=round(w, 3))

    # Attach isolates to their best partner so PageRank sees one component.
    for t in terms:
        if g.degree(t) == 0:
            best, best_w = None, -1.0
            for other in terms:
                if other == t:
                    continue
                w = overlap(t, other)
                if w > best_w:
                    best, best_w = other, w
            g.add_edge(t, best, weight=round(max(best_w, 0.05), 3))

    pr: dict[str, float] = nx.pagerank(g, weight="weight")
    ranked = sorted(pr.items(), key=lambda kv: kv[1], reverse=True)
    top_terms = [t for t, _ in ranked[:_TOP_N]]
    top_set = set(top_terms)

    nodes = [
        {"id": t, "label": t, "score": round(score, 4)} for t, score in ranked[:_TOP_N]
    ]
    edges = [
        {"source": a, "target": b, "weight": g[a][b]["weight"]}
        for a, b in g.edges()
        if a in top_set and b in top_set
    ]
    return {
        "nodes": nodes,
        "edges": edges,
        # full precision: PageRank scores must sum to 1 (nodes carry rounded display scores)
        "pagerank": dict(ranked),
    }
