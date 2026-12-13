"""Read public official standings, never substitute guessed results."""
import json
import re
from datetime import datetime, timezone
from pathlib import Path
import requests
from bs4 import BeautifulSoup

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"site/data/rankings.json"
BASE="https://stats.motogp.com/en/world-standing"

def get_table(url, kind):
    r=requests.get(url,timeout=(5,15),headers={"User-Agent":"NYUMOTOFeed/1.0"})
    r.raise_for_status()
    soup=BeautifulSoup(r.text,"html.parser")
    for table in soup.select("table"):
        headers=[x.get_text(" ",strip=True).lower() for x in table.select("tr th")]
        if kind=="riders" and not all(any(t in h for h in headers) for t in ("rider","bike","points")):
            continue
        if kind=="constructors" and not (any("points" in h for h in headers) and any("constructor" in h or "bike" in h for h in headers)):
            continue
        rows=[]
        for tr in table.select("tr"):
            cells=[c.get_text(" ",strip=True) for c in tr.select("td")]
            if not cells or not cells[0].strip(".").isdigit():
                continue
            if kind=="riders" and len(cells)>=6:
                rider=re.sub(r"^\d+\s+","",cells[1]).strip()
                if rider and cells[4]:
                    rows.append({"rank":int(cells[0].strip(".")),"rider":rider,"bike":cells[4],"points":cells[5]})
            elif kind=="constructors" and len(cells)>=3:
                rows.append({"rank":int(cells[0].strip(".")),"bike":cells[1],"points":cells[2]})
        if rows and rows[0]["rank"]==1:
            return rows
    raise ValueError("Official standings table not found")


HEWC_URL = "https://fim-hardenduro.com/standings"
def hewc_standings():
    response=requests.get(HEWC_URL,params={"_":int(datetime.now(timezone.utc).timestamp())},timeout=(5,15),headers={"User-Agent":"NYUMOTOFeed/1.0","Cache-Control":"no-cache"})
    response.raise_for_status()
    soup=BeautifulSoup(response.text,"html.parser")
    heading=soup.find("h1")
    context=" ".join(x.get_text(" ",strip=True) for x in soup.select("h1,h2")[:5])
    season=re.search(r"\b(20\d{2})\s+Championship\b",soup.get_text(" ",strip=True),re.I)
    if not season:
        raise ValueError("HEWC season not explicit")
    for table in soup.select("table"):
        header=table.find("tr")
        fields=[x.get_text(" ",strip=True).lower() for x in header.select("th")] if header else []
        if not all(x in fields for x in ("pos","rider","total")):
            continue
        pi,ri,ti=(fields.index(x) for x in ("pos","rider","total"))
        ni=fields.index("#") if "#" in fields else None
        rows=[]
        for tr in table.select("tr"):
            cells=[x.get_text(" ",strip=True) for x in tr.select("td")]
            if len(cells)<=max(pi,ri,ti) or not cells[pi].isdigit() or not cells[ti].isdigit():
                continue
            rows.append({"rank":int(cells[pi]),"rider":cells[ri],"points":int(cells[ti]),"number":cells[ni] if ni is not None and ni<len(cells) else "", "bike":""})
        if len(rows)>=5 and rows[0]["rank"]==1 and all(r["rank"]==i for i,r in enumerate(rows,1)):
            break
    else:
        raise ValueError("HEWC standings table not found")
    page_text=soup.get_text(" ",strip=True)
    final=bool(re.search(r"final\s+\d{4}\s+standings|final standings",page_text,re.I))
    # Reject known incomplete 2026 snapshots when explicitly labelled final.
    if int(season.group(1))==2026 and final and rows[0]["points"]<223:
        raise ValueError("Incomplete 2026 final standings snapshot")
    # Match names independent of comma order and punctuation, including bib prefixes.
    import unicodedata
    def name_key(value):
        value=re.sub(r"^\s*\d+\s*[-–.]?\s*","",value)
        value=unicodedata.normalize("NFKD",value.casefold())
        return " ".join(sorted(re.findall(r"[a-z]+",value)))
    bikes={}
    sources=["https://fim-hardenduro.com/results?list=abestone-main",
             "https://fim-hardenduro.com/results?list=abestone-sprint",
             "https://fim-hardenduro.com/results?list=lagares-main"]
    # These explicitly identified historical result lists are only used for 2026.
    if int(season.group(1))==2026:
        for url in sources:
            try:
                result=requests.get(url,timeout=(5,10),headers={"User-Agent":"NYUMOTOFeed/1.0","Cache-Control":"no-cache"})
                result.raise_for_status()
                rs=BeautifulSoup(result.text,"html.parser")
                if not re.search(r"\b2026\s+Championship\b",rs.get_text(" ",strip=True),re.I):
                    continue
                for table in rs.select("table"):
                    for th in table.select("tr"):
                        cols=[x.get_text(" ",strip=True).lower() for x in th.find_all("th",recursive=False)]
                        ri=next((i for i,x in enumerate(cols) if x in ("rider","name","driver","competitor")),None)
                        bi=next((i for i,x in enumerate(cols) if x in ("bike","motorcycle","machine","manufacturer","make","brand")),None)
                        if ri is not None and bi is not None: break
                    else: continue
                    for tr in table.select("tr"):
                        cells=[x.get_text(" ",strip=True) for x in tr.find_all("td",recursive=False)]
                        if len(cells)>max(ri,bi) and cells[bi] and cells[ri] and cells[bi] not in ("—","-"):
                            key=name_key(cells[ri])
                            if key: bikes.setdefault(key,{}).setdefault(cells[bi],url)
            except (requests.RequestException,ValueError):
                continue
        for row in rows:
            values=bikes.get(name_key(row["rider"]),{})
            if len(values)==1:
                row["bike"],row["bikeSource"]=next(iter(values.items()))
    return {"source":HEWC_URL,"season":int(season.group(1)),"final":final,
            "updatedAt":datetime.now(timezone.utc).isoformat(),"rows":rows}


