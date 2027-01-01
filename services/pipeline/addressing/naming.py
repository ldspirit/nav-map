"""Names for streets that have none: types, themes, the content filter and uniqueness.

The requirements ask for names that are generated, not random: one theme per neighbourhood,
a systematic order, positive and culturally fitting words, and no name twice within 5 km.

A name is stored once and never changes. In a French-speaking country it is stored as it is
said after the type, with its article: "du Baobab" gives "Rue du Baobab".
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Iterable, Iterator

from .streets import plain

HERE = Path(__file__).parent / "names"
LONGEST = 50  # characters, type included (requirements, Character limits)
UNIQUE_WITHIN_M = 5000.0
#: English names of the six types, as the database stores them.
TYPES = ("street", "road", "avenue", "close", "lane", "crescent")
#: Words that say what kind of road it is, in names that come from elsewhere.
_TYPE_WORDS = {"rue", "route", "avenue", "av", "boulevard", "bd", "blvd", "impasse", "ruelle", "boucle",
               "allee", "chemin", "voie", "passage", "place", "street", "st", "road", "rd", "close",
               "lane", "crescent", "drive", "way"}
_LINKS = {"de", "du", "des", "d", "la", "le", "les", "l", "of", "the"}


class NamingError(Exception):
    """No name could be given; an administrator decides."""


@dataclass(frozen=True)
class Language:
    code: str
    type_first: bool
    types: dict[str, str]
    qualifiers: tuple[str, ...]
    themes: dict[str, tuple[str, ...]]

    def display(self, street_type: str, name: str) -> str:
        """The street name as people read it."""
        word = self.types[street_type]
        return f"{word} {name}" if self.type_first else f"{name} {word}"


@cache
def language(code: str) -> Language:
    data = json.loads((HERE / f"{code}.json").read_text(encoding="utf-8"))
    if sorted(data["types"]) != sorted(TYPES):
        raise NamingError(f"{code}: the six street types are not all translated")
    return Language(data["language"], data["order"] == "type name", data["types"], tuple(data["qualifiers"]),
                    {theme: tuple(names) for theme, names in data["themes"].items()})


@cache
def _blocked() -> tuple[frozenset[str], tuple[str, ...]]:
    data = json.loads((HERE / "blocked.json").read_text(encoding="utf-8"))
    words = {word for code in ("fr", "en") for word in data[code]["words"]}
    stems = tuple(sorted({stem for code in ("fr", "en") for stem in data[code]["stems"]}))
    return frozenset(words), stems


def refused(name: str) -> str | None:
    """The word for which the content filter refuses a name, in English or French, or None."""
    words, stems = _blocked()
    for token in plain(name).split():
        singular = token[:-1] if len(token) > 3 and token[-1] in "sx" else token
        if token in words or singular in words:
            return token
        if any(token.startswith(stem) for stem in stems):
            return token
    return None


def key(name: str) -> str:
    """What two street names must not have in common: the name without its type and article.

    "Avenue de la Liberté" and "Rue de la Liberte" have the same key.
    """
    tokens = re.findall(r"[a-z0-9]+", plain(name))
    while tokens and (tokens[0] in _TYPE_WORDS or tokens[0] in _LINKS):
        tokens.pop(0)
    while tokens and tokens[-1] in _TYPE_WORDS:
        tokens.pop()
    return " ".join(tokens)


def sequence(lang: Language, theme: str) -> Iterator[str]:
    """Every name of a theme in its fixed order: the plain ones first, in alphabetical order,
    then each of them again with the first qualifier, then with the second, and so on."""
    try:
        names = sorted(lang.themes[theme], key=key)
    except KeyError:
        raise NamingError(f"no theme called {theme!r} in {lang.code}") from None
    yield from names
    for qualifier in lang.qualifiers:
        for name in names:
            yield f"{name} {qualifier}"


def next_name(lang: Language, theme: str, street_type: str, taken: Iterable[str]) -> str:
    """The first name of the theme that no street nearby has, that fits and that passes the
    content filter. `taken` holds the keys of the names within 5 km."""
    used = set(taken)
    for name in sequence(lang, theme):
        if key(name) in used or refused(name):
            continue
        if len(lang.display(street_type, name)) > LONGEST:
            continue
        return name
    raise NamingError(f"every name of the theme {theme!r} is in use within 5 km")
