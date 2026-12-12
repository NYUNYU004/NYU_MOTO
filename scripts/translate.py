"""Translate on the collector using Argos model packages and CPU inference."""
import os
import re
import shutil
import tempfile
import zipfile
from pathlib import Path

import ctranslate2
import langid
import requests
import sentencepiece
from editorial import poor_korean

MODELS = {
    "en-ko": "1_1",
    "ja-en": "1_1",
    "de-en": "1_3",
    "it-en": "1_0",
}
INDEX = "https://raw.githubusercontent.com/argosopentech/argospm-index/main/index.json"
ROOT = Path(os.environ.get("NYU_MODELS", ".model-cache"))
GLOSSARY = {
    "World Première": "세계 최초 공개", "World Premiere": "세계 최초 공개",
    "Test Ride": "시승", "Launch Event": "출시 행사",
    "Suspension": "서스펜션", "Torque": "토크", "Recall": "리콜",
    "Panigale V4": "Panigale V4", "Multistrada V4": "Multistrada V4",
    "R 1300 GS": "R 1300 GS", "Super Duke R EVO": "Super Duke R EVO",
    "Monster Dark": "Monster Dark", "Desmo450 MX Factory": "Desmo450 MX Factory",
    "Desmo450 MX": "Desmo450 MX", "JOG125": "JOG125", "MT-09": "MT-09",
    "Honda SENSING RIDE": "Honda SENSING RIDE",
    "Enduro": "엔듀로", "Motocross": "모토크로스",
    "Behind the Scenes": "비하인드 스토리",
    "Mr. Accidental Expert": "Mr. Accidental Expert",
}
GLOSSARY.update({
  "Red Bull Romaniacs": "Red Bull Romaniacs",
  "Romaniacs": "Romaniacs",
  "Red Bull Erzbergrodeo": "Red Bull Erzbergrodeo",
  "Erzbergrodeo": "Erzbergrodeo",
  "FIM Hard Enduro World Championship": "FIM 하드 엔듀로 월드 챔피언십",
  "Hard Enduro World Championship": "하드 엔듀로 월드 챔피언십",
  "Hard Enduro": "하드 엔듀로",
  "Red Bull": "Red Bull",
  "MotoGP": "MotoGP",
  "Moto2": "Moto2",
  "Moto3": "Moto3",
  "WorldSBK": "WorldSBK",
  "HEWC": "HEWC",
  "ADV ULTIMATE": "ADV ULTIMATE",
  "ADV WILD": "ADV WILD",
  "ADV": "ADV",
  "Santiago Freinademetz": "Santiago Freinademetz",
  "Martin Freinademetz": "Martin Freinademetz",
  "Manuel Lettenbichler": "Manuel Lettenbichler",
  "Billy Bolt": "Billy Bolt",
  "Graham Jarvis": "Graham Jarvis",
  "Mario Roman": "Mario Roman",
  "Marc Marquez": "Marc Marquez",
  "Marc Márquez": "Marc Márquez",
  "Pedro Acosta": "Pedro Acosta",
  "Remy Gardner": "Remy Gardner",
  "KTM": "KTM",
  "Ducati": "두카티",
  "BMW Motorrad": "BMW 모토라드",
  "Desmosedici GP": "Desmosedici GP",
  "RC16": "RC16",
  "RS-GP": "RS-GP",
  "Race Highlights": "경기 하이라이트",
  "Onboard": "온보드",
  "POV": "POV",
  "Helmet Cam": "헬멧캠",
  "Teaser": "티저",
  "Qualifying": "예선",
  "Sprint": "스프린트",
  "Paddock": "패독",
  "Podium": "포디엄",
  "Overtakes": "추월",
  "Off-road": "오프로드",
  "Factory Racing": "Factory Racing",
  "Track Manager": "코스 관리자",
  "Racer": "레이서",
  "Next Generation": "차세대",
  "Silver Kings": "Silver Kings",
  "Wildwood Rock Extreme": "Wildwood Rock Extreme",
  "Leatt LIVEmaniacs": "Leatt LIVEmaniacs"
})
LOCKED = re.compile(
    r"(?<![A-Za-z0-9])(?:" + "|".join(re.escape(x) for x in sorted(GLOSSARY, key=len, reverse=True)) + r")(?![A-Za-z0-9])"
    + r"|(?<!\w)[A-Z]{1,6}[- ]?\d{2,4}[A-Z]{0,4}(?!\w)", re.I
)
MARKER = re.compile(r"\[\s*(87\d{2})\s*\]")


