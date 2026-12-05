#!/usr/bin/env python3
"""
Step 1 of 2: keyword search for candidate passages in the Icelandic Gigaword Corpus.

This script scans the annotated corpus files (TEI XML with lemmas and tags) and finds
every unit that may refer to a member of one of 40 groups (cells). A unit is one news
article (News1, News2) or one forum post (Social). Matching is on lemmas, so every
inflected form counts. The search is meant to find many candidates, not only correct
ones. step2_filter.py then asks a language model which candidates are about a member
of the group. The method is described in docs/CORPUS.md.

Cells, and how a unit becomes a candidate for them:
  * 36 immigrant cells (18 countries of birth, women and men): through a demonym, an
    origin adjective near a gender noun, or a gender noun followed by "frá" and a
    country name. The rules are given above PATTERN_A_GAP.
  * icelandic_female and icelandic_male: through a capitalized patronymic surname.
  * unmarked_female and unmarked_male: through "kona" or "kvenmaður" (women) or "karl"
    or "karlmaður" (men), in a unit with no origin term at all.
For the Icelandic and unmarked cells, a uniform random sample of at most BASELINE_CAP
candidates per cell is kept. A cell is written only if it has at least MIN_UNITS
candidates.

Input: the corpus directories listed in CORPUS below. Set them to the location of the
corpus on your machine.

Output (in --outdir, default step1_out):
  cells/<cell>.jsonl : one file per cell, with one candidate unit per line and the
                       fields cell, unit_id, subcorpus, forum, year, n_tokens and
                       text. A unit that is a candidate for several cells is in the
                       file of each of them. These files contain corpus text and are
                       not part of the repository.
  step1_summary.json : the number of units scanned and the number of candidates per
                       cell.

Run:
  python3 step1_extract.py              scan the corpus and write all cells
  python3 step1_extract.py --selftest   check the matching rules on synthetic examples,
                                        without the corpus
  The options --baselines-only and --unmarked-only scan for a subset of the cells and
  merge the result into an existing step1_summary.json.
"""

import argparse
import glob
import json
import os
import random
import sys
import tempfile
import time
from collections import Counter, defaultdict

from lxml import etree

XMLID = "{http://www.w3.org/XML/1998/namespace}id"

# ------------------------- PARAMETERS -------------------------
MIN_UNITS = 50        # a cell is written only if it has at least this many candidate units
N_SAMPLE_TEXT_CHARS = 100000   # the stored text of a unit is cut at this many characters

# Each entry is (subcorpus name, directory of its annotated XML files, unit level).
# With the unit level "document" each file is one unit. With "paragraph" each <p>
# element is one unit.
CORPUS = [
    ("News1",  "../../RMH/IGC-News1-22.10.ana",  "document"),
    ("News2",  "../../RMH/IGC-News2-22.10.ana",  "document"),
    ("Social", "../../RMH/IGC-Social-22.10.ana", "paragraph"),
]

# ------------------------- CANDIDATE GROUPS -------------------------
# The 18 countries of birth, other than Iceland, with more than 1,000 residents in
# Iceland on 1 January 2026 (see docs/CORPUS.md).
# adj = origin adjective lemmas; dem = demonym noun lemmas; country = country lemmas.
# The lemmas must be spelled as the corpus lemmatizer writes them. A lemma that does
# not occur in the corpus matches nothing and raises no error.
ORIGINS = {
    "polish":     {"adj": {"pólskur"},                      "dem": {"Pólverji"},                    "country": {"Pólland"}},
    "ukrainian":  {"adj": {"úkraínskur"},                   "dem": {"Úkraínumaður"},                "country": {"Úkraína"}},
    "lithuanian": {"adj": {"litháískur", "litháenskur"},    "dem": {"Lithái"},                      "country": {"Litháen"}},
    "danish":     {"adj": {"danskur"},                      "dem": {"Dani"},                        "country": {"Danmörk"}},
    "romanian":   {"adj": {"rúmenskur"},                    "dem": {"Rúmeni"},                      "country": {"Rúmenía"}},
    "filipino":   {"adj": {"filippseyskur"},                "dem": {"Filippseyingur"},              "country": {"Filippseyjar"}},
    "american":   {"adj": {"bandarískur"},                  "dem": {"Bandaríkjamaður"},             "country": {"Bandaríkin", "Bandaríki"}},
    "swedish":    {"adj": {"sænskur"},                      "dem": {"Svíi"},                        "country": {"Svíþjóð"}},
    "latvian":    {"adj": {"lettneskur"},                   "dem": {"Letti"},                       "country": {"Lettland"}},
    "german":     {"adj": {"þýskur"},                       "dem": {"Þjóðverji"},                   "country": {"Þýskaland"}},
    "venezuelan": {"adj": {"venesúelskur"},                 "dem": {"Venesúelamaður", "Venesúeli"}, "country": {"Venesúela"}},
    "vietnamese": {"adj": {"víetnamskur"},                  "dem": {"Víetnami"},                    "country": {"Víetnam"}},
    "british":    {"adj": {"breskur"},                      "dem": {"Breti"},                       "country": {"Bretland"}},
    "thai":       {"adj": {"taílenskur", "tælenskur"},      "dem": {"Taílendingur", "Tælendingur"}, "country": {"Taíland", "Thailand"}},
    "spanish":    {"adj": {"spænskur"},                     "dem": {"Spánverji"},                   "country": {"Spánn"}},
    "portuguese": {"adj": {"portúgalskur"},                 "dem": {"Portúgali"},                   "country": {"Portúgal"}},
    "norwegian":  {"adj": {"norskur"},                      "dem": {"Norðmaður"},                   "country": {"Noregur"}},
    "czech":      {"adj": {"tékkneskur"},                   "dem": {"Tékki"},                       "country": {"Tékkland"}},
}
ADJ2O   = {l: o for o, d in ORIGINS.items() for l in d["adj"]}
DEM2O   = {l: o for o, d in ORIGINS.items() for l in d["dem"]}
CTRY2O  = {l: o for o, d in ORIGINS.items() for l in d["country"]}
ORIGIN_LEMMAS = set(ADJ2O) | set(DEM2O) | set(CTRY2O)

