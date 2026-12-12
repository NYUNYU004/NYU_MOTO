"""Editorial scope shared by the collector and publication step."""
import re
import json
import sys
from pathlib import Path

ACTIVE = {"KTM", "DUCATI", "BMW"}
ENDURO = re.compile(r"hard[\s-]*enduro|erzberg(?:rodeo)?|romaniacs|\bhewc\b|하드\s*엔듀로", re.I)
GP = re.compile(r"\bmoto\s*(?:gp|2|3)\b|모토\s*(?:gp|2|3)|grand prix motorcycle", re.I)

def classify(row, source=None):
    source = source or {}
    title = row.get("titleOriginal") or ""
    raw = title + " " + (row.get("summaryOriginal") or "")[:400]
    sport = source.get("sport") or row.get("sport")
    if not sport:
        if ENDURO.search(title):
            sport = "enduro"
        elif GP.search(title):
            sport = "motogp"
    if sport:
        row["sport"] = sport
        if sport == "enduro":
            row["event"] = ("erzbergrodeo" if re.search("erzberg", raw, re.I) else
                            "romaniacs" if re.search("romaniacs", raw, re.I) else
                            source.get("event") or row.get("event") or "hewc")
        else:
            row["event"] = ("moto2" if re.search(r"\bmoto\s*2\b", title, re.I) else
                            "moto3" if re.search(r"\bmoto\s*3\b", title, re.I) else "motogp")
    return bool(row.get("brand") in ACTIVE or sport in ("enduro", "motogp"))

def prune(path, sources):
    data = json.loads(path.read_text(encoding="utf-8"))
    ids = {s["id"]:s for s in sources}
    data["items"] = [row for row in data["items"] if classify(row, ids.get(row.get("sourceId")))]
    data["sources"] = [s for s in data["sources"] if s["id"] in ids]
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

if __name__ == "__main__":
    assert not classify({"brand":"HONDA","titleOriginal":"New scooter"})
    assert classify({"brand":"YAMAHA","titleOriginal":"MotoGP race highlights"})
    assert classify({"brand":"KTM","titleOriginal":"New model"})
    assert classify({"titleOriginal":"Red Bull Erzbergrodeo"}) 
    prune(Path(sys.argv[1]), json.loads(Path("sources.json").read_text(encoding="utf-8")))
