import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
README = ROOT / "README.md"


def test_readme_images_exist():
    text = README.read_text()
    imgs = re.findall(r"\]\((docs/img/[^)]+\.png)\)", text)
    assert len(imgs) == 4
    assert all((ROOT / p).exists() for p in imgs)


def test_readme_sections_in_order():
    heads = re.findall(r"^## (.+)$", README.read_text(), re.M)
    assert heads == [
        "Why",
        "Architecture",
        "Security by design",
        "Tech stack",
        "Roadmap",
        "Getting started",
        "Diagrams as code",
        "Design decisions",
        "Disclaimer",
        "License",
    ]


def test_readme_relative_links_resolve():
    links = re.findall(r"\]\((?!https?://|#)([^)\s]+)\)", README.read_text())
    missing = [link for link in links if not (ROOT / link.split("#")[0]).exists()]
    assert missing == []


def test_readme_status_is_complete_and_links_the_docs_site():
    status = next(line for line in README.read_text().splitlines() if line.startswith("> **Status:**"))
    assert "complete" in status
    assert "https://oseiasdfarias.github.io/secure-agentic-supply-chain/" in status


def test_readme_lgpd_claim_is_qualified():
    text = README.read_text()
    assert "anonymized for good" not in text
    assert "Art. 12" in text
