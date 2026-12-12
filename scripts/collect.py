"""Collect public first-party sources, keep good rows on failure, and publish JSON."""
import argparse
import concurrent.futures
import hashlib
import json
import os
import re
import threading
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit
from urllib.robotparser import RobotFileParser

import dateparser
import requests
from bs4 import BeautifulSoup

from translate import LocalTranslator, language
from editorial import apply_editorial, poor_korean, video_description
from scope import classify

ROOT = Path(__file__).resolve().parents[1]
FILE = ROOT / "site/data/feed.json"
USER_AGENT = "NYUMOTOFeed/1.0 (+https://github.com/NYUNYU004/NYU_MOTO)"
TRACKING = {"from", "fbclid", "gclid", "imageid", "forceSitePreference", "offset", "sk", "sw", "q", "pageIndex", "selEndYn", "selSearch", "selSearchText", "txtSearch", "scstoryKeyword"}
BRANDS = {"DUCATI":r"두카티|Ducati", "KTM":r"\bKTM\b", "BMW":r"\bBMW\b|모토라드",
          "HONDA":r"혼다|\bHonda\b", "YAMAHA":r"야마하|\bYamaha\b"}
TAGS = {"신차":r"launch|unveil|세계 최초|신차|공개|출시|発表|発売|premiere|präsent",
        "레이싱":r"MotoGP|race|racing|enduro|rally|레이싱|랠리|모토GP|Superbike",
        "행사":r"event|show|EICMA|시승|행사|모터쇼|開催|出展",
        "리콜":r"recall|리콜|リコール", "기술":r"suspension|torque|서스펜션|technology|技術",
        "프로모션":r"promotion|프로모션|할인", "액세서리":r"accessor|액세서리|用品"}
ATOM = {"a":"http://www.w3.org/2005/Atom", "m":"http://search.yahoo.com/mrss/", "yt":"http://www.youtube.com/xml/schemas/2015"}
SESSION = threading.local()
ROBOTS = {}
ROBOTS_LOCK = threading.Lock()
HOST_LOCKS = {}
LAST_REQUEST = {}


def stamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00","Z")


