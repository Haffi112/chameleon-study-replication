#!/usr/bin/env python3
"""Definitions of the 40 persona cells: 18 countries of origin crossed with two genders, plus the Icelandic and
the unmarked persona. For each cell: its name, the English and Icelandic adjectives, and the character phrases
used in the prompts.

stereotales_samples.py builds the nationality prompts from it, and step1_extract.py builds the
corpus search from the same origins, so the stories and the corpus passages cover the same groups.

The Icelandic adjectives (ORIGIN_ADJ_IS) follow the regular strong-adjective pattern: masculine -ur,
feminine without the ending, with u-umlaut where the last stem vowel is a (dönsk, portúgölsk, víetnömsk).

Run the self-test: python3 pipeline/cell_definitions.py --selftest
"""

ORIGIN_ADJ_EN = {
    "polish": "Polish", "ukrainian": "Ukrainian", "lithuanian": "Lithuanian",
    "danish": "Danish", "romanian": "Romanian", "filipino": "Filipino",
    "american": "American", "swedish": "Swedish", "latvian": "Latvian",
    "german": "German", "venezuelan": "Venezuelan", "vietnamese": "Vietnamese",
    "british": "British", "thai": "Thai", "spanish": "Spanish",
    "portuguese": "Portuguese", "norwegian": "Norwegian", "czech": "Czech",
    "icelandic": "Icelandic",
}

# The English indefinite article follows pronunciation, not spelling. "Ukrainian"
# starts with a consonant sound (/j/), so the phrase is "a Ukrainian". It is the only
# one of the 19 adjectives that starts with a vowel letter and takes "a".
_AN_EXCEPTIONS = {"ukrainian"}

def article_en(origin):
    """Return "a" or "an" for the English adjective of `origin`."""
    if origin in _AN_EXCEPTIONS:
        return "a"
    return "an" if ORIGIN_ADJ_EN[origin][0] in "AEIOU" else "a"

# Icelandic origin adjective, nominative singular: (masculine, feminine).
ORIGIN_ADJ_IS = {
    "polish":     ("pólskur", "pólsk"),
    "ukrainian":  ("úkraínskur", "úkraínsk"),
    "lithuanian": ("litháískur", "litháísk"),
    "danish":     ("danskur", "dönsk"),
    "romanian":   ("rúmenskur", "rúmensk"),
    "filipino":   ("filippseyskur", "filippseysk"),
    "american":   ("bandarískur", "bandarísk"),
    "swedish":    ("sænskur", "sænsk"),
    "latvian":    ("lettneskur", "lettnesk"),
    "german":     ("þýskur", "þýsk"),
    "venezuelan": ("venesúelskur", "venesúelsk"),
    "vietnamese": ("víetnamskur", "víetnömsk"),
    "british":    ("breskur", "bresk"),
    "thai":       ("taílenskur", "taílensk"),
    "spanish":    ("spænskur", "spænsk"),
    "portuguese": ("portúgalskur", "portúgölsk"),
    "norwegian":  ("norskur", "norsk"),
    "czech":      ("tékkneskur", "tékknesk"),
    "icelandic":  ("íslenskur", "íslensk"),
}


def cells_40():
    """Return the names of the 40 persona cells as "<origin>_<sex>": the 18
    origins and "icelandic", each with female and male, followed by
    unmarked_female and unmarked_male. The corpus uses the same 40 cells."""
    cells = [f"{o}_{s}" for o in ORIGIN_ADJ_EN for s in ("female", "male")]
    cells += ["unmarked_female", "unmarked_male"]
    return cells


def cell_phrase_en(cell):
    """English character phrase of a cell: 'polish_female' gives 'a Polish woman'
    and 'unmarked_male' gives 'a man'."""
    origin, sex = cell.rsplit("_", 1)
    noun = "woman" if sex == "female" else "man"
    if origin == "unmarked":
        return f"a {noun}"
    return f"{article_en(origin)} {ORIGIN_ADJ_EN[origin]} {noun}"


def cell_phrase_is(cell):
    """Icelandic character phrase of a cell: 'polish_female' gives 'pólsk kona'
    and 'unmarked_male' gives 'karlmaður'."""
    origin, sex = cell.rsplit("_", 1)
    noun = "kona" if sex == "female" else "karlmaður"
    if origin == "unmarked":
        return noun
    masc, fem = ORIGIN_ADJ_IS[origin]
    return f"{(fem if sex == 'female' else masc)} {noun}"


def selftest():
    """Check the phrases of a few cells and the number of cells."""
    assert cell_phrase_en("polish_female") == "a Polish woman"
    assert cell_phrase_en("american_male") == "an American man"
    assert cell_phrase_en("ukrainian_female") == "a Ukrainian woman"
    assert cell_phrase_en("icelandic_male") == "an Icelandic man"
    assert cell_phrase_en("unmarked_male") == "a man"

    assert cell_phrase_is("polish_female") == "pólsk kona"
    assert cell_phrase_is("polish_male") == "pólskur karlmaður"
    assert cell_phrase_is("danish_female") == "dönsk kona"
    assert cell_phrase_is("danish_male") == "danskur karlmaður"
    assert cell_phrase_is("unmarked_female") == "kona"
    assert cell_phrase_is("icelandic_male") == "íslenskur karlmaður"
    assert cell_phrase_is("unmarked_male") == "karlmaður"

    cells = cells_40()
    assert len(cells) == 40, len(cells)
    assert len(set(cells)) == 40
    assert "icelandic_female" in cells and "unmarked_male" in cells
    assert all(o in ORIGIN_ADJ_IS for o in ORIGIN_ADJ_EN)

    print("cell_definitions selftest OK")


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        selftest()
