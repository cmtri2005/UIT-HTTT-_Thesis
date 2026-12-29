"""SOTA retrieval add-ons for the strong baselines (post hoc, 01/12/2026).

Two families, each a baseline in its own right, never part of the proposed system:

* Query expansion (`b4_qe`): RAG-Fusion rewrites (Rackauckas 2024) plus one HyDE /
  query2doc pseudo-passage (Gao et al. 2023; Wang et al. 2023). Every query is run
  through the same hybrid retriever, all lists are fused by RRF, and the cross-encoder
  reranks the fused pool against the *original* question.
* Graph query (`b5_ppr`): Personalized PageRank over the provision graph seeded by the
  reranked hits, the retrieval step of HippoRAG (Gutiérrez et al. 2024, 2025), with no
  temporal filter.

Expansions are generated once per question and frozen in a JSONL store, like the
retrieval cache: both runs r1/r2 and every system read the same text, so the
expansion is part of the retrieval input, not a second source of run-to-run noise.
"""
from __future__ import annotations

import fcntl
import hashlib
import json
import os
from pathlib import Path

from .retrieve import RRF_K, Hit

N_REWRITES = 3
PPR_DAMPING = 0.5          # HippoRAG's restart setting
PPR_ITERATIONS = 30
PPR_HOPS = 2

EXPANSION_SYSTEM = (
    "Bạn hỗ trợ tìm kiếm văn bản pháp luật Việt Nam. Chỉ trả về JSON hợp lệ, không thêm chữ nào khác."
)
EXPANSION_USER = (
    "Câu hỏi: {question}\n\n"
    "Trả về JSON với hai khóa:\n"
    '- "rewrites": danh sách đúng {n} cách diễn đạt lại câu hỏi, dùng thuật ngữ pháp lý '
    "mà văn bản quy phạm pháp luật thường dùng; mỗi cách một câu.\n"
    '- "passage": một đoạn ngắn (tối đa 120 từ) viết theo văn phong điều, khoản của văn bản '
    "quy phạm pháp luật Việt Nam, có thể trả lời câu hỏi. Đoạn này chỉ dùng để tìm kiếm, "
    "không cần đúng sự thật."
)


def question_key(question: str) -> str:
    return hashlib.sha256(question.encode()).hexdigest()


def parse_expansion(raw: str) -> dict:
    """The model's JSON, checked; a malformed reply is an error, never an empty expansion."""
    text = raw.strip()
    if text.startswith("```"):
        text = text.strip("`").removeprefix("json").strip()
    value = json.loads(text)
    rewrites = [r.strip() for r in value.get("rewrites", []) if isinstance(r, str) and r.strip()]
    passage = value.get("passage", "")
    if len(rewrites) != N_REWRITES or not isinstance(passage, str) or not passage.strip():
        raise ValueError(f"expansion does not have {N_REWRITES} rewrites and one passage")
    return {"rewrites": rewrites, "passage": passage.strip()}


class ExpansionStore:
    """question -> frozen expansion, append-only; one generator call per question, ever."""

    def __init__(self, path: Path | str, generate=None, settings: dict | None = None) -> None:
        self.path, self.generate, self.settings = Path(path), generate, settings or {}
        self.saved: dict[str, dict] = {}
        self._load()

    def _load(self) -> None:
        if not self.path.exists():
            return
        saved = {}
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                if row["key"] in saved:
                    raise ValueError(f"duplicate expansion for {row['key']}")
                saved[row["key"]] = row
        self.saved = saved

    def queries(self, question: str) -> list[str]:
        """The original question first, then the rewrites, then the pseudo-passage."""
        key = question_key(question)
        row = self.saved.get(key)
        if row is None:
            if self.generate is None:
                raise KeyError(f"no frozen expansion for question {key[:12]}; generate the store first")
            self.path.parent.mkdir(parents=True, exist_ok=True)
            # r1 and r2 run in parallel: the lock makes the first writer the only one; the other rereads.
            with self.path.with_suffix(".lock").open("a") as guard:
                fcntl.flock(guard, fcntl.LOCK_EX)
                self._load()
                row = self.saved.get(key)
                if row is None:
                    raw, meta = self.generate(EXPANSION_SYSTEM,
                                              EXPANSION_USER.format(question=question, n=N_REWRITES))
                    row = {"key": key, "question": question, **parse_expansion(raw),
                           "raw": raw, "settings": self.settings, **meta}
                    with self.path.open("a", encoding="utf-8") as f:
                        f.write(json.dumps(row, ensure_ascii=False) + "\n")
                        f.flush()
                        os.fsync(f.fileno())
                    self.saved[key] = row
        return [question, *row["rewrites"], row["passage"]]