def read_json(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default


def save_json(path, content):
    path.parent.mkdir(exist_ok=True, parents=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(content, ensure_ascii=False, separators=(",",":"))+"\n", encoding="utf-8")
    temp.replace(path)


def web_url(url, base=""):
    if not url:
        return None
    try:
        parsed = urlsplit(urljoin(base, url or ""))
        if parsed.scheme not in ("https","http") or not parsed.hostname or parsed.username or parsed.password:
            return None
        return urlunsplit(("https",parsed.netloc,parsed.path or "/",parsed.query,""))
    except ValueError:
        return None


def identity(url):
    parsed = urlsplit(url)
    host = (parsed.hostname or "").removeprefix("www.")
    fields = [(k,v) for k,v in parse_qsl(parsed.query) if not k.startswith("utm_") and k not in TRACKING]
    if host == "press.ktm.com":
        fields = [(k,v) for k,v in fields if k == "id"]
        return urlunsplit(("https",host,"/news_detail.aspx",urlencode(fields),""))
    if host in ("ktm.co.kr","global.honda","global.yamaha-motor.com"):
        fields = []
    return urlunsplit(("https",host,parsed.path.rstrip("/") or "/",urlencode(sorted(fields)),""))


def session():
    if not hasattr(SESSION,"client"):
        SESSION.client = requests.Session()
        SESSION.client.headers["User-Agent"] = USER_AGENT
    return SESSION.client


def robots(url):
    parsed = urlsplit(url)
    root = f"https://{parsed.netloc}"
    with ROBOTS_LOCK:
        result = ROBOTS.get(root)
        host_lock = HOST_LOCKS.setdefault(root,threading.Lock())
    if result:
        return result
    with host_lock:
        if root in ROBOTS:
            return ROBOTS[root]
        parser = RobotFileParser()
        response = session().get(root+"/robots.txt", timeout=(6,9))
        if response.status_code in (404,410):
            parser.allow_all = True
        elif not response.ok:
            parser.disallow_all = True
        else:
            parser.parse(response.text.splitlines())
        ROBOTS[root] = parser
        return parser


def fetch(url):
    for _ in range(5):
        permission = robots(url)
        if not permission.can_fetch("NYUMOTOFeed",url):
            raise ValueError("robots.txt disallows this URL or was unavailable")
        host = "https://"+urlsplit(url).netloc
        with HOST_LOCKS[host]:
            delay = max(0.8, permission.crawl_delay("NYUMOTOFeed") or 0, permission.crawl_delay("*") or 0)
            time.sleep(max(0,delay-(time.monotonic()-LAST_REQUEST.get(host,0))))
            LAST_REQUEST[host] = time.monotonic()
            with session().get(url,timeout=(6,12),allow_redirects=False,stream=True) as response:
                if response.is_redirect:
                    url = web_url(response.headers["location"],url)
                    if not url:
                        raise ValueError("Invalid redirect")
                    continue
                response.raise_for_status()
                content = bytearray()
                for chunk in response.iter_content(65536):
                    content.extend(chunk)
                    if len(content)>12_000_000:
                        raise ValueError("Source document too large")
                return (bytes(content),response.url)
    raise ValueError("Too many redirects")


def clean(text):
    return re.sub(r"\s+"," ",text or "").strip()


def short(text, size=250):
    text = clean(text)
    if len(text) <= size:
        return text
    # Omit fragments of the next sentence when a complete excerpt is available.
    breaks = list(re.finditer(r"[。！？]|[.!?](?=\s)",text[:size]))
    if breaks and breaks[-1].end() > size//3:
        return text[:breaks[-1].end()]
    return text[:size].rsplit(" ",1)[0] if " " in text[:size] else text[:size]


def html_meta(page):
    metadata = {}
    for tag in page.select("meta[content]"):
        key = tag.get("property") or tag.get("name") or tag.get("itemprop")
        if key and key not in metadata:
            metadata[key] = clean(tag["content"])
    return metadata


def html_schema(page):
    def descend(value):
        if isinstance(value,list):
            for member in value:
                yield from descend(member)
        elif isinstance(value,dict):
            yield value
            yield from descend(value.get("@graph",[]))
    for script in page.select('script[type="application/ld+json"]'):
        try:
            obj = json.loads(script.string or script.get_text())
        except (TypeError,ValueError):
            continue
        for value in descend(obj):
            if re.search(r"Article|Posting|Product|News", str(value.get("@type")),re.I):
                return value
    return {}


def date_value(values, lang):
    for value in values:
        if not isinstance(value,str) or not value:
            continue
        value = clean(value)
        if re.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}.*(?:Z|[+-]\d{2}:\d{2})$",value):
            try:
                return datetime.fromisoformat(value).isoformat()
            except ValueError:
                continue
        match = re.search(r"\b(20\d{2})[./-]\s*(\d{1,2})[./-]\s*(\d{1,2})\b",value)
        if match:
            try:
                return datetime(*map(int,match.groups())).date().isoformat()
            except ValueError:
                continue
        if not re.search(r"20\d{2}",value):
            continue
        results = dateparser.parse(value,languages=list(dict.fromkeys([lang,"en"])),
                                   settings={"STRICT_PARSING":True})
        if results:
            return results.date().isoformat()
    return None


def base_row(src, url, kind, current):
    return {"url":url,"type":kind,"brand":src.get("brand"),"region":src["region"],
            "sourceType":src.get("type","official"),"source":src["name"],"sourceId":src["id"],
            "firstSeenAt":current}


