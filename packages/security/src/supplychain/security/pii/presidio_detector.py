"""PiiDetector backed by Microsoft Presidio (Portuguese spaCy model) plus Brazilian recognizers.

Presidio ships no Brazilian recognizers, so CPF, CNPJ, CNH, plates, phones and addresses are found
by our own regexes and **confirmed by the domain value objects** (check digits, not just shape).
From spaCy only PERSON is used: its LOCATION/ORGANIZATION labels are too noisy in Portuguese, and a
city or a company name is not personal data on its own.
"""

from __future__ import annotations

import re
import threading
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, ClassVar

from presidio_analyzer import AnalyzerEngine, EntityRecognizer, RecognizerRegistry, RecognizerResult
from presidio_analyzer.nlp_engine import NlpArtifacts, NlpEngineProvider

from supplychain.domain.identifiers import Cnh, Cnpj, Cpf, Plate
from supplychain.security.pii.model import Finding, PiiType

LANGUAGE = "pt"
SPACY_MODEL = "pt_core_news_sm"

_D = r"(?<![\w.\-/])"  # left boundary: not glued to a word, a dot, a dash or a slash
_E = r"(?![\w\-/]|\.\d)"  # right boundary (a sentence-ending dot is fine)

# CPF in any common shape: dots, dashes or spaces as separators, or glued to letters ("cpf52998224725")
CPF_RE = re.compile(r"(?<![\d])(\d{3}[.\s-]?\d{3}[.\s-]?\d{3}[.\s-]?\d{2})(?![\d])")
CNPJ_RE = re.compile(
    _D + r"([0-9A-Za-z]{2}\.[0-9A-Za-z]{3}\.[0-9A-Za-z]{3}/[0-9A-Za-z]{4}-\d{2}|[0-9A-Z]{12}\d{2})" + _E
)
CNH_RE = re.compile(_D + r"(\d{11})" + _E)
CNH_CONTEXT = re.compile(r"(?i)\b(cnh|habilita\w*)\b")
PLATE_RE = re.compile(r"(?<![\w\-])([A-Z]{3}-?\d{4}|[A-Z]{3}\d[A-Z]\d{2})(?![\w\-])")
NOT_PLATES = ("SKU", "DIS")  # SKU-0013 and DISC-… codes have plate-like shapes
PHONE_RE = re.compile(
    r"(?<![\w+])("
    r"(?:\+55\s?)?(?:\(?\d{2}\)?\s?)?(?:9\d{4}|\d{4})[-\s]\d{4}"  # landline or mobile, optional +55 and DDD
    r"|0[358]00\s?\d{3}\s?\d{4}"  # 0300 / 0500 / 0800 service numbers
    r"|(?:\+?55)?[1-9]{2}9\d{8}"  # unformatted mobile: DDD + 9 + 8 digits
    r")(?![\w\-])"
)
# Logradouro types (IBGE/Correios usage; also what Faker pt_BR generates)
STREET_TYPES = (
    "Aeroporto|Alameda|Área|Avenida|Av\\.|Campo|Chácara|Colônia|Condomínio|Conjunto|Distrito|Esplanada|Estação|"
    "Estrada|Favela|Fazenda|Feira|Jardim|Ladeira|Lago|Lagoa|Largo|Loteamento|Morro|Núcleo|Parque|Passarela|Pátio|"
    "Praça|Quadra|Recanto|Residencial|Rodovia|Rua|R\\.|Setor|Sítio|Travessa|Trecho|Trevo|Vale|Vereda|Via|Viaduto|"
    "Viela|Vila"
)
_NAME_WORD = r"[A-ZÀ-Ý][\wÀ-ÿ'.\-]*"
_CONNECTOR = r"(?:d[aeo]s?|e)"
ADDRESS_RE = re.compile(
    rf"\b(?:{STREET_TYPES})\s+(?:{_CONNECTOR}\s+)?{_NAME_WORD}(?:\s+(?:{_CONNECTOR}\s+)?{_NAME_WORD})*"
    r"(?:,?\s*(?:n[º°o.]?\s*)?\d{1,5}(?![\d\-/]))?"
)
HONORIFIC = re.compile(r"(?:Sr|Sra|Srta|Dr|Dra)\.\s+$")
# Names spaCy's small Portuguese model misses: a capitalised name after a title or a cue word
_PERSON_WORD = r"[A-ZÀ-Ý][a-zà-ÿ]+(?:-[A-ZÀ-Ý][a-zà-ÿ]+)?"
_NAME_SEQ = rf"{_PERSON_WORD}(?:\s+(?:{_CONNECTOR}\s+)?{_PERSON_WORD}){{%d,4}}"
TITLED_NAME_RE = re.compile(rf"\b((?:Sr|Sra|Srta|Dr|Dra)\.\s+{_NAME_SEQ % 0})")
CUE_NAME_RE = re.compile(
    r"(?i:\b(?:cliente|motorista|contato|inspetora?|para|destinat[áa]ri[oa]|respons[áa]vel|nome|senhora?)"
    rf"\s+(?:[oa]\s+)?)({_NAME_SEQ % 1})"
)
NAME_SHAPE = re.compile(
    r"[A-Za-zÀ-ÿ][A-Za-zÀ-ÿ .'\-]*[A-Za-zÀ-ÿ.]"
)  # spaCy sometimes tags punctuation as PER
STREET_START = re.compile(rf"(?:{STREET_TYPES})\b")

