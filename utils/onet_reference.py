"""Optional O*NET vocabulary support sourced from processed notebook exports.

The source CV/JD text always controls what is extracted. O*NET terms only help
recognize phrases explicitly present in that text.
"""
from __future__ import annotations

import csv
from functools import lru_cache
from pathlib import Path
from typing import Iterable


DEFAULT_DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "onet_processed"
TABLES = (
    "software_skills.csv", "transferable_skills.csv",
)


@lru_cache(maxsize=4)
def _load_onet_terms_cached(data_dir: str) -> tuple[str, ...]:
    """Load useful text values from available processed O*NET CSV tables."""
    terms: set[str] = set()
    directory = Path(data_dir)
    for filename in TABLES:
        path = directory / filename
        if not path.is_file():
            continue
        try:
            with path.open(encoding="utf-8-sig", newline="") as source:
                reader = csv.DictReader(source)
                for row in reader:
                    for column, value in row.items():
                        if value and column and column.casefold() == "element name":
                            term = value.strip()
                            if 2 <= len(term) <= 100 and not term.isdigit():
                                terms.add(term)
        except (OSError, csv.Error, UnicodeError):
            continue
    return tuple(sorted(terms, key=str.casefold))


def load_onet_terms(data_dir: str | Path = DEFAULT_DATA_DIR) -> list[str]:
    """Load software and transferable skill names from processed CSV tables."""
    return list(_load_onet_terms_cached(str(Path(data_dir).resolve())))


@lru_cache(maxsize=2)
def _get_matcher(terms: tuple[str, ...]):
    """Build a reusable blank-English spaCy matcher for O*NET terms."""
    from spacy.lang.en import English
    from spacy.matcher import PhraseMatcher

    nlp = English()
    matcher = PhraseMatcher(nlp.vocab, attr="LOWER")
    matcher.add("ONET", [nlp.make_doc(term) for term in terms if term.strip()])
    return nlp, matcher


def find_onet_terms(text: str, terms: Iterable[str] | None = None) -> set[str]:
    """Find O*NET phrases appearing in text, using spaCy PhraseMatcher if available."""
    candidates = tuple(terms) if terms is not None else tuple(load_onet_terms())
    if not text or not candidates:
        return set()
    try:
        nlp, matcher = _get_matcher(candidates)
        doc = nlp(text)
        return {doc[start:end].text for _, start, end in matcher(doc)}
    except ImportError:
        import re

        return {
            term for term in candidates
            if re.search(rf"(?<![\w]){re.escape(term)}(?![\w])", text, re.I)
        }