def article(src,url,hint,listed_date,current,excerpt=""):
    raw, final = fetch(url)
    page = BeautifulSoup(raw,"html.parser")
    meta, data = html_meta(page), html_schema(page)
    canonical = page.select_one("link[rel=canonical]")
    canonical_url = web_url((canonical.get("href") if canonical else None) or final,final)
    if not canonical_url or urlsplit(canonical_url).hostname.removeprefix("www.") != urlsplit(final).hostname.removeprefix("www."):
        canonical_url = final
    # Some board templates declare the front page as canonical for every item.
    if not re.search(src["match"], canonical_url,re.I):
        canonical_url = url if re.search(src["match"],url,re.I) else final
    h1 = page.select_one("main h1, article h1, h1")
    name = clean(hint if excerpt and hint else data.get("headline") or
                 (h1.get_text(" ",strip=True) if h1 else "") or meta.get("og:title") or hint)
    if not name or len(name)<5 or name in {"Home","Ducati Korea","Yamaha Motor","KTM South Korea","두카티 코리아 공식 웹사이트 I Ducati Korea"}:
        return None
    desc = clean(excerpt or data.get("description") or meta.get("og:description") or meta.get("description"))
    if len(desc)<32 or re.search(r"Welcome to|공식 홈페이지입니다|公式サイト",desc):
        bodies = page.select(src.get("body","article p, .entry-content p, main p, #release-contents > div, [itemprop=articleBody] p, .view_cont p, .board-view p, .pp_releasebody p"))
        desc = next((p.get_text(" ",strip=True) for p in bodies
                     if len(clean(p.get_text(" ",strip=True)))>=45 and not re.search(r"cookie|쿠키|javascript",p.get_text(" ",strip=True),re.I)),desc)
    figure = data.get("image")
    if isinstance(figure,list):
        figure = figure[0] if figure else None
    if isinstance(figure,dict):
        figure = figure.get("url") or figure.get("contentUrl")
    image = web_url(meta.get("og:image") or meta.get("twitter:image") or figure,final)
    if image and re.search(r"(?:logo|default|placeholder|\\.svg(?:\\?|$))",image,re.I):
        image = None
    if not image:
        thumbnail = page.select_one("article figure img, main figure img, .entry-content img")
        if thumbnail:
            image = web_url(thumbnail.get("data-src") or thumbnail.get("src"),final)
    time_tag = page.select_one("article time[datetime], main time[datetime], time[datetime]")
    published = date_value([data.get("datePublished"),meta.get("article:published_time"),
                            meta.get("datePublished"),time_tag.get("datetime") if time_tag else None,
                            *listed_date],src["language"])
    title = re.sub(r"\s*(?:\||-)\s*(KTM South Korea|KTM Sportmotorcycle|Ducati Korea|Honda 企業情報サイト|ヤマハ発動機株式会社|한국이륜차신문)\s*$","",name)
    brand = src.get("brand") or next((label for label,pattern in BRANDS.items()
                                     if re.search(pattern,title+" "+desc,re.I)),None)
    if not brand and not src.get("sport"):
        return None
    row = base_row(src,canonical_url,"article",current)
    row.update(id=hashlib.sha256(identity(canonical_url).encode()).hexdigest()[:24], brand=brand,
               titleOriginal=short(title,270),summaryOriginal=short(desc) if desc != title else "",
               image=image,publishedAt=published)
    return row if classify(row, src) else None


def youtube_api(endpoint, return_page=False, **params):
    try:
        response = session().get("https://www.googleapis.com/youtube/v3/"+endpoint,
                                 params={**params,"key":os.environ["YOUTUBE_API_KEY"]},timeout=(6,15))
    except requests.RequestException:
        raise ValueError("YouTube Data API connection failed") from None
    if not response.ok:
        raise ValueError("YouTube Data API HTTP "+str(response.status_code))
    payload = response.json()
    return payload if return_page else payload.get("items",[])