ENTITY_TO_TYPE = {
    "BR_CPF": PiiType.CPF,
    "BR_CNPJ": PiiType.CNPJ,
    "BR_CNH": PiiType.CNH,
    "BR_PLATE": PiiType.PLATE,
    "BR_PHONE": PiiType.PHONE,
    "BR_ADDRESS": PiiType.ADDRESS,
    "EMAIL_ADDRESS": PiiType.EMAIL,
    "PERSON": PiiType.PERSON,
    "BR_PERSON": PiiType.PERSON,
}


@dataclass(frozen=True, slots=True)
class _Rule:
    """One way to find one entity: a regex (group 1 is the value) and an acceptance test."""

    entity: str
    pattern: re.Pattern[str]
    accept: Callable[[str, re.Match[str]], bool]
    score: float


def _cnh_with_context(text: str, m: re.Match[str]) -> bool:
    return Cnh.is_valid(m.group(1)) and bool(CNH_CONTEXT.search(text[max(0, m.start() - 20) : m.start()]))


RULES = (
    _Rule("BR_CPF", CPF_RE, lambda _t, m: Cpf.is_valid(re.sub(r"\D", "", m.group(1))), 0.9),
    _Rule("BR_CNPJ", CNPJ_RE, lambda _t, m: Cnpj.is_valid(m.group(1)), 0.9),
    _Rule("BR_CNH", CNH_RE, _cnh_with_context, 0.95),  # beats CPF on the same span when the text says "CNH"
    _Rule(
        "BR_PLATE",
        PLATE_RE,
        lambda _t, m: m.group(1)[:3] not in NOT_PLATES and Plate.is_valid(m.group(1)),
        0.8,
    ),
    _Rule("BR_PHONE", PHONE_RE, lambda _t, _m: True, 0.75),
    _Rule("BR_ADDRESS", re.compile(f"({ADDRESS_RE.pattern})"), lambda _t, _m: True, 0.7),
    _Rule("BR_PERSON", TITLED_NAME_RE, lambda _t, _m: True, 0.85),
    _Rule("BR_PERSON", CUE_NAME_RE, lambda _t, m: not STREET_START.match(m.group(1)), 0.6),
)


class BrazilianRecognizer(EntityRecognizer):
    """CPF, CNPJ, CNH, plates, phones, addresses and names: regex candidates, confirmed by the domain."""

    ENTITIES: ClassVar[list[str]] = sorted({rule.entity for rule in RULES})

    def __init__(self) -> None:
        super().__init__(
            supported_entities=self.ENTITIES, supported_language=LANGUAGE, name="BrazilianRecognizer"
        )

    def load(self) -> None:  # nothing to load: all rules are regexes + value objects
        pass

    def analyze(self, text: str, entities: list[str], nlp_artifacts: NlpArtifacts | None = None) -> list[Any]:
        return [
            RecognizerResult(rule.entity, m.start(1), m.end(1), rule.score)
            for rule in RULES
            if rule.entity in entities
            for m in rule.pattern.finditer(text)
            if rule.accept(text, m)
        ]


def ascii_digits(text: str) -> str:
    """Map any Unicode decimal digit (full-width, Arabic-Indic…) to ASCII, one character for one."""
    return "".join(str(unicodedata.decimal(c)) if c.isdecimal() and not c.isascii() else c for c in text)


class PresidioDetector:
    """Thread-safe; the analyzer (spaCy model) is built once per process, on first use."""

    _engine: ClassVar[AnalyzerEngine | None] = None
    _lock: ClassVar[threading.Lock] = threading.Lock()

    def __init__(self, score_threshold: float = 0.5) -> None:
        self._threshold = score_threshold

    @classmethod
    def _analyzer(cls) -> AnalyzerEngine:
        with cls._lock:
            if cls._engine is None:
                nlp = NlpEngineProvider(
                    nlp_configuration={
                        "nlp_engine_name": "spacy",
                        "models": [{"lang_code": LANGUAGE, "model_name": SPACY_MODEL}],
                    }
                ).create_engine()
                registry = RecognizerRegistry(supported_languages=[LANGUAGE])
                registry.load_predefined_recognizers(languages=[LANGUAGE], nlp_engine=nlp)
                registry.add_recognizer(BrazilianRecognizer())
                cls._engine = AnalyzerEngine(
                    nlp_engine=nlp, registry=registry, supported_languages=[LANGUAGE]
                )
            return cls._engine

    def detect(self, text: str) -> list[Finding]:
        text = ascii_digits(text)  # same length: spans still point into the caller's text
        results = self._analyzer().analyze(
            text=text, language=LANGUAGE, entities=list(ENTITY_TO_TYPE), score_threshold=self._threshold
        )
        findings = []
        for r in results:
            start = r.start
            if r.entity_type == "PERSON" and not NAME_SHAPE.fullmatch(text[r.start : r.end]):
                continue  # not name-shaped (e.g. JSON braces): spaCy noise
            if r.entity_type == "PERSON":  # include a leading "Sr. " / "Dra. " in the name's span
                prefix = HONORIFIC.search(text[max(0, start - 6) : start])
                start = start - len(prefix.group(0)) if prefix else start
            findings.append(Finding(ENTITY_TO_TYPE[r.entity_type], start, r.end, float(r.score)))
        return findings