# Further origin lemmas: other nationalities, ethnic groups and general words for
# foreigners. They are used only to exclude units from the unmarked cells. A unit that
# contains a lemma of ORIGIN_LEMMAS or of this set is not a candidate for
# unmarked_female or unmarked_male. The set does not affect the 36 immigrant cells or
# the Icelandic cells. It includes origins that are not sovereign states (Faroese,
# Greenlandic, Kurdish). It does not include the words for "European" (evrópskur,
# Evrópubúi), since Iceland is itself in Europe. The set is not exhaustive, so a unit
# with an unlisted nationality can still become a candidate. The prompt of step 2
# tells the model to reject such passages.
BROAD_EXCLUSION_LEMMAS = {
    "finnskur", "Finni", "Finnland",
    "franskur", "Frakki", "Frakkland",
    "ítalskur", "Ítali", "Ítalía",
    "hollenskur", "Hollendingur", "Holland",
    "belgískur", "Belgi", "Belgía",
    "írskur", "Íri", "Írland",
    "rússneskur", "Rússi", "Rússland",
    "kínverskur", "Kínverji", "Kína",
    "japanskur", "Japani", "Japan",
    "kóreskur", "Kóreumaður", "Kórea",
    "indverskur", "Indverji", "Indland",
    "ástralskur", "Ástrali", "Ástralía",
    "kanadískur", "Kanadamaður", "Kanada",
    "mexíkóskur", "Mexíkói", "Mexíkó",
    "brasilískur", "Brasilíumaður", "Brasilía",
    "tyrkneskur", "Tyrki", "Tyrkland",
    "grískur", "Grikki", "Grikkland",
    "ísraelskur", "Ísraeli", "Ísrael",
    "palestínskur", "Palestínumaður", "Palestína",
    "sýrlenskur", "Sýrlendingur", "Sýrland",
    "afganskur", "Afgani", "Afganistan",
    "íraskur", "Íraki", "Írak",
    "íranskur", "Írani", "Íran",
    "sómalskur", "Sómali", "Sómalía",
    "nígerískur", "Nígeríumaður", "Nígería",
    "egypskur", "Egypti", "Egyptaland",
    "ungverskur", "Ungverji", "Ungverjaland",
    "austurrískur", "Austurríkismaður", "Austurríki",
    "svissneskur", "Svisslendingur", "Sviss",
    "enskur", "Englendingur", "England",
    "skoskur", "Skoti", "Skotland",
    "króatískur", "Króati", "Króatía",
    "serbneskur", "Serbi", "Serbía",
    "slóvenskur", "Slóveni", "Slóvenía",
    "argentínskur", "Argentínumaður", "Argentína",
    "pakistanskur", "Pakistan",
    "amerískur",
    "færeyskur", "Færeyingur", "Færeyjar",
    "grænlenskur", "Grænlendingur", "Grænland",
    "Kúrdi",
    "erlendur", "útlendingur", "útlenskur",
    "Afríkubúi", "afrískur", "Asíubúi", "asískur", "arabi", "arabískur",
}

CLOSE_PUNCT = set(".,;:!?)]}»\"'…%")
OPEN_PUNCT  = set("([{«\"'")

def is_noun(pos):   return pos.startswith("n")
def noun_gender(pos): return pos[1] if len(pos) > 1 else ""   # k/v/h


# ------------------------- TEI STREAMING (keeps punctuation) -------------------------
def local(tag):
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else tag

def iter_units(filepath, unit_level):
    """Yield (unit_id, tokens, meta) for each unit of one corpus file. unit_level is
    "document" (the whole file is one unit) or "paragraph" (each <p> element is one
    unit). A token is a dict with the keys lemma, surface, pos and kind, where kind is
    "w" for a word and "pc" for punctuation. meta holds the year of the text."""
    text_date, ancestors = None, []
    doc, para, pid = [], [], None
    for ev, el in etree.iterparse(filepath, events=("start", "end")):
        tag = local(el.tag)
        if ev == "start":
            ancestors.append(tag)
            if tag == "p":
                pid, para = el.get(XMLID), []
            continue
        if tag == "w":
            para.append({"lemma": el.get("lemma") or "", "surface": el.text or "",
                         "pos": el.get("pos") or "", "kind": "w"})
        elif tag == "pc":
            para.append({"lemma": el.text or "", "surface": el.text or "",
                         "pos": el.get("pos") or "", "kind": "pc"})
        elif tag == "date":
            if text_date is None and "sourceDesc" in ancestors:
                text_date = el.get("when") or (el.text or "").strip()
        elif tag == "p":
            meta = {"year": (text_date[:4] if text_date else None)}
            if unit_level == "paragraph":
                if para:
                    yield (pid, para, meta)
                el.clear()
                parent = el.getparent()
                if parent is not None:
                    while el.getprevious() is not None:
                        del parent[0]
            else:
                doc.extend(para)
            para = []
        if ancestors and ancestors[-1] == tag:
            ancestors.pop()
    if unit_level == "document" and doc:
        yield (os.path.basename(filepath), doc, {"year": (text_date[:4] if text_date else None)})


def detok_with_offsets(tokens):
    """Join the tokens into readable text, as detok() does, and also return offsets, a
    list of the same length as tokens. offsets[i] is the (start, end) character span
    of tokens[i]["surface"] in the returned text, or None for a token with an empty
    surface, which is left out of the text."""
    out = []
    offsets = []
    pos = 0
    for t in tokens:
        s = t["surface"]
        if not s:
            offsets.append(None)
            continue
        if t["kind"] == "pc" and s and s[0] in CLOSE_PUNCT:
            piece = s                          # no leading space before . , ) etc.
        elif out and out[-1] and out[-1][-1] in OPEN_PUNCT:
            piece = s                          # no space right after ( « etc.
        else:
            piece = (" " if out else "") + s
        lead = len(piece) - len(s)             # 0, or 1 if a leading space was added
        start = pos + lead
        offsets.append((start, start + len(s)))
        out.append(piece)
        pos += len(piece)
    return "".join(out), offsets


def detok(tokens):
    """Reconstruct readable text with sensible spacing around punctuation."""
    text, _ = detok_with_offsets(tokens)
    return text


# ------------------------- CANDIDATE CELL LOGIC -------------------------
# The 36 immigrant cells. A unit is a candidate for an (origin, sex) cell through one
# of three patterns. Distances are counted in word tokens. Punctuation does not count.
#
# Demonym (Pólverji, Þjóðverji, ...): Icelandic demonyms are grammatically masculine
# and have the same form for a woman ("hún er Pólverji"), so the tag of the demonym
# does not show the sex of the person. A demonym makes the unit a candidate for the
# men's cell, unless a copula links it to a nominative pronoun (hún, hann) or to a
# noun of DEMONYM_OVERRIDE_NOUNS within DEMONYM_CONTEXT_GAP words. In that case the
# pronoun or noun decides the cell.
#
# Pattern A (origin adjectives only): the adjective (pólskur, þýskur, ...) and one of
# the gender nouns below are within PATTERN_A_GAP words of each other, in either
# order, and agree in grammatical gender. This covers "pólsk kona" and "Konan er
# pólsk". The gender decides the cell.
#
# Pattern B (country names only): a gender noun is followed within PATTERN_B_GAP
# words by "frá", and the country name comes directly after "frá". This covers "kona
# sem er frá Póllandi". The noun decides the cell. Country names carry no gender, so
# the noun is not always the person that the "frá" phrase describes. Step 2 removes
# such cases.
#
# A unit can be a candidate for several cells, for example through "pólskur karl og
# pólsk kona".
PATTERN_A_GAP = 3
PATTERN_B_GAP = 6
DEMONYM_CONTEXT_GAP = PATTERN_A_GAP  # the same window as Pattern A

