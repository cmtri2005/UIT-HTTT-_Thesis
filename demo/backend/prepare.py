"""Dựng demo/runtime/embed/version từ bản sao vectơ, không ghi vào thư mục chạy đã khóa.

Liên kết shard của lượt chạy cuối đã hỏng. Bản sao ở graphrag-legal-thesis khớp vị trí với kho cuối,
trừ vài đoạn được thêm khi sửa kho; các đoạn đó được mã hóa lại bằng đúng mô hình.
"""
import argparse
import shutil
import sqlite3
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
LOCKED = ROOT / "runs/final_test/resolved_706_audit_revision_20261130/runtime"
OUT = ROOT / "demo/runtime/embed/version"


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--vectors", type=Path,
                    default=ROOT.parent / "graphrag-legal-thesis/data/derived/embed/version-vietnamese-embedding")
    source = ap.parse_args().vectors.resolve()

    OUT.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(LOCKED / "embed/version/texts.sqlite", OUT / "texts.sqlite")
    db = sqlite3.connect(OUT / "texts.sqlite")
    old = sqlite3.connect(f"file:{source}/texts.sqlite?mode=ro", uri=True)
    missing = []
    for shard, in db.execute("SELECT DISTINCT shard FROM text ORDER BY shard").fetchall():
        rows = db.execute("SELECT row, sha FROM text WHERE shard=? ORDER BY row", (shard,)).fetchall()
        name = f"shard-{shard:05d}.npy"
        if rows == old.execute("SELECT row, sha FROM text WHERE shard=? ORDER BY row", (shard,)).fetchall():
            (OUT / name).unlink(missing_ok=True)
            (OUT / name).symlink_to((source / name).resolve(strict=True))
        else:
            missing.append((name, [sha for _, sha in rows]))
    print("shard phải mã hóa lại:", [(n, len(s)) for n, s in missing])
    if sum(len(s) for _, s in missing) > 1000:
        raise SystemExit("Bản sao vectơ không khớp kho; cần mã hóa lại toàn bộ bằng scripts/eval/embed_corpus.py")

    from pyvi.ViTokenizer import tokenize
    from sentence_transformers import SentenceTransformer
    from vilexgraph.framework.corpus import Corpus
    meta = dict(db.execute("SELECT key, value FROM meta"))
    model = SentenceTransformer(meta["model"], device="cpu")
    model.max_seq_length = int(meta["max_seq_length"])
    corpus = Corpus(LOCKED / "index.sqlite")

    def encode(shas):
        units = [db.execute("SELECT unit_id FROM unit WHERE sha=? LIMIT 1", (s,)).fetchone()[0] for s in shas]
        texts = [tokenize(corpus.unit(u).retrieval_text(True)) for u in units]
        return model.encode(texts, normalize_embeddings=True, convert_to_numpy=True)

    # Kiểm tra: mã hóa lại 8 đoạn đã có vectơ phải ra gần như đúng vectơ cũ.
    known = db.execute("SELECT row, sha FROM text WHERE shard=0 ORDER BY row LIMIT 8").fetchall()
    stored = np.load(OUT / "shard-00000.npy", mmap_mode="r")[[r for r, _ in known]].astype(np.float32)
    cos = (encode([s for _, s in known]) * stored).sum(axis=1)
    print("cosine với vectơ cũ:", cos.round(4))
    assert cos.min() > 0.999, "mô hình hoặc cách tách từ không khớp với vectơ đã lưu"
    for name, shas in missing:
        (OUT / name).unlink(missing_ok=True)
        np.save(OUT / name, encode(shas).astype(np.float16))
    print("xong:", OUT)


if __name__ == "__main__":
    main()
