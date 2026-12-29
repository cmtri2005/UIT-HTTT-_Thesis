"""API của demo ViLexGraph.

Chạy: demo/.venv/bin/uvicorn app:app --app-dir demo/backend
Dùng lại scripts/demo.handle_request nên truy xuất, sinh và kiểm chứng giống lượt thực nghiệm đã chốt.
"""
import asyncio
import json
import os
import re
import sqlite3
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", TOKENIZERS_PARALLELISM="false")
sys.path.insert(0, str(ROOT / "scripts"))
import demo as core  # noqa: E402  (cũng thêm src/ và scripts/eval/ vào sys.path)
from fastapi import FastAPI, HTTPException  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from pydantic import BaseModel, Field  # noqa: E402

from vilexgraph.framework import generate, retrieve, systems  # noqa: E402
from vilexgraph.framework.corpus import Corpus  # noqa: E402
from vilexgraph.framework.temporal import windows_for  # noqa: E402

RUN = ROOT / "runs/final_test/resolved_706_audit_revision_20261130"
RUNTIME = ROOT / "demo/runtime"
GOLD = ROOT / "data/benchmark/vilextime_final/data/vilextime.jsonl"
SAVED_SYSTEMS = {"vilexgraph": "proposed2", "hybrid": "b4"}
EXAMPLES = json.loads((Path(__file__).parent / "examples.json").read_text(encoding="utf-8"))


class Engine:
    """Mỗi Engine chỉ chạy trên một luồng, vì kết nối SQLite không dùng chung giữa các luồng.
    ponytail: một câu hỏi trực tiếp mỗi lúc, đủ cho buổi trình bày; nhiều người dùng thì mở nhiều tiến trình."""

    def __init__(self):
        config = json.loads((RUN / "execution_config_v5.json").read_text())
        self.specs = {k: systems.SystemSpec(**config["systems"][v]) for k, v in SAVED_SYSTEMS.items()}
        self.model = config["generator"]["model"]
        self.provider = config["generator"]["provider"]
        os.chdir(RUN / "runtime")  # graphx đọc data/temporal.sqlite theo thư mục hiện hành
        self.corpus = Corpus("index.sqlite")
        self.tree = sqlite3.connect("file:data/temporal.sqlite?mode=ro", uri=True)
        self.search = None
        self.saved = self._load_saved()

    def _load_saved(self):
        wanted = {e["lineage_id"] for e in EXAMPLES}
        gold = [r for r in map(json.loads, GOLD.open(encoding="utf-8")) if r["lineage_id"] in wanted]
        rows = {r["id"]: r for r in gold}
        saved = {}
        for name, code in SAVED_SYSTEMS.items():
            for strategy in ("boundary", "mid_interval"):
                with (RUN / f"generated_v5/r1/{strategy}/{code}.jsonl").open(encoding="utf-8") as handle:
                    for p in map(json.loads, handle):
                        if p["id"] in rows:
                            r = rows[p["id"]]
                            saved[r["lineage_id"], r["as_of"], name] = r, p
        return saved

    def load_search(self):
        dense = retrieve.Dense(RUNTIME / "embed/version")
        self.search = retrieve.searcher(self.corpus, self.specs["vilexgraph"],
                                        retrieve.RetrievalCache(RUNTIME / "retrieval.sqlite"), dense=dense)

    def ask(self, question, as_of):
        if self.search is None:
            raise HTTPException(503, "Hệ thống đang nạp dữ liệu, vui lòng thử lại sau ít phút.")
        result = core.handle_request({"question": question, "as_of": as_of}, spec=self.specs["vilexgraph"],
                                     corpus=self.corpus, search=self.search, provider=self.provider,
                                     model=self.model, history=False)
        return self.view(result, "vilexgraph", "live")

    def replay(self, lineage_id, as_of, system):
        found = self.saved.get((lineage_id, as_of, system))
        if not found:
            raise HTTPException(404, "Không có kết quả đã lưu cho câu hỏi và ngày này.")
        row, p = found
        answer = generate.Answer(p["answer"], p["answerable"], tuple(p["citations"]), p["calls"][0]["raw"],
                                 self.provider, self.model, abstention_reason=p["abstention_reason"])
        result = core.handle_request(
            row, spec=self.specs[system], corpus=self.corpus, history=False,
            search=lambda *_: [SimpleNamespace(unit_id=u, signals=()) for u in p["retrieved"]],
            note_builder=lambda *_, **__: [], generator=lambda *_, **__: answer)
        if result["verification"] != p["verification"]:
            raise HTTPException(500, "Kết quả phát lại không khớp nhật ký thực nghiệm.")
        return {**self.view(result, system, "saved"),
                "gold": {"answerable": row["answerable"], "answer": row["answer"]}}

    def view(self, result, system, source):
        answer = result["answer"]
        cited = set(answer["citations"]) if answer else set()
        evidence = []
        for e in result["evidence"]:
            evidence.append({
                "label": e["label"], "unit_id": e["unit_id"], "provision_id": e["provision_id"],
                "kind": e["kind"], "ordinal": e["ordinal"], "text": e["text"],
                "cited": e["unit_id"] in cited, **self.place(e),
                "intervals": self.intervals(e), "in_force": self.in_force(e, result["as_of"])})
        if not answer:
            state = "no_answer"
        elif answer["abstention_reason"]:
            state = "abstained"
        else:
            state = "in_force" if answer["answerable"] else "expired"
        return {"question": result["question"], "as_of": result["as_of"], "system": system, "source": source,
                "state": state, "answer": answer["text"] if answer and state != "abstained" else "",
                "message": result["status"], "verification": result["verification"], "evidence": evidence}

    def document(self, document_id):
        row = self.corpus.db.execute("SELECT law_id, title, effective_from, effective_to FROM documents"
                                     " WHERE document_id=?", (document_id,)).fetchone()
        return dict(row) if row else {"law_id": None, "title": "", "effective_from": None, "effective_to": None}

    def place(self, unit):
        """Vị trí theo cách gọi thông thường, ví dụ: khoản 1 Điều 9."""
        doc = self.document(unit["document_id"])
        if unit["kind"] == "instruction":
            return {"law_id": doc["law_id"], "title": doc["title"], "location": "Lệnh sửa đổi, bãi bỏ"}
        names, node = [], unit["provision_id"]
        while node:
            row = self.tree.execute("SELECT level, title, parent_id FROM provisions WHERE id=?", (node,)).fetchone()
            if not row:
                break
            level, title, node = row
            if level in ("Point", "Clause", "Article"):
                short = re.match(r"(Điểm|Khoản|Điều)\s+[\w.]*\w", title)
                names.append(short[0] if short else title)
            if level == "Article":
                break
        words = " ".join(n[:1].lower() + n[1:] if i and not n.startswith("Điều") else n for i, n in enumerate(names))
        return {"law_id": doc["law_id"], "title": doc["title"],
                "location": words or unit["context"].split(" › ")[-1]}

    def intervals(self, e):
        if e["kind"] == "instruction":
            row = self.corpus.db.execute("SELECT instruction_from FROM units WHERE unit_id=?",
                                         (e["unit_id"],)).fetchone()
            return [[row[0], None]] if row and row[0] else []
        return [list(w) for w in e["effective_intervals"]] if e["layer"] == "version" else []

    def in_force(self, e, as_of):
        spans = self.intervals(e)
        return any(s <= as_of and (not t or as_of < t) for s, t in spans) if spans else None

    def provision(self, provision_id):
        rows = self.corpus.db.execute(
            "SELECT unit_id, document_id, kind, level, ordinal, local_from, local_to, text FROM units"
            " WHERE provision_id=? AND layer='version' ORDER BY ordinal", (provision_id,)).fetchall()
        if not rows:
            raise HTTPException(404, "Không tìm thấy điều khoản.")
        unit = self.corpus.unit(rows[0]["unit_id"])
        doc = self.document(unit.document_id)
        versions = []
        for r in rows:
            effective = [list(w) for w in windows_for(self.corpus, r["unit_id"], "propagated")]
            end = effective[-1][1] if effective else None
            cause = None
            if end and end != r["local_to"]:
                cause = "document" if end == doc["effective_to"] else "ancestor"
            versions.append({"ordinal": r["ordinal"], "text": r["text"], "local": [r["local_from"], r["local_to"]],
                             "effective": effective, "ended_by": cause})
        events = [e for e in core.provision_events(provision_id, Path("data/derived/provision_events.jsonl"))
                  if e["status"] in ("auto_accepted", "verified")]
        place = self.place({"document_id": unit.document_id, "kind": unit.kind, "context": unit.context,
                            "text": unit.text, "provision_id": provision_id, "level": unit.level})
        return {"provision_id": provision_id, **place, "document": doc, "versions": versions, "events": events}


