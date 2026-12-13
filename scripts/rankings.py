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



def race_results(url, sport, year, label=""):
    response=requests.get(url,timeout=(5,10),headers={"User-Agent":"NYUMOTOFeed/1.0"})
    response.raise_for_status()
    soup=BeautifulSoup(response.text,"html.parser")
    page=soup.get_text(" ",strip=True)
    from urllib.parse import urlsplit,parse_qs
    parts=urlsplit(url)
    if sport=="motogp":
        if not re.search(r"MotoGP[™\s]*\s*RAC\s+Classification\s+"+str(year),page,re.I):
            raise ValueError("Not the requested MotoGP race classification")
    elif not re.search(r"\b"+str(year)+r"\s+Championship\b",page,re.I):
        raise ValueError("HEWC season not confirmed")
    if sport=="hewc":
        slug=parse_qs(parts.query).get("list",[""])[0]
        events={"alestrem":(1,"24MX Alestrem Hard Enduro"),"lagares":(2,"Extreme XL Lagares"),"silver-kings":(3,"Silver Kings Hard Enduro"),"forza-orza":(4,"Forza Orza"),"abestone":(5,"Abestone Hard Enduro"),"roof-of-africa":(6,"Roof of Africa"),"sea-to-sky":(7,"Sea To Sky"),"hixpania":(8,"24MX Hixpania Hard Enduro")}
        event=next((k for k in events if slug.startswith(k+"-")),None)
        if not event: raise ValueError("Unidentified HEWC event")
        round_no,event_name=events[event] if year==2026 else (0,events[event][1])
        session=slug[len(event)+1:].replace("-"," ").title()
        if not session: raise ValueError("Unidentified session")
        title=event_name+" · "+session
    else:
        round_no=0
        title=next((x.get_text(" ",strip=True) for x in soup.select("h1,h2") if "grand prix" in x.get_text(" ",strip=True).lower()),label)
        if not title: raise ValueError("Unidentified GP")
        title+=" · 본선"
    for table in soup.select("table"):
        for tr in table.select("tr"):
            cols=[c.get_text(" ",strip=True).lower().rstrip(".") for c in tr.find_all("th",recursive=False)]
            def col(*names): return next((i for i,v in enumerate(cols) if v in names),None)
            ri=col("rider","name"); pi=col("pos","position","rank"); bi=col("bike","motorcycle","manufacturer","make")
            ti=col("time/gap","race time","total time","time"); gi=col("gap"); si=col("points","pts")
            if ri is not None and pi is not None and ti is not None and bi is not None: break
        else: continue
        rows=[]
        for tr in table.select("tr"):
            cells=[c.get_text(" ",strip=True) for c in tr.find_all("td",recursive=False)]
            def val(i): return cells[i] if i is not None and i<len(cells) else ""
            rank=val(pi).strip(".")
            if not rank.isdigit() or not val(ri): continue
            rider=re.sub(r"^\s*\d+\s*[-–.]?\s*","",val(ri)).strip()
            rows.append({"rank":int(rank),"rider":rider,"bike":val(bi),"points":val(si) or None,"time":val(ti),"gap":val(gi)})
        if len(rows)>=3 and rows[0]["rank"]==1 and len({r["rank"] for r in rows})==len(rows):
            date_match=re.search(r"(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{1,2}),\s*"+str(year),page,re.I) if sport=="motogp" else None
            date=datetime.strptime(date_match.group(0),"%B %d, %Y").date().isoformat() if date_match else ""
            return {"id":url,"source":url,"season":year,"name":title,"round":round_no,"date":date,"verifiedRace":True,"updatedAt":datetime.now(timezone.utc).isoformat(),"rows":rows}
    raise ValueError("Official race table not found")

def collect_race_results(data,year):
    from concurrent.futures import ThreadPoolExecutor
    from urllib.parse import urljoin,urlsplit
    # Only published classification pages, not practice, tests or future events.
    gp="https://stats.motogp.com/en/gp-results"
    he="https://fim-hardenduro.com/results"
    jobs=[]
    if year==2026:
        jobs += [("motogp",f"{gp}/2026/{code}/MotoGP/RAC/Classification",2026,label)
                 for code,label in [("VAL","Valencia"),("POR","Portugal"),("ARA","Aragon"),("AUT","Austria"),("GER","Germany"),("NED","Netherlands")]]
        jobs += [("hewc",he+"?list="+slug,2026,label) for slug,label in [
            ("alestrem-main","Alestrem · Main"),("lagares-main","Lagares · Main"),
            ("abestone-main","Abestone · Main"),("forza-orza-main-gold","Forza Orza · Gold Main"),("silver-kings-prologue","Silver Kings"),("lagares-prologue","Lagares"),("alestrem-prologue","Alestrem"),("abestone-sprint","Abestone"),("forza-orza-sprint-gold","Forza Orza")]]
    # Discover linked official completed result pages for subsequent rounds.
    for sport,root in (("motogp",gp),("hewc",he)):
        try:
            response=requests.get(root,timeout=(5,10))
            response.raise_for_status()
            soup=BeautifulSoup(response.text,"html.parser")
            for a in soup.select("a[href]"):
                url=urljoin(root,a["href"]); parts=urlsplit(url)
                if sport=="motogp":
                    if parts.hostname!="stats.motogp.com" or not re.fullmatch(r"/en/gp-results/"+str(year)+r"/[^/]+/MotoGP/RAC/Classification/?",parts.path): continue
                else:
                    if parts.hostname!="fim-hardenduro.com" or parts.path.rstrip("/")!="/results" or not re.fullmatch(r"list=[a-zA-Z0-9_-]+",parts.query): continue
                    if not re.search(r"main|mountain|final|overall|prologue|sprint|time-trial",parts.query,re.I): continue
                jobs.append((sport,url,year,""))
        except requests.RequestException: pass
    unique={j[1]:j for j in reversed(jobs)}
    previous=data.get("raceResults",{})
    def fetch(job):
        sport,url,season,label=job
        try: return sport,race_results(url,sport,season,label)
        except Exception as e:
            print("Race result unavailable",sport,url,type(e).__name__,flush=True)
            return sport,None
    with ThreadPoolExecutor(max_workers=5) as pool:
        results=list(pool.map(fetch,list(unique.values())[:48]))
    for sport in ("motogp","hewc"):
        old={r["id"]:r for r in previous.get(sport,[]) if r.get("verifiedRace")}
        for kind,record in results:
            if kind==sport and record: old[record["id"]]=record
        previous[sport]=sorted(old.values(),key=lambda r:(r["season"],r.get("date",""),r.get("round",0),int("main" in r["name"].lower() or "overall" in r["name"].lower())),reverse=True)
        print("Race results",sport,len(old),flush=True)
    data["raceResults"]=previous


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
    collect_race_results(data,year)
    OUT.write_text(json.dumps(data,ensure_ascii=False),encoding="utf-8")

if __name__=="__main__":
    main()