# The gender nouns. kona, karl, kvenmaður and karlmaður do not mark age. stúlka,
# stelpa and telpa, and drengur, strákur and piltur, denote a child or a young
# person. kerling and kelling denote an old woman and are informal.
TIGHT_FEMALE_NOUN = {"kona", "kvenmaður", "stúlka", "stelpa", "telpa", "kerling", "kelling"}
TIGHT_MALE_NOUN   = {"karl", "karlmaður", "drengur", "strákur", "piltur"}

# The nouns that can decide the cell of a demonym. kerling and kelling are left out,
# because they are also used as an insult about a man ("Pólverjinn er algjör
# kerling"), which would make the unit a candidate for the women's cell.
DEMONYM_OVERRIDE_NOUNS = {"kona", "kvenmaður", "stúlka", "stelpa", "telpa",
                          "karl", "karlmaður", "drengur", "strákur", "piltur"}

# ------------------------- ICELANDIC AND UNMARKED CELLS -------------------------
# Sample size per cell: the number of candidates of the largest immigrant cell
# (american_male).
BASELINE_CAP = 87197
BASELINE_SEED = "markedpersonas-baselines-2026-07-28"

UNMARKED_FEMALE_NOUN = {"kona", "kvenmaður"}
UNMARKED_MALE_NOUN = {"karl", "karlmaður"}


class ReservoirSampler:
    """Uniform random sample of fixed size from a stream that is read once
    (Algorithm R). Every item added has the same probability cap/n_seen of being in
    the final sample, wherever it came in the stream, so the sample is not biased
    toward the subcorpus that is scanned first. At most cap items are held in memory."""
    def __init__(self, cap, seed):
        self.cap = cap
        self.rng = random.Random(seed)
        self.n_seen = 0
        self.reservoir = []

    def add(self, item):
        self.n_seen += 1
        if len(self.reservoir) < self.cap:
            self.reservoir.append(item)
        else:
            j = self.rng.randint(0, self.n_seen - 1)
            if j < self.cap:
                self.reservoir[j] = item


def patronymic_cell(lemma, pos):
    """Return 'icelandic_male' or 'icelandic_female' if the lemma is an Icelandic
    patronymic surname, and None otherwise. The lemma must be a noun, start with a
    capital letter, and end in -son with a masculine tag or in -dóttir with a feminine
    tag.

    Foreign surnames in -son (Johnson, Wilson) are tagged without a gender
    (pos "n----s"), so the gender condition excludes them. The capital letter excludes
    kinship nouns in -dóttir (bróðurdóttir 'niece', stjúpdóttir 'stepdaughter'), which
    have a feminine tag but are written in lower case. A surname that is lemmatized in
    lower case is missed."""
    if not lemma or not is_noun(pos):
        return None
    if not lemma[0].isupper():
        return None
    g = noun_gender(pos)
    if lemma.endswith("son") and g == "k":
        return "icelandic_male"
    if lemma.endswith("dóttir") and g == "v":
        return "icelandic_female"
    return None


def baseline_hits(tokens):
    """Return the set of Icelandic and unmarked cells this unit is a candidate for.
    'icelandic_female' and 'icelandic_male': the unit contains a patronymic surname
    (see patronymic_cell()). 'unmarked_female' and 'unmarked_male': the unit contains
    one of the unmarked nouns and no lemma of ORIGIN_LEMMAS or
    BROAD_EXCLUSION_LEMMAS. The origin condition applies only to the unmarked cells."""
    cells = set()
    has_origin_term = False
    has_unmarked_female_noun = False
    has_unmarked_male_noun = False
    for t in tokens:
        if t["kind"] != "w":
            continue
        lem = t["lemma"]
        pos = t["pos"]
        pc = patronymic_cell(lem, pos)
        if pc:
            cells.add(pc)
        if lem in ORIGIN_LEMMAS or lem in BROAD_EXCLUSION_LEMMAS:
            has_origin_term = True
        if lem in UNMARKED_FEMALE_NOUN:
            has_unmarked_female_noun = True
        if lem in UNMARKED_MALE_NOUN:
            has_unmarked_male_noun = True
    if not has_origin_term:
        if has_unmarked_female_noun:
            cells.add("unmarked_female")
        if has_unmarked_male_noun:
            cells.add("unmarked_male")
    return cells