def main():
    data=json.loads(OUT.read_text()) if OUT.exists() else {}
    year=datetime.now(timezone.utc).year
    for kind,suffix in (("riders","RidersChampionship"),("constructors","ConstructorsChampionship")):
        url=f"{BASE}/{year}/MotoGP/{suffix}"
        try:
            rows=get_table(url,kind)
            data[kind]={"source":url,"season":year,"updatedAt":datetime.now(timezone.utc).isoformat(),"rows":rows}
            print("MotoGP standings",kind,len(rows),flush=True)
        except Exception as e:
            print("MotoGP standings unavailable",kind,type(e).__name__,flush=True)
    try:
        hewc=hewc_standings()
        previous=data.get("hewc",{})
        if previous.get("season",0)>hewc["season"] or (previous.get("season")==hewc["season"] and previous.get("final") and not hewc["final"]):
            raise ValueError("Refusing older non-final standings")
        if previous.get("season")==hewc["season"] and previous.get("rows") and max(r["points"] for r in previous["rows"])>max(r["points"] for r in hewc["rows"]):
            raise ValueError("Older HEWC points snapshot")
        if previous.get("season")==hewc["season"]:
            old={r["rider"]:r for r in previous.get("rows",[])}
            for row in hewc["rows"]:
                prior=old.get(row["rider"],{})
                if not row["bike"] and prior.get("bike"):
                    row["bike"]=prior["bike"]
        data["hewc"]=hewc
        print("HEWC standings",len(hewc["rows"]),flush=True)
    except Exception as e:
        print("HEWC standings unavailable",type(e).__name__,str(e)[:120],flush=True)
    OUT.write_text(json.dumps(data,ensure_ascii=False),encoding="utf-8")

if __name__=="__main__":
    main()
