"""Fail a publish when required static assets or actual seed records are missing."""
import json
from pathlib import Path
from urllib.parse import urlsplit

site = Path(__file__).resolve().parents[1] / "site"
for asset in ("index.html","style.css","app.js","assets/logo.png","assets/logo-light.png","assets/icon.png"):
    assert (site / asset).stat().st_size > 0, asset
feed = json.loads((site/"data/feed.json").read_text(encoding="utf-8"))
assert feed["schema"] == 1 and feed["updatedAt"]
assert len(feed["items"]) == len({item["id"] for item in feed["items"]})
translated_types = set()
for item in feed["items"]:
    url = urlsplit(item["url"])
    assert url.scheme == "https" and url.hostname and not url.username
    assert item["titleOriginal"] and item["type"] in {"article","video"}
    assert item["region"] in {"kr","global"} and item["sourceType"] in {"official","media"}
    if item["type"] == "video":
        assert url.hostname == "www.youtube.com" and len(item["videoId"]) == 11
    if item["translationStatus"] == "translated":
        assert item["titleKo"] and item["translatedAt"]
        translated_types.add(item["type"])
assert translated_types == {"article","video"}, "A translated official article and video are required"

instagram_path = site/"data/instagram.json"
if instagram_path.exists():
    instagram = json.loads(instagram_path.read_text(encoding="utf-8"))
    assert instagram["schema"] == 1 and instagram["updatedAt"]
    assert len(instagram["items"]) == len({item["id"] for item in instagram["items"]})
    for item in instagram["items"]:
        url = urlsplit(item["url"])
        assert url.scheme == "https" and url.hostname in {"www.instagram.com","instagram.com"}
        assert item["channel"] == "instagram" and item["sourceType"] == "official"
        assert item["brand"] in {"KTM","DUCATI","BMW"} and item["region"] in {"kr","global"}
        assert item["titleKo"] and item["account"]