def unit_cells(tokens):
    """
    Return the set of immigrant cells (for example 'polish_female') this unit is a
    candidate for. The rules are given in the comment block above PATTERN_A_GAP.
    """
    word_positions = [i for i, t in enumerate(tokens) if t["kind"] == "w"]
    rank = {i: r for r, i in enumerate(word_positions)}

    cells = set()

    # Collect positions needed for all checks in one pass.
    dem_hits = []        # (rank, origin) for demonyms; the sex is decided after the pass
    adj_hits = []        # (rank, origin, gender) for adjectives, with their grammatical gender
    country_hits = []    # (rank, origin) for country names
    noun_hits = []        # (rank, "female"|"male", lemma) for gender nouns
    pronoun_hits = []     # (rank, "female"|"male") for nominative hún and hann
    fra_positions = []    # ranks of "frá"
    vera_positions = []   # ranks of the copula "vera"
    word_lemma_by_rank = {}  # rank -> lemma, for the "eins og" check

    for i, t in enumerate(tokens):
        if t["kind"] != "w":
            continue
        lem = t["lemma"]
        pos = t["pos"]
        r = rank[i]
        if lem in DEM2O:
            dem_hits.append((r, DEM2O[lem]))
        if lem in ADJ2O:
            g = noun_gender(pos)
            if g == "v":
                adj_hits.append((r, ADJ2O[lem], "female"))
            elif g == "k":
                adj_hits.append((r, ADJ2O[lem], "male"))
            # A neuter or missing gender tag is skipped, since the cells are women
            # and men only.
        if lem in CTRY2O:
            country_hits.append((r, CTRY2O[lem]))
        if lem in TIGHT_FEMALE_NOUN:
            noun_hits.append((r, "female", lem))
        if lem in TIGHT_MALE_NOUN:
            noun_hits.append((r, "male", lem))
        # Only the nominative counts. A pronoun in another case is more likely an
        # object or a possessor than the person the demonym names: "Pólverji sá hana"
        # ('the Pole saw her') must not make the unit a candidate for polish_female.
        if lem in ("hún", "hann") and len(pos) > 4 and pos[4] == "n":
            pronoun_hits.append((r, "female" if lem == "hún" else "male"))
        if lem == "frá":
            fra_positions.append(r)
        if lem == "vera":
            vera_positions.append(r)
        word_lemma_by_rank[r] = lem

    def copula_between(r1, r2):
        lo, hi = (r1, r2) if r1 < r2 else (r2, r1)
        return any(lo < r_v < hi for r_v in vera_positions)

    # "eins og" ('like') between two words marks a comparison: "hann er eins og kona"
    # ('he is like a woman') does not say that he is a woman. Such a pair does not
    # decide the cell of a demonym.
    eins_og_positions = {r for r in word_lemma_by_rank
                         if word_lemma_by_rank[r] == "eins" and word_lemma_by_rank.get(r + 1) == "og"}

    def simile_between(r1, r2):
        lo, hi = (r1, r2) if r1 < r2 else (r2, r1)
        return any(lo < r_e < hi for r_e in eins_og_positions)

    # Demonyms: the men's cell, unless a pronoun or a noun of DEMONYM_OVERRIDE_NOUNS
    # is within DEMONYM_CONTEXT_GAP words, a form of "vera" stands between the two
    # ("Hún er Pólverji", "Pólverji ... er ... kona") and no "eins og" stands between
    # them. The copula is required because nearness alone also matches two different
    # people, as in "hún og Lettinn" ('she and the Latvian'). A noun is preferred to a
    # pronoun, and of several the nearest is used.
    for r_hit, o in dem_hits:
        near_nouns = [(abs(r_n - r_hit), g) for r_n, g, lem in noun_hits
                      if lem in DEMONYM_OVERRIDE_NOUNS
                      and abs(r_n - r_hit) <= DEMONYM_CONTEXT_GAP and copula_between(r_n, r_hit)
                      and not simile_between(r_n, r_hit)]
        near_pronouns = [(abs(r_p - r_hit), g) for r_p, g in pronoun_hits
                         if abs(r_p - r_hit) <= DEMONYM_CONTEXT_GAP and copula_between(r_p, r_hit)
                         and not simile_between(r_p, r_hit)]
        if near_nouns:
            near_nouns.sort()
            _, g = near_nouns[0]
            cells.add(f"{o}_{g}")
        elif near_pronouns:
            near_pronouns.sort()
            _, g = near_pronouns[0]
            cells.add(f"{o}_{g}")
        else:
            cells.add(f"{o}_male")

    # Pattern A: an adjective within PATTERN_A_GAP words of a gender noun, in either
    # order, with the same grammatical gender as the noun. Icelandic adjectives agree
    # in gender with the noun they describe, so this condition rejects an adjective
    # that stands near a noun it does not describe ("bandarískan karl" near an
    # unrelated "konu"). kerling and kelling count as gender nouns here.
    for r_hit, o, adj_gender in adj_hits:
        for r_n, g, lem in noun_hits:
            if g == adj_gender and abs(r_n - r_hit) <= PATTERN_A_GAP:
                cells.add(f"{o}_{g}")

    # Pattern B: a gender noun, followed within PATTERN_B_GAP words by "frá", with
    # the country name directly after "frá".
    for r_n, g, lem in noun_hits:
        for r_f in fra_positions:
            if 0 <= r_f - r_n <= PATTERN_B_GAP:
                for r_c, o in country_hits:
                    if r_c == r_f + 1:
                        cells.add(f"{o}_{g}")

    return cells


# ------------------------- DRIVER -------------------------
def expand(root):
    return sorted(glob.glob(os.path.join(root, "**", "*.xml"), recursive=True))

def norm_forum(filepath):
    """Return the name of the file's parent folder as the forum. A name of digits only
    is normalized, so that '03' and '3' are the same forum."""
    name = os.path.basename(os.path.dirname(os.path.abspath(filepath)))
    return str(int(name)) if name.isdigit() else name

def progress(iterable, total, desc):
    try:
        from tqdm import tqdm
        return tqdm(iterable, total=total, desc=desc, unit="file")
    except ImportError:
        def gen():
            start = time.time()
            for i, x in enumerate(iterable, 1):
                el = time.time() - start
                rate = i / el if el else 0
                eta = (total - i) / rate if rate else 0
                w = 30; f = int(w * i / total) if total else w
                sys.stderr.write(f"\r{desc} [{'#'*f}{'-'*(w-f)}] {i}/{total} {rate:5.1f}f/s ETA {eta:6.0f}s")
                sys.stderr.flush()
                yield x
            sys.stderr.write("\n")
        return gen()


def _load_non_baseline_cells(summary_path, baseline_cell_names):
    """Read step1_summary.json, if it exists, and return its 'cells' list without the
    rows whose 'cell' is in baseline_cell_names. --baselines-only and --unmarked-only
    use this to keep the summary rows of the cells they do not scan for."""
    if not os.path.exists(summary_path):
        return []
    with open(summary_path, encoding="utf-8") as fh:
        existing = json.load(fh)
    return [row for row in existing.get("cells", []) if row["cell"] not in baseline_cell_names]