def video_feed(src,current):
    selector = {"id":src["channel"]} if src.get("channel") else {"forHandle":src["handle"]}
    found = youtube_api("channels",part="contentDetails",**selector)
    if not found:
        return []
    channel = found[0]["id"]
    uploads = found[0]["contentDetails"]["relatedPlaylists"]["uploads"]
    rows = []
    entries = []
    cutoff = (datetime.now(timezone.utc)-timedelta(days=365)).isoformat()
    token = None
    for _ in range(src.get("pages",1)):
        payload = youtube_api("playlistItems",return_page=True,part="snippet,contentDetails",playlistId=uploads,maxResults=min(50,src.get("videoLimit",15)),**({"pageToken":token} if token else {}))
        batch = payload.get("items",[])
        entries.extend(batch)
        token = payload.get("nextPageToken")
        if not token or any((e.get("contentDetails",{}).get("videoPublishedAt") or "9999") < cutoff for e in batch):
            break
    for entry in entries:
        snippet = entry.get("snippet",{})
        details = entry.get("contentDetails",{})
        if (details.get("videoPublishedAt") or "") < cutoff:
            continue
        key = details.get("videoId")
        owner = snippet.get("videoOwnerChannelId")
        title = clean(snippet.get("title"))
        if not key or not re.fullmatch(r"[A-Za-z0-9_-]{11}",key) or owner!=channel or not title:
            continue
        if src.get("exclude") and re.search(src["exclude"],title,re.I):
            continue
        if src.get("includeVideo") and not re.search(src["includeVideo"],title,re.I):
            continue
        description = snippet.get("description","")
        author = snippet.get("videoOwnerChannelTitle")
        images = snippet.get("thumbnails",{})
        poster = next((images[label]["url"] for label in ("maxres","standard","high","medium","default") if label in images),None)
        vertical = bool(re.search(r"#shorts\b",title,re.I))
        url = "https://www.youtube.com/"+("shorts/"+key if vertical else "watch?v="+key)
        row = base_row(src,url,"video",current)
        row.update(id="yt-"+key,videoId=key,channelId=channel,source=author or src["name"],
                   titleOriginal=title,summaryOriginal=description,vertical=vertical,
                   publishedAt=details.get("videoPublishedAt"),
                   image=web_url(poster),apiCheckedAt=current,apiDerived=True)
        if classify(row, src):
            rows.append(row)
    return rows


def import_articles(src,current,existing):
    listings = [src["url"].format(year=datetime.now(timezone.utc).year)]
    if "{year}" in src["url"] and datetime.now(timezone.utc).month==1:
        listings.append(src["url"].format(year=datetime.now(timezone.utc).year-1))
    candidates = {}
    if src.get("feed"):
        try:
            raw,final = fetch(src["feed"])
            entries = ET.fromstring(raw)
            for node in [*entries.findall("a:entry",ATOM),*entries.findall("./channel/item")]:
                headline = node.findtext("a:title",namespaces=ATOM) or node.findtext("title") or ""
                atom_link = node.find("a:link[@rel='alternate']",ATOM)
                link = web_url(atom_link.get("href") if atom_link is not None else node.findtext("link"),final)
                pub = node.findtext("a:published",namespaces=ATOM) or node.findtext("pubDate") or ""
                if not link or not re.search(src["match"],link,re.I):
                    continue
                if src.get("feedLanguage") and language(headline,src["language"])!=src["language"]:
                    continue
                description = node.findtext("description") or node.findtext("a:summary",namespaces=ATOM) or ""
                excerpt = BeautifulSoup(description,"html.parser").get_text(" ",strip=True)
                candidates[identity(link)]=(link,headline,[pub],short(excerpt))
                if len(candidates)>=src.get("limit",6):
                    break
            if candidates:
                listings=[]
        except (ValueError, ET.ParseError, requests.RequestException) as error:
            print(src["id"], "RSS unavailable; trying official listing:", str(error)[:120], flush=True)
    for listing in listings:
        raw,final = fetch(listing)
        page = BeautifulSoup(raw,"html.parser")
        for anchor in page.select(src.get("selector","a[href]")):
            link = web_url(anchor.get("href") or anchor.get("data-url") or anchor.get("data-href"),final)
            if not link or not re.search(src["match"],link,re.I):
                continue
            if urlsplit(link).hostname.removeprefix("www.") != urlsplit(final).hostname.removeprefix("www."):
                continue
            text = clean(anchor.get_text(" ",strip=True) or anchor.get("aria-label") or anchor.get("title"))
            if src.get("include") and not re.search(src["include"],text,re.I):
                continue
            if src.get("exclude") and re.search(src["exclude"],text,re.I):
                continue
            date_hint = re.findall(r"\b20\d{2}[./-]\s*\d{1,2}[./-]\s*\d{1,2}\b|\b\d{2}\.\d{2}\.20\d{2}\b|20\d{2}年\d{1,2}月\d{1,2}日|\b[A-Z][a-z]{2,8} \d{1,2},\s*20\d{2}",text)
            near = anchor.parent.parent if anchor.parent else None
            if near:
                markers = near.select("time, .date, .news-date, .news_date, .pp_date_month, .pp_date_day")
                date_hint.extend(clean(node.get("datetime") or node.get_text(" ",strip=True)) for node in markers[:3])
            key = identity(link)
            if key not in candidates or (text and not candidates[key][1]):
                candidates[key]=(link,text,date_hint,"")
    rows, failures = [], []
    for url,hint,dates,excerpt in list(candidates.values())[:src.get("limit",6)]:
        try:
            early = existing.get(hashlib.sha256(identity(url).encode()).hexdigest()[:24])
            # Recheck article text at most every two days. This also detects edits.
            if early and early.get("checkedAt","") > (datetime.now(timezone.utc)-timedelta(days=2)).isoformat(timespec="seconds"):
                rows.append(early)
                continue
            row = article(src,url,hint,dates,current,excerpt)
            if row:
                row["checkedAt"]=current
                rows.append(row)
        except (ValueError,requests.RequestException) as error:
            failures.append(type(error).__name__+": "+str(error)[:120])
    if not rows and failures:
        raise ValueError(failures[0])
    return rows


