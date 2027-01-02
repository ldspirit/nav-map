"""Generated street names: six types, themes, content filter, length and order."""

from dataclasses import replace

import pytest

from addressing.naming import LONGEST, TYPES, NamingError, key, language, next_name, refused, sequence

FR = language("fr")


def test_the_six_types_have_french_equivalents():
    assert [FR.types[t] for t in TYPES] == ["Rue", "Route", "Avenue", "Impasse", "Ruelle", "Boucle"]
    assert FR.display("close", "du Baobab") == "Impasse du Baobab"
    assert FR.display("street", "de l'Espoir") == "Rue de l'Espoir"


def test_every_name_that_can_be_generated_is_acceptable():
    for theme in FR.themes:
        names = list(sequence(FR, theme))
        assert len(names) == len(set(map(key, names))) >= 1000, theme  # enough for a dense district
        for name in names:
            assert refused(name) is None, name
            assert name.split()[0] in ("du", "de") and name[0].islower(), name  # said after the type
            for street_type in TYPES:
                assert len(FR.display(street_type, name)) <= LONGEST, name
    plain_names = [name for theme in FR.themes.values() for name in theme]
    assert len(set(map(key, plain_names))) == len(plain_names)  # no word in two themes
    assert all(15 <= len(FR.display("street", name)) + 6 for name in plain_names)
    lengths = sorted(len(FR.display("street", name)) for name in plain_names)
    assert 10 <= lengths[0] and lengths[-1] <= 25  # the plain names stay short


def test_the_order_is_fixed_and_alphabetical():
    first = list(sequence(FR, "arbres"))[:4]
    assert first == ["de l'Acacia", "de l'Anacardier", "de l'Arachide", "de l'Avocatier"]
    names = list(sequence(FR, "faune"))
    count = len(FR.themes["faune"])
    assert names[count] == "de l'Abeille Paisible" and names[2 * count] == "de l'Abeille Noble"
    assert list(sequence(FR, "faune")) == names
    with pytest.raises(NamingError):
        list(sequence(FR, "no such theme"))


def test_a_name_in_use_nearby_is_skipped_whatever_its_type_or_spelling():
    assert key("Avenue de la Liberté") == key("rue de la liberte") == key("de la Liberté") == "liberte"
    assert key("Rue 9.78") == "9 78" and key("Baobab Street") == "baobab" and key("Rue du Baobab Doré") == "baobab dore"
    taken = {key("Rue de l'Acacia"), key("Impasse de l'ANACARDIER")}
    assert next_name(FR, "arbres", "street", taken) == "de l'Arachide"
    everything = {key(name) for name in sequence(FR, "arbres")}
    with pytest.raises(NamingError):
        next_name(FR, "arbres", "street", everything)
    last = list(sequence(FR, "arbres"))[-1]
    assert next_name(FR, "arbres", "street", everything - {key(last)}) == last


def test_the_content_filter_refuses_in_english_and_in_french():
    for name in ("de la Mort", "du Diable", "Rue des Morts", "Satanique", "de l'Enfer", "du Sang", "des Larmes",
                 "de la Guerre", "du Cimetière", "Triste", "du Malheur", "Death Road", "Devil's Lane",
                 "Hell Street", "Murderers Close", "Sad Avenue", "Evil Crescent", "Blood Road", "des Démons",
                 "Violente", "de la Cruelle", "Sanglante", "Macabre", "Deadly Lane", "des Horribles", "Mortelle",
                 "du Guerrier", "Mauvaise", "Malheureuse", "Dangereuse", "Terrible", "Cruelty Road", "Fearful Close",
                 "du Désespoir", "du Malin", "de la Sorcellerie", "Killer Street", "de l'Hyène", "des Vautours"):
        assert refused(name), name
    # Words that only look like a refused one are accepted.
    for name in ("du Mortier", "de la Malienne", "du Faucon", "de la Grâce", "de la Foi", "des Anges",
                 "Shell Road", "Hope Street", "Faith Avenue", "du Sanglier", "de la Conférence", "du Paradis",
                 "de la Violette", "du Poisson", "de la Mécanique", "de Maurice", "du Monument", "de la Terre",
                 "Warsaw Road", "de l'Espérance", "du Ratel", "de la Salengro"):
        assert refused(name) is None, name


def test_a_name_that_is_refused_or_too_long_is_never_given():
    """The committed lists hold no such name, so here is a list that does."""
    long = "de l'" + "A" * 41  # 46 characters: with "Rue " exactly 50, with "Impasse " 54
    lang = replace(FR, qualifiers=(), themes={"test": ("de l'Abattoir Sanglant", long, "du Baobab", "de la Mort")})
    assert next_name(lang, "test", "street", set()) == long and len(lang.display("street", long)) == LONGEST
    assert next_name(lang, "test", "close", set()) == "du Baobab"
    with pytest.raises(NamingError):
        next_name(lang, "test", "close", {"baobab"})