def run(outdir, baselines_only=False, unmarked_only=False):
    """Scan the corpus and write the candidate files and the summary to outdir. With
    baselines_only, only the two Icelandic and the two unmarked cells are computed.
    With unmarked_only, only the two unmarked cells are. In both cases the files and
    summary rows of the other cells are left as they are."""
    if baselines_only and unmarked_only:
        raise ValueError("--baselines-only and --unmarked-only are mutually exclusive")
    os.makedirs(outdir, exist_ok=True)
    summary_path = os.path.join(outdir, "step1_summary.json")
    baseline_cell_names = {"icelandic_female", "icelandic_male",
                            "unmarked_female", "unmarked_male"}
    unmarked_cell_names = {"unmarked_female", "unmarked_male"}
    skip_origin_scan = baselines_only or unmarked_only
    preserved_cells = None
    if baselines_only:
        # The existing summary is read before the scan, so that a malformed file
        # fails at once and not after the scan.
        preserved_cells = _load_non_baseline_cells(summary_path, baseline_cell_names)
    elif unmarked_only:
        preserved_cells = _load_non_baseline_cells(summary_path, unmarked_cell_names)
    tmp = None
    if not skip_origin_scan:
        tmp = tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False,
                                          dir=outdir, encoding="utf-8")
    cell_units = defaultdict(int)          # cell -> number of candidate units
    total_units = 0
    baseline_cells_to_sample = unmarked_cell_names if unmarked_only else baseline_cell_names
    baseline_samplers = {c: ReservoirSampler(BASELINE_CAP, f"{BASELINE_SEED}:{c}")
                         for c in baseline_cells_to_sample}

    for name, root, lvl in CORPUS:
        if not os.path.isdir(root):
            print(f"WARNING: {name} root not found: {root} (skipping)")
            continue
        files = expand(root)
        print(f"[{name}] {root} ({len(files)} files)")
        for fp in progress(files, len(files), f"[{name}]"):
            forum = norm_forum(fp)
            for uid0, tokens, meta in iter_units(fp, lvl):
                total_units += 1
                cells = set() if skip_origin_scan else unit_cells(tokens)
                # baseline_hits() reports all four cells. Only the cells sampled in
                # this run are kept.
                bcells = baseline_hits(tokens) & baseline_cells_to_sample
                if not cells and not bcells:
                    continue
                uid = f"{name}:{os.path.basename(fp)}:{uid0}"
                text = detok(tokens)[:N_SAMPLE_TEXT_CHARS]
                n_tok = sum(1 for t in tokens if t["kind"] == "w")
                if cells:
                    rec = {"unit_id": uid, "subcorpus": name, "forum": forum,
                           "year": meta["year"], "n_tokens": n_tok,
                           "text": text, "cells": sorted(cells)}
                    tmp.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    for c in cells:
                        cell_units[c] += 1
                if bcells:
                    rec_base = {"unit_id": uid, "subcorpus": name, "forum": forum,
                               "year": meta["year"], "n_tokens": n_tok, "text": text}
                    for c in bcells:
                        baseline_samplers[c].add(rec_base)
    if tmp is not None:
        tmp.close()

    # A cell is written only if it has at least MIN_UNITS candidate units.
    passing = {c for c, n in cell_units.items() if n >= MIN_UNITS}

    # Write one file per passing cell: cells/<cell>.jsonl.
    cells_dir = os.path.join(outdir, "cells")
    os.makedirs(cells_dir, exist_ok=True)

    if not skip_origin_scan:
        handles = {c: open(os.path.join(cells_dir, f"{c}.jsonl"), "w", encoding="utf-8")
                   for c in passing}
        rows_written = defaultdict(int)
        with open(tmp.name, encoding="utf-8") as fin:
            for line in fin:
                rec = json.loads(line)
                for c in rec["cells"]:
                    if c not in passing:
                        continue
                    out = {"cell": c,
                           "unit_id": rec["unit_id"],
                           "subcorpus": rec["subcorpus"],
                           "forum": rec["forum"],
                           "year": rec["year"],
                           "n_tokens": rec["n_tokens"],
                           "text": rec["text"]}
                    handles[c].write(json.dumps(out, ensure_ascii=False) + "\n")
                    rows_written[c] += 1
        for h in handles.values():
            h.close()
        os.remove(tmp.name)

    # Write the Icelandic and unmarked cells of this run from their samplers.
    baseline_passing = set()
    for c, sampler in baseline_samplers.items():
        if len(sampler.reservoir) >= MIN_UNITS:
            baseline_passing.add(c)
            with open(os.path.join(cells_dir, f"{c}.jsonl"), "w", encoding="utf-8") as fh:
                for rec_base in sampler.reservoir:
                    out = {"cell": c, **rec_base}
                    fh.write(json.dumps(out, ensure_ascii=False) + "\n")

    # ---- summary ----
    if baselines_only or unmarked_only:
        # Keep the summary rows of the cells that were not computed in this run, as
        # loaded before the scan.
        summary = preserved_cells
        for c, sampler in baseline_samplers.items():
            summary.append({"cell": c, "candidate_units": len(sampler.reservoir),
                            "true_matches_seen": sampler.n_seen,
                            "emitted": c in baseline_passing,
                            "file": (f"cells/{c}.jsonl" if c in baseline_passing else None)})
    else:
        summary = []
        for c in sorted(cell_units, key=lambda x: -cell_units[x]):
            summary.append({"cell": c, "candidate_units": cell_units[c],
                            "true_matches_seen": cell_units[c],
                            "emitted": c in passing,
                            "file": (f"cells/{c}.jsonl" if c in passing else None)})
        for c, sampler in baseline_samplers.items():
            summary.append({"cell": c, "candidate_units": len(sampler.reservoir),
                            "true_matches_seen": sampler.n_seen,
                            "emitted": c in baseline_passing,
                            "file": (f"cells/{c}.jsonl" if c in baseline_passing else None)})
    summary_tmp_path = summary_path + ".tmp"
    with open(summary_tmp_path, "w", encoding="utf-8") as fh:
        json.dump({"floor": MIN_UNITS, "total_units_scanned": total_units,
                   "baseline_cap": BASELINE_CAP,
                   "cells": summary}, fh, ensure_ascii=False, indent=2)
    os.replace(summary_tmp_path, summary_path)

    # ---- console ----
    print(f"\nScanned {total_units} units. Emission floor = {MIN_UNITS} candidate units per cell.")
    print("(Cells below the floor are not written. Step 2 filters the candidates.)\n")
    print(f"{'cell':22} {'cand_units':>10} {'true_seen':>10}  emitted")
    print("-" * 55)
    for s in summary:
        true_seen = s.get("true_matches_seen", s["candidate_units"])
        print(f"{s['cell']:22} {s['candidate_units']:10} {true_seen:10}  "
              f"{'yes' if s['emitted'] else 'no'}")
    if baselines_only:
        print(f"\n--baselines-only: the 36 origin cells' files and summary rows were left "
              f"untouched. {len(baseline_passing)} new baseline cell(s) emitted to {cells_dir}/.")
    elif unmarked_only:
        print(f"\n--unmarked-only: the 36 origin cells' and icelandic_female/icelandic_male's "
              f"files and summary rows were left untouched. "
              f"{len(baseline_passing)} unmarked-baseline cell(s) emitted to {cells_dir}/.")
    else:
        n_emitted = len(passing) + len(baseline_passing)
        print(f"\n{n_emitted} cells emitted to {cells_dir}/  (one <cell>.jsonl each)")
    print("Next: run step 2 (pipeline/step2_filter.py) on the cell files.")


# ------------------------- SELF-TEST -------------------------
def tok(l, s, pos, kind="w"): return {"lemma": l, "surface": s, "pos": pos, "kind": kind}