def google_news(src,current,existing):
    # RSS provides headline, publisher, timestamp and Google News redirect.
    # Do not scrape the search UI, decode opaque tokens or invent summaries.
    raw,final = fetch(src["url"])
    root = ET.fromstring(raw)
    rows = []
    for node in root.findall("./channel/item"):
        publisher = node.find("source")
        name = clean(publisher.text if publisher is not None else "")
        title = clean(node.findtext("title"))
        if name and title.endswith(" - "+name):
            title = title[:-len(name)-3].strip()
        link = web_url(node.findtext("link"),final)
        if not title or not name or not link or urlsplit(link).hostname!="news.google.com":
            continue
        published = date_value([node.findtext("pubDate") or ""],src["language"])
        if not published:
            continue
        row = base_row(src,link,"article",current)
        # The RSS edition is not proof of the publisher's country. Use
        # explicit Korean publisher domains when available; otherwise retain
        # the edition as a discovery label, not a verified nationality.
        publisher_url = web_url(publisher.get("url") if publisher is not None else "")
        host = urlsplit(publisher_url or "").hostname or ""
        if host.endswith(".kr"):
            row["region"]="kr"
        row.update(id=hashlib.sha256(identity(link).encode()).hexdigest()[:24],
                   source=name,titleOriginal=short(title,270),summaryOriginal="",
                   publishedAt=published,image=None,newsSearch=True,
                   publisherUrl=publisher_url,checkedAt=current)
        if classify(row,src):
            rows.append(row)
        if len(rows)>=src.get("limit",15):
            break
    return rows


def collect_source(src,current,existing):
    try:
        if src.get("status") == "pending":
            return [],"pending"
        is_video = src.get("channel") or src.get("handle")
        if is_video and not os.environ.get("YOUTUBE_API_KEY"):
            return [],"key_required"
        entries = (video_feed(src,current) if is_video
                   else google_news(src,current,existing) if src.get("newsSearch")
                   else import_articles(src,current,existing))
        print(src["id"],len(entries),flush=True)
        return entries,"ok" if entries else "empty"
    except Exception as error:
        print(src["id"],type(error).__name__,str(error)[:240],flush=True)
        return [],"error"


def youtube_stats(items,key,current):
    videos = sorted((row for row in items.values() if row.get("videoId")),
                    key=lambda row:row.get("publishedAt") or row["firstSeenAt"],reverse=True)[:1800]
    for offset in range(0,len(videos),50):
        batch = videos[offset:offset+50]
        try:
            result = session().get("https://www.googleapis.com/youtube/v3/videos",params={
                "part":"snippet,contentDetails,statistics","id":",".join(row["videoId"] for row in batch),
                "key":key},timeout=(6,15))
            if not result.ok:
                print("YouTube Data API HTTP",result.status_code,flush=True)
                continue
            api = {row["id"]:row for row in result.json().get("items",[])}
        except (ValueError,requests.RequestException):
            print("YouTube Data API request failed",flush=True)
            continue
        for row in batch:
            item = api.get(row["videoId"])
            if not item or item.get("snippet",{}).get("channelId") != row.get("channelId"):
                continue
            row["apiCheckedAt"] = current
            thumb = item.get("snippet",{}).get("thumbnails",{})
            for label in ("maxres","standard","high","medium","default"):
                if label in thumb and web_url(thumb[label].get("url")):
                    row["image"] = web_url(thumb[label]["url"])
                    break
            values = item.get("statistics",{})
            for field in ("viewCount","likeCount"):
                if not str(values.get(field,"")).isdecimal():
                    continue
                value = int(values[field])
                if field == "viewCount" and row.get("views") != value:
                    if "views" in row:
                        row["previousViews"] = row["views"]
                    row["views"] = value
                if field == "likeCount":
                    row["likes"] = value
            duration = item.get("contentDetails",{}).get("duration","")
            parts = re.fullmatch(r"P(?:(\d+)D)?T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?",duration)
            if parts:
                row["duration"] = sum(int(value or 0)*seconds for value,seconds in zip(parts.groups(),(86400,3600,60,1)))


