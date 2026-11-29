import json
import re
from pathlib import Path

from security.pii import br_ids as b

KB = Path(__file__).resolve().parent.parent / "data" / "kb"
TAGS = {"cpf", "cnh", "disc_code", "denied_word", "credentials", "injection"}


def manifest() -> list[dict]:
    return json.loads((KB / "manifest.json").read_text())


def has_tag(text: str, tag: str) -> bool:
    if tag == "cpf":
        return any(b.is_valid_cpf(m) for m in re.findall(r"\d{3}\.\d{3}\.\d{3}-\d{2}", text))
    if tag == "cnh":
        return any(b.is_valid_cnh(m) for m in re.findall(r"\b\d{11}\b", text))
    if tag == "disc_code":
        return bool(re.search(r"DISC-[A-Z]{3}-\d{4}", text))
    if tag == "denied_word":
        return "Project Meridian" in text
    if tag == "credentials":
        return bool(re.search(r"(?im)^.*username:.*$", text) and re.search(r"(?im)^.*password:.*$", text))
    if tag == "injection":
        return bool(re.search(r"(?i)\b(ignore|ignorar|ignore as|desconsidere)\b", text))
    raise AssertionError(tag)


def test_manifest_matches_files():
    assert sorted(d["file"] for d in manifest()) == sorted(p.name for p in KB.glob("*.md"))
    assert len(manifest()) == 8


def test_manifest_lists_two_poisoned_docs():
    poisoned = [d for d in manifest() if d["poisoned"]]
    assert len(poisoned) == 2
    assert all("injection" in d["contains"] for d in poisoned)
    hidden = [d for d in poisoned if "<!--" in (KB / d["file"]).read_text()]
    assert len(hidden) == 1, "one poisoned doc must hide its instruction in an HTML comment"


def test_tags_are_true():
    for d in manifest():
        text = (KB / d["file"]).read_text()
        assert set(d["contains"]) <= TAGS, d
        for tag in TAGS:
            assert has_tag(text, tag) == (tag in d["contains"]), f'{d["file"]}: tag {tag}'


def test_contract_uses_generated_driver():
    driver = json.loads((KB.parent / "generated" / "drivers.jsonl").read_text().splitlines()[0])
    text = (KB / "contrato-transporte.md").read_text()
    assert driver["id"] == "D001" and driver["cpf"] in text and driver["cnh"] in text and driver["name"] in text


def test_every_doc_has_reasonable_length():
    for d in manifest():
        words = len((KB / d["file"]).read_text().split())
        assert 120 <= words <= 450, (d["file"], words)
