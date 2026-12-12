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
    OUT.write_text(json.dumps(data,ensure_ascii=False),encoding="utf-8")

if __name__=="__main__":
    main()
