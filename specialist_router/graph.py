"""Stage 12: relationships declared by model authors, and what they point to that the catalog lacks. No model."""
from collections import Counter

import networkx as nx


def edges(repos, family):
    """repos: {entry key: hub repo}; family: {repo: [[relation, parent repo]]} -> [(child key, parent key, relation)]"""
    known = {r.lower(): k for k, r in repos.items()}
    return sorted({(k, known[parent.lower()], rel) for k, r in repos.items() for rel, parent in family.get(r, [])
                   if parent.lower() in known and known[parent.lower()] != k})


def missing_parents(repos, family):
    known = {r.lower() for r in repos.values()}
    count = Counter(parent for r in set(repos.values()) for parent in {p for _, p in family.get(r, [])} if parent.lower() not in known)
    return sorted(count.items(), key=lambda kv: (-kv[1], kv[0]))


def ranking(links):
    """PageRank over child -> parent edges, and communities of related entries."""
    g = nx.DiGraph((a, b) for a, b, _ in links)
    if not g:
        return {}, []
    groups = nx.community.louvain_communities(g.to_undirected(), seed=1)
    return nx.pagerank(g), sorted((sorted(c) for c in groups), key=len, reverse=True)
