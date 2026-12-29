"""API giả cho người viết giao diện: không cần kho dữ liệu, mô hình hay khóa OpenAI.

Chạy: uvicorn server:app --app-dir demo/mock --port 8000
Đường dẫn và dạng JSON giống backend/app.py. /api/ask luôn trả về ví dụ cát sỏi.
"""
import json
from datetime import date
from pathlib import Path

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

DATA = json.loads((Path(__file__).parent / "data.json").read_text(encoding="utf-8"))
app = FastAPI(title="ViLexGraph mock")


class Question(BaseModel):
    question: str = Field(min_length=5, max_length=1000)
    as_of: date


def find(group, key):
    if key not in DATA[group]:
        raise HTTPException(404, "Không có dữ liệu mẫu cho yêu cầu này.")
    return DATA[group][key]


@app.get("/api/health")
def health():
    return {"ready": True, "error": None, "model": "dữ liệu mẫu"}


@app.get("/api/examples")
def examples():
    return DATA["examples"]


@app.get("/api/saved")
def saved(lineage_id: str, as_of: date, system: str = "vilexgraph"):
    return find("saved", f"{lineage_id}|{as_of}|{system}")


@app.post("/api/ask")
def ask(q: Question):
    sand = DATA["examples"][0]
    day = sand["dates"][q.as_of.isoformat() >= sand["dates"][1]]
    result = {k: v for k, v in find("saved", f"{sand['lineage_id']}|{day}|vilexgraph").items() if k != "gold"}
    return {**result, "question": q.question, "as_of": q.as_of.isoformat(), "source": "live"}


@app.get("/api/provisions/{provision_id:path}")
def provision(provision_id: str):
    return find("provisions", provision_id)