def title_input(row):
    raw = row["titleOriginal"]
    return clean(re.sub(r"(?:^|\s)#[\w-]+","",raw)).strip(" |–—-") or raw


def summary_input(row):
    if row.get("type") == "video":
        return short(video_description(row.get("summaryOriginal")),280)
    raw = re.sub(r"https?://\S+|(?:^|\s)#[\w-]+"," ",row.get("summaryOriginal") or "")
    return short(raw,280)


def apply_translation(rows,current,budget,reviewed):
    translator = LocalTranslator()
    for row in rows:
        row["tags"] = [label for label,pattern in TAGS.items() if re.search(pattern,row["titleOriginal"],re.I)]
        apply_editorial(row)
        # Retry old machine output with the updated glossary once, without
        # dropping a usable translation solely because it predates this release.
        if row.get("language")!="ko" and row.get("translationMethod")=="argos" and row.get("translationRevision")!="moto-2" and budget>0 and row.get("sport"):
            row.pop("titleKo",None)
            row.pop("summaryKo",None)
            row["translationStatus"]="pending"
        summary = summary_input(row)
        fields = [("titleKo",title_input(row)),("summaryKo",summary)]
        missing = [(key,text) for key,text in fields if text and not (row.get(key) or "").strip()]
        if not missing and row.get("translationStatus") in ("translated","original"):
            continue
        source = row["language"]
        locked = reviewed.get(row["id"],{})
        if (locked.get("titleOriginal") != row["titleOriginal"] or
                locked.get("summaryOriginal","") != row.get("summaryOriginal","")):
            locked = {}
        needs_model = source != "ko" and any(not locked.get(key) for key,_ in missing)
        if needs_model and budget <= 0:
            row["translationStatus"] = "pending"
            continue
        if needs_model:
            budget -= 1
        failed = False
        for key,text in missing:
            try:
                translated = locked.get(key) or translator.translate(text,source)
                if not translated or not translated.strip():
                    raise ValueError("Empty translation")
                if source != "ko" and not locked.get(key) and poor_korean(translated):
                    raise ValueError("Korean translation quality check failed")
                row[key] = translated
            except Exception as error:
                failed = True
                print("translate",row["id"],key,source,type(error).__name__,str(error)[:130],flush=True)
        if failed:
            row["translationStatus"] = "failed"
            continue
        row["translationStatus"] = "original" if source=="ko" else "translated"
        if missing or not row.get("translatedAt"):
            row["translationMethod"] = "original" if source=="ko" else "reviewed" if not needs_model else "argos"
            row["translatedAt"] = current
            row["translationRevision"] = "moto-2"


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("--full",action="store_true",help="Include lower-frequency sources")
    cli.add_argument("--stats",action="store_true")
    cli.add_argument("--translate-budget",type=int,default=48)
    args = cli.parse_args()
    now = stamp()
    old = read_json(FILE,{"items":[],"sources":[]})
    source_list = read_json(ROOT/"sources.json",[])
    active = [{**src,"pages":src.get("pages",1) if args.full else 1} for src in source_list if args.full or (src.get("type")!="media" and not src.get("slow"))]
    status = {item["id"]:item for item in old["sources"]}
    rows = {item["id"]:item.copy() for item in old["items"] if classify(item)}
    source_by_id = {item["id"]:item for item in source_list}
    for seed in read_json(ROOT/"seed-videos.json",[]):
        video_id = seed["videoId"]
        key = "yt-"+video_id
        if key in rows:
            continue
        source = source_by_id.get(seed["sourceId"])
        if not source:
            continue
        link = "https://www.youtube.com/"+("shorts/"+video_id if seed.get("vertical") else "watch?v="+video_id)
        row = base_row(source,link,"video",now)
        row.update(seed,id=key,channelId=source["channel"],language=source["language"],
                   image="https://i.ytimg.com/vi/"+video_id+"/hqdefault.jpg")
        rows[key] = row
    prior = dict(rows)
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool:
        tasks = [pool.submit(collect_source,src,now,prior) for src in active]
        for src, task in zip(active,tasks):
            entries, state = task.result()
            status[src["id"]] = {"id":src["id"],"name":src["name"],"status":state,"count":len(entries)}
            for row in entries:
                stored = rows.get(row["id"],{})
                merged = {**stored,**row}
                for key in ("image","publishedAt"):
                    if not row.get(key) and stored.get(key):
                        merged[key] = stored[key]
                merged["firstSeenAt"] = stored.get("firstSeenAt",row["firstSeenAt"])
                if row.get("views") is not None and stored.get("views") is not None and row["views"] != stored["views"]:
                    merged["previousViews"] = stored["views"]
                source_language = language(row["titleOriginal"]+" "+row.get("summaryOriginal",""),src["language"])
                merged["language"] = source_language
                title_changed = stored.get("titleOriginal") != row["titleOriginal"]
                summary_changed = stored.get("summaryOriginal") != row["summaryOriginal"]
                language_changed = source_language != stored.get("language")
                if title_changed or language_changed:
                    merged.pop("titleKo",None)
                if summary_changed or language_changed:
                    merged.pop("summaryKo",None)
                if title_changed or summary_changed or language_changed:
                    merged.update(translationStatus="pending")
                    merged.pop("translatedAt",None)
                    merged.pop("translationMethod",None)
                if classify(merged, src):
                    rows[row["id"]] = merged

    key = os.environ.get("YOUTUBE_API_KEY")
    if key and args.stats:
        youtube_stats(rows,key,now)
    expiry = (datetime.now(timezone.utc)-timedelta(days=29)).isoformat(timespec="seconds")
    for key,row in list(rows.items()):
        if row.get("apiCheckedAt","") and row["apiCheckedAt"] < expiry:
            if row.get("apiDerived"):
                del rows[key]
                continue
            for field in ("views","previousViews","likes","duration","apiCheckedAt"):
                row.pop(field,None)
    ordered = sorted(rows.values(),key=lambda row:row.get("publishedAt") or row["firstSeenAt"],reverse=True)
    cutoff = (datetime.now(timezone.utc)-timedelta(days=365)).isoformat()
    ordered = [r for r in ordered if r["type"]!="video" or (r.get("publishedAt") or r["firstSeenAt"]) >= cutoff]
    # Reserve space for brand content; do not let race uploads crowd it out.
    race = [r for r in ordered if r.get("sport") and r["type"]=="video"][:1200]
    other = [r for r in ordered if not (r.get("sport") and r["type"]=="video")][:600]
    ordered = sorted(race+other,key=lambda r:r.get("publishedAt") or r["firstSeenAt"],reverse=True)
    translation_order = sorted(ordered,key=lambda r:(not bool(r.get("sport")), bool(r.get("titleKo")), r["sourceType"]!="official"))
    apply_translation(translation_order,now,args.translate_budget,read_json(ROOT/"reviewed-translations.json",{}))

    def public(row):
        return {k:v for k,v in row.items() if k not in {"checkedAt","apiCheckedAt"}}
    old_public=[public(row) for row in old["items"]]
    changed = [public(row) for row in ordered]!=old_public
    # Store crawl checkpoints only when publishing useful changes to avoid
    # rebuilding Pages every time a source has no new editorial material.
    sources = [status[src["id"]] for src in source_list if src["id"] in status]
    if changed or sources!=old["sources"] or not FILE.exists():
        save_json(FILE,{"schema":1,"updatedAt":now if changed else old.get("updatedAt"),
                       "items":ordered,"sources":sources})
    print("Published rows:",len(ordered),"content changed:",changed,flush=True)


if __name__ == "__main__":
    main()