def fuse_many(rankings: list[list[Hit]], k: int) -> list[Hit]:
    """RRF over any number of ranked lists (RAG-Fusion); ties break on unit id."""
    scores: dict[str, float] = {}
    for hits in rankings:
        for rank, hit in enumerate(hits, 1):
            scores[hit.unit_id] = scores.get(hit.unit_id, 0.0) + 1 / (RRF_K + rank)
    order = sorted(scores, key=lambda u: (-scores[u], u))[:k]
    return [Hit(u, {"fusion_rrf": scores[u]}) for u in order]


def personalized_pagerank(edges: dict[str, set[str]], seeds: dict[str, float], *,
                          damping: float = PPR_DAMPING, iterations: int = PPR_ITERATIONS) -> dict[str, float]:
    """Power iteration on an undirected graph; restart mass goes back to the seeds.

    ponytail: local subgraph only (PPR_HOPS around the seeds), not the whole 1,5M-unit graph;
    HippoRAG runs it over the full KG, which this corpus cannot afford per query on CPU.
    """
    nodes = set(edges) | set(seeds) | {n for out in edges.values() for n in out}
    total = sum(seeds.values())
    if not total:
        return {}
    restart = {n: seeds.get(n, 0.0) / total for n in nodes}
    rank = dict(restart)
    for _ in range(iterations):
        nxt = {n: (1 - damping) * restart[n] for n in nodes}
        for n in nodes:
            out = edges.get(n, ())
            if out:
                share = damping * rank[n] / len(out)
                for m in out:
                    nxt[m] += share
            else:                      # dangling: its mass restarts
                for m, r in restart.items():
                    nxt[m] += damping * rank[n] * r
        rank = nxt
    return rank


def ppr_rank(graph, hits: list[Hit], k: int, *, hops: int = PPR_HOPS) -> list[Hit]:
    """HippoRAG-style ranking over the asis layer: provisions and the instructions aimed at them.

    Seeds are the reranked hits, weighted by reciprocal rank; edges are the tree (`part`) and
    the instruction -> target link (`rel`), with no effectivity filter (a non-temporal baseline).
    """
    corpus = graph.corpus
    units = {u.unit_id: u for u in corpus.units([h.unit_id for h in hits])}
    seeds: dict[str, float] = {}
    for rank, hit in enumerate(hits, 1):
        unit = units.get(hit.unit_id)
        node = unit.provision_id if unit is not None and unit.provision_id else hit.unit_id
        seeds[node] = seeds.get(node, 0.0) + 1 / rank
    edges: dict[str, set[str]] = {}

    def link(a: str, b: str) -> None:
        edges.setdefault(a, set()).add(b)
        edges.setdefault(b, set()).add(a)

    frontier = {n for n in seeds if n.startswith("provision:")}
    seen = set(frontier)
    for _ in range(hops):
        nxt = set()
        for pid in frontier:
            for other in graph.part(pid):
                link(pid, other)
                nxt.add(other)
            for instruction in graph.rel(pid):
                link(pid, instruction)
        frontier = nxt - seen
        seen |= nxt
    scores = personalized_pagerank(edges, seeds)
    provision_nodes = [n for n in scores if n.startswith("provision:")]
    unit_of: dict[str, str] = {}
    for unit_id in graph._units_of(provision_nodes, "asis"):
        pid = corpus.unit(unit_id).provision_id
        unit_of.setdefault(pid, unit_id)
    ranked = []
    for node, score in scores.items():
        unit_id = unit_of.get(node) if node.startswith("provision:") else node
        if unit_id is not None and score > 0:
            ranked.append((score, unit_id))
    ranked.sort(key=lambda p: (-p[0], p[1]))
    out, kept = [], set()
    for score, unit_id in ranked:
        if unit_id not in kept:
            kept.add(unit_id)
            out.append(Hit(unit_id, {"ppr": score}))
        if len(out) == k:
            break
    return out