class Lane:
    """Một Engine cùng luồng riêng của nó."""

    def __init__(self):
        self.worker, self.engine = ThreadPoolExecutor(max_workers=1), None

    async def run(self, method, *args):
        return await asyncio.get_running_loop().run_in_executor(
            self.worker, lambda: getattr(self.engine, method)(*args))

    async def open(self):
        self.engine = await asyncio.get_running_loop().run_in_executor(self.worker, Engine)


# Tách hai luồng để câu hỏi mẫu xem được ngay cả khi dữ liệu truy xuất đang nạp hoặc đang trả lời câu khác.
reader, live = Lane(), Lane()
state = {"ready": False, "error": None}


async def warm_up():
    try:
        await live.run("load_search")
        # Đọc trước chỉ mục để câu hỏi đầu tiên không phải chờ ổ đĩa.
        await live.run("search", EXAMPLES[0]["question"], EXAMPLES[0]["dates"][0])
        state["ready"] = True
    except Exception as exc:
        state["error"] = f"{type(exc).__name__}: {exc}"


@asynccontextmanager
async def lifespan(_app):
    await reader.open()
    await live.open()
    task = asyncio.create_task(warm_up())
    yield
    task.cancel()


app = FastAPI(title="ViLexGraph demo", lifespan=lifespan)


class Question(BaseModel):
    question: str = Field(min_length=5, max_length=1000)
    as_of: date


@app.get("/api/health")
async def health():
    return {**state, "model": reader.engine.model}


@app.get("/api/examples")
async def examples():
    return EXAMPLES


@app.get("/api/saved")
async def saved(lineage_id: str, as_of: date, system: str = "vilexgraph"):
    return await reader.run("replay", lineage_id, as_of.isoformat(), system)


@app.post("/api/ask")
async def ask(q: Question):
    if not state["ready"]:
        raise HTTPException(503, state["error"] or "Hệ thống đang nạp dữ liệu, vui lòng thử lại sau ít phút.")
    return await live.run("ask", q.question.strip(), q.as_of.isoformat())


@app.get("/api/provisions/{provision_id:path}")
async def provision(provision_id: str):
    return await reader.run("provision", provision_id)


DIST = ROOT / "demo/frontend/dist"
if DIST.exists():
    app.mount("/", StaticFiles(directory=DIST, html=True))