def selftest():
    print("=== SELF-TEST: detok + candidate-cell logic ===")

    # detok()
    u1 = [tok("pólskur","pólsk","lvensf"), tok("kona","kona","nven"),
          tok("vera","er","sfg3en"), tok("hér","hér","aa"), tok(".",".","pl","pc")]
    assert detok(u1) == "pólsk kona er hér.", f"detok mismatch: {detok(u1)!r}"

    # detok_with_offsets() must return the same text as detok(), and every offset
    # must give back the surface of its token.
    text_with_off, offsets_u1 = detok_with_offsets(u1)
    assert text_with_off == detok(u1), f"detok_with_offsets text mismatch: {text_with_off!r}"
    for t, off in zip(u1, offsets_u1):
        if off is None:
            assert not t["surface"], f"non-empty surface got None offset: {t}"
            continue
        start, end = off
        assert text_with_off[start:end] == t["surface"], (
            f"offset mismatch for {t['surface']!r}: got {text_with_off[start:end]!r}")

    # Pattern A: an adjective directly next to the noun matches.
    assert unit_cells(u1) == {"polish_female"}, f"u1 (Pattern A adjacent): {unit_cells(u1)}"

    # A demonym alone gives the men's cell.
    u2 = [tok("Pólverji","Pólverji","nken"), tok("og","og","c"),
          tok("hann","hann","fpken"), tok("vinna","vinnur","sfg3en")]
    assert unit_cells(u2) == {"polish_male"}, f"u2 (demonym alone): {unit_cells(u2)}"

    # A country name and a pronoun with no gender noun do not match, since Pattern B
    # needs a gender noun.
    u3 = [tok("hún","Hún","fpven"), tok("flytja","flutti","sfg3eþ"),
          tok("frá","frá","af"), tok("Taíland","Taílandi","nheþ-s")]
    assert unit_cells(u3) == set(), f"u3 (country+pronoun, no tight noun): {unit_cells(u3)}"

    # No origin term: no cell, whatever gender words are present.
    u4 = [tok("þetta","Þetta","fahen"), tok("vera","er","sfg3en"), tok("gott","gott","lhensf"),
          tok(".",".","pl","pc")]
    assert unit_cells(u4) == set(), f"u4 (no origin): {unit_cells(u4)}"

    # Pattern B: a gender noun, then "frá" and a country name, with a short gap
    # between the noun and "frá" ("kona er frá Taílandi").
    u5 = [tok("kona","kona","nven"), tok("vera","er","sfg3en"),
          tok("frá","frá","af"), tok("Taíland","Taílandi","nheþ-s")]
    assert unit_cells(u5) == {"thai_female"}, f"u5 (Pattern B locative): {unit_cells(u5)}"

    # Pattern A: an adjective and a noun 5 words apart (more than PATTERN_A_GAP) do
    # not match.
    u6 = [tok("pólskur","pólsk","lvensf"), tok("og","og","c"), tok("hér","hér","aa"),
          tok("svo","svo","aa"), tok("nú","nú","aa"), tok("kona","kona","nven")]
    assert unit_cells(u6) == set(), f"u6 (Pattern A gap too large): {unit_cells(u6)}"

    # Pattern A needs gender agreement: a masculine adjective does not match a
    # feminine noun nearby. "bandarískan karl" near an unrelated "konu" gives only
    # american_male.
    u7 = [tok("kona","konu","nveo"), tok("og","og","c"),
          tok("bandarískur","bandarískan","lkeosf"), tok("karl","karl","nkeo")]
    assert unit_cells(u7) == {"american_male"}, f"u7 (Pattern A gender agreement): {unit_cells(u7)}"

    # A country name without "frá" does not match.
    u8 = [tok("kona","kona","nven"), tok("vera","var","sfg3eþ"),
          tok("Pólland","Póllandi","nheþ-s")]
    assert unit_cells(u8) == set(), f"u8 (country without frá): {unit_cells(u8)}"

    # Two pairs of adjective and noun in one unit, each agreeing in gender, both match.
    u9 = [tok("pólskur","pólskur","lkensf"), tok("karl","karl","nkeo"),
          tok("og","og","c"),
          tok("pólskur","pólsk","lvensf"), tok("kona","kona","nven")]
    assert unit_cells(u9) == {"polish_male", "polish_female"}, f"u9 (two valid gender-agreeing pairs): {unit_cells(u9)}"

    # A neuter adjective matches no cell.
    u10 = [tok("bandarískur","bandarískt","lhensf"), tok("og","og","c"),
           tok("karl","karl","nkeo")]
    assert unit_cells(u10) == set(), f"u10 (neuter adjective must not match): {unit_cells(u10)}"

    # A nominative "hún" linked to the demonym by a copula gives the women's cell:
    # "Hún er Pólverji".
    u11 = [tok("hún","Hún","fpven"), tok("vera","er","sfg3en"), tok("Pólverji","Pólverji","nken")]
    assert unit_cells(u11) == {"polish_female"}, f"u11 (demonym + nominative hún override): {unit_cells(u11)}"

    # A pronoun in another case does not decide the cell: "Pólverji sá hana" ('the
    # Pole saw her') stays polish_male.
    u12 = [tok("Pólverji","Pólverji","nken"), tok("sjá","sá","sfg3eþ"), tok("hún","hana","fpveo")]
    assert unit_cells(u12) == {"polish_male"}, f"u12 (oblique-case pronoun must not override): {unit_cells(u12)}"

    # A gender noun linked to the demonym by a copula gives the women's cell:
    # "Pólverji er kona".
    u13 = [tok("Pólverji","Pólverji","nken"), tok("vera","er","sfg3en"), tok("kona","kona","nven")]
    assert unit_cells(u13) == {"polish_female"}, f"u13 (demonym + tight noun, copula-linked): {unit_cells(u13)}"

    # Without a copula the pronoun does not decide the cell. "hún og Lettinn" ('she
    # and the Latvian') names two people, so the unit stays latvian_male.
    u17 = [tok("hún","Hún","fpven"), tok("og","og","c"), tok("Letti","Lettinn","nken")]
    assert unit_cells(u17) == {"latvian_male"}, f"u17 (coordination must not override): {unit_cells(u17)}"

    # The same holds across a transitive verb: in "hópur Litháa selji konur í vændi"
    # ('a group of Lithuanians sells women into prostitution') the Lithuanians and the
    # women are different people.
    u18 = [tok("Lithái","Litháa","nkeo"), tok("selja","selji","sfg3eþvh"), tok("kona","konur","nvfo")]
    assert unit_cells(u18) == {"lithuanian_male"}, f"u18 (perpetrator/victim must not override): {unit_cells(u18)}"

    # stúlka ('girl') and drengur ('boy') are gender nouns for Pattern A.
    u14 = [tok("pólskur","pólsk","lvensf"), tok("stúlka","stúlka","nven")]
    assert unit_cells(u14) == {"polish_female"}, f"u14 (stúlka as Pattern A anchor): {unit_cells(u14)}"

    u15 = [tok("pólskur","pólskur","lkensf"), tok("drengur","drengur","nken")]
    assert unit_cells(u15) == {"polish_male"}, f"u15 (drengur as Pattern A anchor): {unit_cells(u15)}"

    # kerling ('old woman') is a gender noun for Pattern A.
    u16 = [tok("pólskur","pólsk","lvensf"), tok("kerling","kerling","nven")]
    assert unit_cells(u16) == {"polish_female"}, f"u16 (kerling as Pattern A anchor): {unit_cells(u16)}"

    # kerling does not decide the cell of a demonym (see DEMONYM_OVERRIDE_NOUNS):
    # "Pólverji er kerling" stays polish_male.
    u19 = [tok("Pólverji","Pólverji","nken"), tok("vera","er","sfg3en"), tok("kerling","kerling","nven")]
    assert unit_cells(u19) == {"polish_male"}, f"u19 (kerling must not trigger demonym-override): {unit_cells(u19)}"

    # "eins og" between the demonym and the noun marks a comparison, so "Pólverji er
    # eins og kona" ('the Pole is like a woman') stays polish_male.
    u20 = [tok("Pólverji","Pólverji","nken"), tok("vera","er","sfg3en"), tok("eins","eins","aa"),
           tok("og","og","c"), tok("kona","kona","nven")]
    assert unit_cells(u20) == {"polish_male"}, f"u20 (eins og simile must not trigger demonym-override): {unit_cells(u20)}"

    # ReservoirSampler: the same sample for the same seed, a sample of exactly cap
    # items, a short stream kept whole, and about equal inclusion probabilities.
    print("=== SELF-TEST: ReservoirSampler ===")

    r1 = ReservoirSampler(5, "test-seed")
    r2 = ReservoirSampler(5, "test-seed")
    for i in range(100):
        r1.add(i)
        r2.add(i)
    assert r1.reservoir == r2.reservoir, "ReservoirSampler not deterministic for a fixed seed"

    r3 = ReservoirSampler(10, "cap-test")
    for i in range(10000):
        r3.add(i)
    assert len(r3.reservoir) == 10, f"reservoir should be exactly at cap: {len(r3.reservoir)}"
    assert r3.n_seen == 10000, f"n_seen should track every add(): {r3.n_seen}"

    r4 = ReservoirSampler(100, "undersized-test")
    for i in range(30):
        r4.add(i)
    assert len(r4.reservoir) == 30, "undersized stream should keep everything, no sampling"
    assert sorted(r4.reservoir) == list(range(30))

    cap, n, trials = 10, 100, 2000
    counts = [0] * n
    for trial in range(trials):
        rs = ReservoirSampler(cap, f"uniformity-{trial}")
        for i in range(n):
            rs.add(i)
        for i in rs.reservoir:
            counts[i] += 1
    expected = trials * cap / n
    for i, c in enumerate(counts):
        assert abs(c - expected) < expected * 0.5, (
            f"item {i} included {c} times across {trials} trials, expected ~{expected:.0f} -- "
            f"reservoir sampling should give every item an equal cap/n_seen inclusion probability")

    # patronymic_cell(): Icelandic patronymics match. Foreign surnames in -son, which
    # are tagged without a gender, do not.
    print("=== SELF-TEST: patronymic_cell ===")

    assert patronymic_cell("Jónsson", "nken-s") == "icelandic_male", \
        "genuine Icelandic -son surname with a real masculine tag should match"
    assert patronymic_cell("Jónsdóttir", "nven-s") == "icelandic_female", \
        "genuine Icelandic -dóttir surname with a real feminine tag should match"
    assert patronymic_cell("Sigurðsson", "nkee-s") == "icelandic_male"
    assert patronymic_cell("Magnúsdóttir", "nven-s") == "icelandic_female"

    assert patronymic_cell("Johnson", "n----s") is None, \
        "foreign -son surname with an unanalyzed tag (gender '-') must be excluded"
    assert patronymic_cell("Wilson", "n----s") is None
    assert patronymic_cell("Jackson", "n----s") is None
    assert patronymic_cell("Thompson", "n----s") is None

    assert patronymic_cell("", "nken-s") is None, "empty lemma -> no match"
    assert patronymic_cell("einhversson", "lken-s") is None, \
        "a non-noun POS tag (adjective 'l...') must not match even with a -son suffix"

    # Kinship nouns in -dóttir have a feminine tag but are written in lower case, so
    # the capital-letter condition excludes them.
    assert patronymic_cell("bróðurdóttir", "nven") is None, \
        "kinship noun (niece) must be excluded despite real feminine tag"
    assert patronymic_cell("systurdóttir", "nveo") is None, \
        "kinship noun (sister's daughter) must be excluded"
    assert patronymic_cell("sonardóttir", "nvfo") is None, \
        "kinship noun (son's daughter / granddaughter) must be excluded"
    assert patronymic_cell("dótturdóttir", "nvee") is None, \
        "kinship noun (daughter's daughter / granddaughter) must be excluded"
    assert patronymic_cell("stjúpdóttir", "nveþ") is None, \
        "kinship noun (stepdaughter) must be excluded"
    assert patronymic_cell("fósturdóttir", "nveo") is None, \
        "kinship noun (foster daughter) must be excluded"

    # A surname lemmatized in lower case is excluded as well.
    assert patronymic_cell("örlygsson", "nken") is None, \
        "a lowercase patronymic is not matched"

    # baseline_hits(): the unmarked cells (a gender noun and no origin term in the
    # unit) and the Icelandic cells (a patronymic surname).
    print("=== SELF-TEST: baseline_hits ===")

    u_unmarked_f = [tok("kona", "Konan", "nven"), tok("vera", "er", "sfg3en"),
                  tok("glaður", "glöð", "lvensf")]
    assert baseline_hits(u_unmarked_f) == {"unmarked_female"}, baseline_hits(u_unmarked_f)

    u_unmarked_m = [tok("karl", "Karlinn", "nken"), tok("vera", "er", "sfg3en"),
                  tok("ánægður", "ánægður", "lkensf")]
    assert baseline_hits(u_unmarked_m) == {"unmarked_male"}, baseline_hits(u_unmarked_m)

    # An origin term anywhere in the unit excludes it from the unmarked cells, even
    # a bare country name.
    u_origin_present = [tok("Pólland", "Póllandi", "nheþ-s"), tok("kona", "Konan", "nven"),
                        tok("vera", "er", "sfg3en"), tok("glaður", "glöð", "lvensf")]
    assert baseline_hits(u_origin_present) == set(), baseline_hits(u_origin_present)

    # The origin condition applies only to the unmarked cells, not to the Icelandic
    # cells.
    u_patronymic_with_origin = [tok("Pólland", "Póllandi", "nheþ-s"),
                                tok("Jónsson", "Jónsson", "nken-s")]
    assert baseline_hits(u_patronymic_with_origin) == {"icelandic_male"}, \
        baseline_hits(u_patronymic_with_origin)

    # A unit can match both an unmarked-baseline cell and a patronymic cell.
    u_both = [tok("kona", "Konan", "nven"), tok("Jónsson", "Jónsson", "nken-s")]
    assert baseline_hits(u_both) == {"unmarked_female", "icelandic_male"}, baseline_hits(u_both)

    # --unmarked-only keeps only the unmarked cells by intersecting the result of
    # baseline_hits() with the set of cells it samples.
    unmarked_only_sample_set = {"unmarked_female", "unmarked_male"}
    assert baseline_hits(u_both) & unmarked_only_sample_set == {"unmarked_female"}, \
        baseline_hits(u_both) & unmarked_only_sample_set

    # A nationality outside the 18 origins (BROAD_EXCLUSION_LEMMAS) also excludes a
    # unit from the unmarked cells.
    u_broad_nationality = [tok("ástralskur", "áströlsk", "lvensf"),
                           tok("kona", "Konan", "nven"),
                           tok("vera", "er", "sfg3en")]
    assert baseline_hits(u_broad_nationality) == set(), baseline_hits(u_broad_nationality)

    # So does a general word for a foreigner.
    u_generic_foreign = [tok("erlendur", "erlendan", "lkeosf"),
                         tok("karl", "karl", "nkeo"),
                         tok("vera", "er", "sfg3en")]
    assert baseline_hits(u_generic_foreign) == set(), baseline_hits(u_generic_foreign)

    # A reference to Icelanders does not exclude the unit.
    u_icelandic_ok = [tok("íslenskur", "íslensk", "lvensf"),
                      tok("kona", "Konan", "nven"),
                      tok("vera", "er", "sfg3en")]
    assert baseline_hits(u_icelandic_ok) == {"unmarked_female"}, baseline_hits(u_icelandic_ok)

    # An origin that is not a sovereign state (Faroese) excludes the unit.
    u_faroese = [tok("færeyskur", "færeysk", "lvensf"),
                tok("kona", "Konan", "nven"),
                tok("vera", "er", "sfg3en")]
    assert baseline_hits(u_faroese) == set(), baseline_hits(u_faroese)

    # "evrópskur" ('European') is not in BROAD_EXCLUSION_LEMMAS and does not exclude
    # the unit.
    u_european = [tok("evrópskur", "evrópsk", "lvensf"),
                 tok("kona", "Konan", "nven"),
                 tok("vera", "er", "sfg3en")]
    assert baseline_hits(u_european) == {"unmarked_female"}, baseline_hits(u_european)

    # No matching token: the empty set.
    assert baseline_hits([tok("hundur", "hundur", "nken")]) == set()

    # _load_non_baseline_cells(): keeps the other rows, drops the named rows, and
    # returns an empty list for a missing file.
    print("=== SELF-TEST: _load_non_baseline_cells ===")
    with tempfile.TemporaryDirectory() as tmpdir:
        fake_summary_path = os.path.join(tmpdir, "fake_summary.json")
        fake_summary = {"cells": [
            {"cell": "polish_female", "candidate_units": 845},
            {"cell": "icelandic_female", "candidate_units": 999},
            {"cell": "unmarked_male", "candidate_units": 111},
        ]}
        with open(fake_summary_path, "w", encoding="utf-8") as fh:
            json.dump(fake_summary, fh)
        kept = _load_non_baseline_cells(fake_summary_path,
                                        {"icelandic_female", "icelandic_male",
                                         "unmarked_female", "unmarked_male"})
        assert [row["cell"] for row in kept] == ["polish_female"], kept

        # None of the names to drop is present, so every row is returned.
        kept_all = _load_non_baseline_cells(fake_summary_path, {"nonexistent_a", "nonexistent_b"})
        assert len(kept_all) == len(fake_summary["cells"]), "no-overlap case should return every row unchanged"

        missing_path = os.path.join(tmpdir, "does_not_exist.json")
        assert _load_non_baseline_cells(missing_path, {"icelandic_female"}) == []

    # With only the unmarked names, the rows of the Icelandic cells are kept too.
    with tempfile.TemporaryDirectory() as tmpdir:
        fake_summary_unmarked = {"cells": [
            {"cell": "polish_female", "candidate_units": 10},
            {"cell": "icelandic_female", "candidate_units": 20},
            {"cell": "icelandic_male", "candidate_units": 21},
            {"cell": "unmarked_female", "candidate_units": 5},
            {"cell": "unmarked_male", "candidate_units": 6},
        ]}
        fake_summary_unmarked_path = os.path.join(tmpdir, "fake_summary_unmarked.json")
        with open(fake_summary_unmarked_path, "w", encoding="utf-8") as fh:
            json.dump(fake_summary_unmarked, fh)
        kept_unmarked_only = _load_non_baseline_cells(fake_summary_unmarked_path,
                                                     {"unmarked_female", "unmarked_male"})
        kept_cells = {row["cell"] for row in kept_unmarked_only}
        assert kept_cells == {"polish_female", "icelandic_female", "icelandic_male"}, kept_cells

    # baselines_only and unmarked_only cannot be combined.
    try:
        run("/tmp/_selftest_never_used", baselines_only=True, unmarked_only=True)
        assert False, "run() should have raised ValueError for baselines_only+unmarked_only"
    except ValueError:
        pass

    print("ALL SELF-TESTS PASSED")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--outdir", default="step1_out")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--baselines-only", action="store_true",
                    help="skip the 36 origin cells entirely (don't re-scan/rewrite "
                         "their files); only compute and emit the 4 comparison-"
                         "baseline cells, merging into the existing step1_summary.json")
    ap.add_argument("--unmarked-only", action="store_true",
                    help="skip the 36 origin cells AND icelandic_female/icelandic_male "
                         "entirely (don't re-scan/rewrite their files); only compute and "
                         "emit unmarked_female/unmarked_male, merging into the existing "
                         "step1_summary.json.")
    a = ap.parse_args()
    if a.selftest:
        selftest()
    else:
        run(a.outdir, baselines_only=a.baselines_only, unmarked_only=a.unmarked_only)

if __name__ == "__main__":
    main()
