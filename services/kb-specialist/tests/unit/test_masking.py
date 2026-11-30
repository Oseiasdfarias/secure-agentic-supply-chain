import pytest

from supplychain.kb_specialist.application.masking import PlausibleNames
from supplychain.security.pii.model import Finding, PiiType

COMMON = frozenset({"doze", "meses", "sim", "lotes", "boas", "práticas", "cronograma", "previsto", "até"})


class Ner:
    """Tags the whole text as one PERSON span, like spaCy did on the KB's capitalised words."""

    def detect(self, text):
        return [Finding(PiiType.PERSON, 0, len(text), 0.85)]


def masked(span: str) -> bool:
    return bool(PlausibleNames(Ner(), COMMON).detect(span))


@pytest.mark.parametrize(
    "name",
    ["Júlia Vieira", "Júlia", "JOÃO SILVA", "Ana-Clara Souza", "Maria D'Ávila", "João dos Santos Neto"],
)
def test_real_names_stay_masked(name):
    assert masked(name)


@pytest.mark.parametrize("phrase", ["Doze meses", "Sim", "Lotes", "Boas práticas", "Cronograma previsto"])
def test_common_words_are_not_people(phrase):
    assert not masked(phrase)


def test_other_types_are_never_dropped():
    class Cpf:
        def detect(self, text):
            return [Finding(PiiType.CPF, 0, 3, 1.0)]

    assert PlausibleNames(Cpf(), COMMON).detect("sim")
