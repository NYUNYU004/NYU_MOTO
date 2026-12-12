"""Conservative Korean editorial checks and verified official-release translations."""
import json
import re
import sys
from pathlib import Path
from datetime import datetime, timezone
from urllib.parse import urlsplit

# Reviewed against the English and Italian official Ducati Media House releases.
# Match a stable article slug or distinctive title tokens, not a general topic.
REVIEWS = [
    ("ducati-milwaukee-worldsbk-2027-2028",
     ("milwaukee", "arub", "2027", "2028", "worldsbk"),
     "밀워키, 두카티 레이싱팀의 2027·2028 WorldSBK 공식 파트너로 합류",
     "Aruba.it Racing – Ducati 팀이 2027년과 2028년 세계 슈퍼바이크 챔피언십 시즌을 함께할 새 공식 파트너로 밀워키를 발표했다."),
    ("ducati-offroad-support-2027",
     ("desmo", "eds", "sm", "racing-support"),
     "두카티, Desmo MX·EDS·SM 라이더 대상 오프로드 레이싱 지원 발표",
     "두카티가 2027년 대회 참가 라이더와 팀을 대상으로 바이크, 순정 부품, 의류 및 Ducati Performance 용품을 지원하는 프로그램을 공개했다."),
    ("ducati-valencia-final-test-2026",
     ("valencia", "lecuona", "morbidelli", "2026"),
     "두카티, 발렌시아서 2026년 마지막 테스트 마무리… 레쿠오나 2위·모르비델리 4위",
     "두카티 레이싱팀이 리카르도 토르모 서킷에서 이틀간 테스트를 진행하며 2026년 시즌을 마무리했다. 모르비델리는 Panigale V4 R에 처음 올랐다."),
    ("ducati-xdiavel-boateng-2026",
     ("ozwald", "boateng", "xdiavel"),
     "두카티·오즈왈드 보텡 협업, 단 한 대뿐인 XDiavel V4 공개",
     "두카티가 영국 패션 디자이너 오즈왈드 보텡과 협업한 특별한 XDiavel V4를 런던에서 공개했다."),
    ("ducati-febvre-surgery-2026",
     ("romain", "febvre"),
     "두카티 라이더 로맹 페브르, 왼쪽 견갑골 수술 성공",
     "스페인에서 훈련 중 부상을 당한 로맹 페브르가 볼로냐에서 왼쪽 견갑골 골절 수술을 성공적으로 받았다."),
]
FOREIGN_GRAMMAR = re.compile(
    r"\b(?:the\s+(?:20\d\d|new|team|season|world|first|riders?|official|final)|"
    r"and\s+(?:20\d\d|the|a|new|official)|of\s+the|for\s+the|"
    r"with\s+the|in\s+the|is\s+(?:the|a|an)|"
    r"per\s+le|del\s+team|della\s+|delle\s+|e\s+20\d\d|"
    r"für\s+die|mit\s+dem|und\s+die|der\s+neue)\b", re.I)
REPEATED = re.compile(r"(?i)(?<!\w)([가-힣]{2,}|[a-z]{3,})(?:\s+\1){2,}(?!\w)")
HANGUL = re.compile(r"[가-힣]")
JAPANESE = re.compile(r"[\u3040-\u30ff]")

def poor_korean(text):
    """Reject obvious untranslated grammar/repetition, not brand names or acronyms."""
    return bool(text and (FOREIGN_GRAMMAR.search(text) or REPEATED.search(text)
                          or JAPANESE.search(text) or not HANGUL.search(text)))

def reviewed_release(row):
    if row.get("brand") != "DUCATI" or row.get("type") != "article":
        return None
    u = urlsplit(row.get("url", ""))
    if u.hostname != "mediahouse.ducati.com":
        return None
    original = (row.get("titleOriginal", "") or "").lower()
    slug = u.path.lower()
    # These corrections are for the December 2026 releases, never a later event.
    date = row.get("publishedAt") or row.get("firstSeenAt") or ""
    if not date.startswith("2026-12"):
        return None
    for key, terms, title, summary in REVIEWS:
        if key == "ducati-febvre-surgery-2026" and not any(
            t in slug or t in original for t in ("surgery", "chirurgic", "chirurgico")
        ):
            continue
        if all(t in slug or t.replace("-", " ") in original for t in terms):
            return key, title, summary
    return None

def apply_editorial(row):
    review = reviewed_release(row)
    if review:
        key, title, summary = review
        if (row.get("storyKey"), row.get("titleKo"), row.get("summaryKo"), row.get("translationStatus")) != (key, title, summary, "translated"):
            row.update(storyKey=key, titleKo=title, summaryKo=summary,
                       translationStatus="translated", translationMethod="reviewed",
                       translatedAt=datetime.now(timezone.utc).isoformat(timespec="seconds"))
        return
    if row.get("language") == "ko" or row.get("translationMethod") == "reviewed":
        return
    invalid = [field for field in ("titleKo", "summaryKo")
               if row.get(field) and poor_korean(row[field])]
    if invalid:
        for field in invalid:
            row.pop(field, None)
        row["translationStatus"] = "pending"
        row.pop("translationMethod", None)

def review_file(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    before = json.dumps(data, ensure_ascii=False, sort_keys=True)
    for row in data["items"]:
        apply_editorial(row)
    if before != json.dumps(data, ensure_ascii=False, sort_keys=True):
        data["updatedAt"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

def self_test():
    assert poor_korean("Ducati는 the 2027 and 2028 시즌 공식 파트너입니다.")
    assert poor_korean("두카티 스포크 스포크 스포크 공개")
    assert not poor_korean("두카티, Panigale V4 R 공개")
    assert not poor_korean("BMW 모토라드, 2027년 라이더 장비 공개")
    row = {"brand":"DUCATI","type":"article","url":"https://mediahouse.ducati.com/milwaukee-joins-arubait-racing-ducati-as-official-partner-for-the-2027-and-2028-worldsbk-seasons/?lang=oci","publishedAt":"2026-12-11","language":"en","titleOriginal":"Milwaukee joins Aruba.it Racing – Ducati as Official Partner for the 2027 and 2028 WorldSBK seasons"}
    apply_editorial(row)
    assert row["storyKey"] == "ducati-milwaukee-worldsbk-2027-2028"
    snapshot = dict(row)
    apply_editorial(row)
    assert row == snapshot
    assert reviewed_release({**row,"publishedAt":"2028-12-11"}) is None
    print("Editorial checks passed.")

if __name__ == "__main__":
    self_test()
    if len(sys.argv) > 1:
        review_file(Path(sys.argv[1]))