def language(text, fallback):
    if re.search(r"[\u3040-\u30ff]", text):
        return "ja"
    if len(re.findall(r"[가-힣]", text)) >= 3 or (fallback == "ko" and re.search(r"[가-힣]", text)):
        return "ko"
    # A compact model name or branded English phrase is not enough to
    # override the language declared on a source.
    if len(re.findall(r"[A-Za-zÀ-ÿ]{3,}", text)) < 5:
        return fallback or "en"
    return langid.classify(text)[0]


class LocalTranslator:
    def __init__(self):
        self.engines = {}
        self.index = None

    def engine(self, pair):
        if pair in self.engines:
            return self.engines[pair]
        ROOT.mkdir(parents=True, exist_ok=True)
        base = ROOT / pair
        if not base.exists():
            archive = ROOT / (pair + ".zip")
            if not archive.exists():
                if pair in MODELS:
                    url = "https://argos-net.com/v1/translate-" + pair.replace("-", "_") + "-" + MODELS[pair] + ".argosmodel"
                else:
                    if self.index is None:
                        result = requests.get(INDEX, timeout=20)
                        result.raise_for_status()
                        self.index = result.json()
                    src, dst = pair.split("-")
                    url = next((link for entry in self.index
                                if (entry.get("from_code"), entry.get("to_code")) == (src,dst)
                                for link in entry["links"] if link.startswith("https://argos-net.com/")), None)
                    if not url:
                        raise ValueError("Translation pair unavailable: " + pair)
                with requests.get(url, stream=True, timeout=35) as result:
                    result.raise_for_status()
                    with tempfile.NamedTemporaryFile(dir=ROOT, delete=False) as handle:
                        temp = Path(handle.name)
                        try:
                            shutil.copyfileobj(result.raw, handle)
                        except Exception:
                            handle.close()
                            temp.unlink(missing_ok=True)
                            raise
                temp.replace(archive)
            with tempfile.TemporaryDirectory(dir=ROOT) as scratch, zipfile.ZipFile(archive) as package:
                for name in package.namelist():
                    parts = Path(name).parts
                    if len(parts) > 1 and (parts[1] in ("model", "sentencepiece.model", "bpe.model", "metadata.json")):
                        if ".." in parts or Path(name).is_absolute():
                            raise ValueError("Invalid model archive")
                        package.extract(name, scratch)
                model = next(Path(scratch).iterdir())
                model.rename(base)
            archive.unlink(missing_ok=True)
        tokenizer = base / "sentencepiece.model"
        if not tokenizer.is_file():
            raise ValueError("Unsupported Argos tokenizer for " + pair)
        self.engines[pair] = (
            sentencepiece.SentencePieceProcessor(model_file=str(tokenizer)),
            ctranslate2.Translator(str(base / "model"), device="cpu", compute_type="int8", intra_threads=2),
        )
        return self.engines[pair]

    def step(self, text, pair):
        tokenizer, translator = self.engine(pair)
        batch = [tokenizer.encode(text, out_type=str)]
        result = translator.translate_batch(batch, beam_size=4, max_decoding_length=180)
        return tokenizer.decode(result[0].hypotheses[0]).strip()

    def translate(self, text, source):
        if not text or source == "ko":
            return text
        glossary = {term.casefold(): ko for term,ko in GLOSSARY.items()}
        protected = {}

        def lock(match):
            value = match.group()
            marker = str(8700 + len(protected))
            protected[marker] = glossary.get(value.casefold(),value)
            return "["+marker+"]"

        marked = LOCKED.sub(lock, text)
        if not re.search(r"[^\W\d_]", MARKER.sub("", marked)):
            return MARKER.sub(lambda match: protected[match[1]], marked)

        def translate_value(value):
            if source != "en":
                value = self.step(value, source+"-en")
            return self.step(value, "en-ko")

        # Keep complete sentences intact. Translating fragments independently
        # destroys grammar and often produces Korean/English hybrid headlines.
        candidate = translate_value(marked)
        out = ""
        if sorted(MARKER.findall(candidate)) == sorted(protected):
            out = MARKER.sub(lambda match: protected[match[1]], candidate)
        if not out or poor_korean(out):
            candidate = translate_value(text)
            # The second pass must keep literal model identifiers intact.
            literal_terms = list(protected.values())
            if all(term.casefold() in candidate.casefold() for term in literal_terms) and not poor_korean(candidate):
                out = candidate
        if not out or poor_korean(out):
            raise ValueError("Korean translation quality check failed")
        return re.sub(r"\s+([.,!?])",r"\1",out).strip()
