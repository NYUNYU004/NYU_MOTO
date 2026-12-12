"""Recover a validated previous Pages snapshot when it is newer than the local copy."""
import json
import sys
from pathlib import Path
from urllib.parse import urlsplit

source = Path(sys.argv[1])
destination = Path("site/data/feed.json")
try:
    data = json.loads(source.read_text(encoding="utf-8"))
    local = json.loads(destination.read_text(encoding="utf-8"))
    valid = (data["schema"] == 1 and len(data["items"]) <= 1800 and
             all(urlsplit(row["url"]).scheme == "https" and row["id"] for row in data["items"]) and
             isinstance(data["sources"],list))
    if valid and len(data["items"]) >= 2 and data["updatedAt"] >= local["updatedAt"]:
        destination.write_bytes(source.read_bytes())
except (OSError, ValueError, TypeError, KeyError):
    print("Previously published feed was unavailable or incompatible.")
