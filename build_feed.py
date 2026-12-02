"""Builds the news feed once and writes it for GitHub Pages: v1 (public/api/feed.json) and v2 (public/api/v2/)."""
import json
from pathlib import Path

import build_v2
import server

OUT = Path(__file__).resolve().parent / "public" / "api" / "feed.json"

data = server.build()
OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

ok = sum(1 for s in data["sources"] if s["ok"])
print(f"{ok}/{len(data['sources'])} feeds OK, {len(data['items'])} headlines, "
      f"{len(data['clusters'])} stories, {len(data['videos'])} videos -> {OUT}")

v2_files = build_v2.write(data, OUT.parent.parent)
print(f"{v2_files} v2 files -> {OUT.parent / 'v2'}")
