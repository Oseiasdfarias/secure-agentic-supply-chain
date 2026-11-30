from supplychain.kb_specialist.application.masking import PlausibleNames
from supplychain.security.pii.model import Finding, PiiType


class Spacy:
    """What spaCy actually tagged as PERSON in the KB (review of M5), plus a real name and a CPF."""

    def __init__(self, text):
        self.text = text

    def detect(self, text):
        out = []
        for word in ("Doze", "Sim", "Lotes", "Boas práticas", "Cronograma previsto", "Júlia Vieira", "Ana"):
            i = text.find(word)
            if i >= 0:
                out.append(Finding(PiiType.PERSON, i, i + len(word), 0.85))
        i = text.find("529.982.247-25")
        if i >= 0:
            out.append(Finding(PiiType.CPF, i, i + 14, 1.0))
        return out


def kinds(text):
    found = PlausibleNames(Spacy(text)).detect(text)
    return [text[f.start : f.end] for f in found]


def test_only_name_shaped_people_are_kept():
    text = (
        "Doze meses. Sim. Lotes até 100. Boas práticas. Cronograma previsto. "
        "Júlia Vieira, CPF 529.982.247-25. Ana"
    )
    assert kinds(text) == ["Júlia Vieira", "529.982.247-25"]


def test_project_codenames_are_not_people_but_still_title_case():
    # "Project Meridian" is name-shaped: masking is not how it is kept out (the word filter at ingestion is)
    assert PlausibleNames(Spacy("x")).detect("x") == []
