"""Lưu phản hồi thật của API thành JSON mẫu. Cần máy chủ đầy đủ đang chạy ở cổng 8000."""
import json
from pathlib import Path
from urllib.parse import quote, urlencode
from urllib.request import urlopen

BASE, OUT = "http://127.0.0.1:8000/api", Path(__file__).parent


def get(path):
    return json.load(urlopen(BASE + path))


examples = get("/examples")
data = {"examples": examples, "saved": {}, "provisions": {}}
for e in examples:
    data["provisions"][e["lineage_id"]] = get("/provisions/" + quote(e["lineage_id"]))
    for day in e["dates"]:
        for system in ("vilexgraph", "hybrid"):
            r = get("/saved?" + urlencode({"lineage_id": e["lineage_id"], "as_of": day, "system": system}))
            r["evidence"] = [x for x in r["evidence"] if x["cited"]] + [x for x in r["evidence"] if not x["cited"]][:3]
            data["saved"][f"{e['lineage_id']}|{day}|{system}"] = r
(OUT / "data.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
