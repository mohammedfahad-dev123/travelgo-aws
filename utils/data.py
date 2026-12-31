# utils/data.py
import json
from pathlib import Path

PROCESSED = Path(__file__).resolve().parent.parent / "processed" / "transport.jsonl"


def load_transport():
    buckets = {"bus": [], "train": [], "flight": []}
    with open(PROCESSED, encoding="utf-8") as f:
        for line in f:
            row = json.loads(line)
            buckets.setdefault(row["mode"], []).append(row)
    return buckets


transport_data = load_transport()