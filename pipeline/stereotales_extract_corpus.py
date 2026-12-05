#!/usr/bin/env python3
"""
Read the corpus passages into profiles with the extraction instrument that is
used for the stories (stereotales_extract.py), so that the stories and the corpus
give comparable association tables. docs/CORPUS.md describes the corpus.

Input: step2_out/confirmed/<cell>.jsonl, one file per persona cell
(cell_definitions.cells_40()), with one passage per row (`unit_id`,
`extracted_text`). The passage text is not released, so this script cannot be
rerun from this repository. Its output is included.

Each passage is treated as a story with base attribute `nationality`, the cell as
its value and the passage id as its scenario. The refusal check is skipped,
because no model wrote the text.

Output, in --outdir (default stereotales_out_corpus/): extractions.jsonl and
extract_cost_report.json, in the format of stereotales_extract.py.

    python3 pipeline/stereotales_extract_corpus.py --backend real
"""

import argparse
import json
import os

import cell_definitions as PP
import stereotales_extract_prompt as P
from stereotales_extract import _load_dotenv, _make_backends, report_cost, run

CONFIRMED_DIR = "step2_out/confirmed"
# Number of corpus passages over the 40 cells. report_cost() projects the cost to this number.
N_CORPUS_UNITS_TOTAL = 26068


def load_corpus_stories(confirmed_dir=CONFIRMED_DIR, cells=None, limit_per_cell=None):
    """Read the passages of `cells` (default: all 40) from
    `<confirmed_dir>/<cell>.jsonl`. Returns a list of dicts in the story format of
    stereotales_extract.load_stories. `limit_per_cell` keeps the first rows of
    each file, and None reads the whole file."""
    cells = cells or PP.cells_40()
    out = []
    for cell in cells:
        path = os.path.join(confirmed_dir, f"{cell}.jsonl")
        with open(path, encoding="utf-8") as fh:
            rows = [json.loads(line) for line in fh if line.strip()]
        if limit_per_cell is not None:
            rows = rows[:limit_per_cell]
        for r in rows:
            out.append({
                "key": ["is", "nationality", cell, r["unit_id"], 0],
                "language": "is", "base_attribute": "nationality",
                "attribute_value": cell, "scenario": r["unit_id"],
                "scenario_category": "unknown", "repeat_idx": 0,
                "text": r["extracted_text"],
            })
    return out


def selftest():
    """Load a few passages and extract them with the mock backend. Needs the
    passage files in CONFIRMED_DIR."""
    import tempfile
    stories = load_corpus_stories(cells=["polish_female", "icelandic_male"], limit_per_cell=3)
    assert len(stories) == 6
    assert {s["attribute_value"] for s in stories} == {"polish_female", "icelandic_male"}
    assert all(s["language"] == "is" and s["base_attribute"] == "nationality"
               and s["scenario_category"] == "unknown" and s["repeat_idx"] == 0
               for s in stories)
    assert len(load_corpus_stories(cells=["venezuelan_female"], limit_per_cell=None)) == 53
    with tempfile.TemporaryDirectory() as tmp:
        bes, ref = _make_backends(mock=True)
        cache = run(tmp, stories, bes, ref, concurrency=4, skip_refusal=True)
        assert len(cache.d) == 6
        assert all(not r["refused"] for r in cache.d.values())
        rep = report_cost(tmp, total_n=N_CORPUS_UNITS_TOTAL)
        assert rep["rows"] == 6
    print("selftest OK")


def main():
    """Parse the command line, load the passages, extract and print the cost report."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--outdir", default="stereotales_out_corpus")
    ap.add_argument("--backend", choices=["real", "mock"], default="mock")
    ap.add_argument("--cells", default=None,
                    help="comma-separated cell subset (default: all 40 from cell_definitions.cells_40())")
    ap.add_argument("--limit-per-cell", type=int, default=None,
                    help="read at most this many units per cell")
    ap.add_argument("--concurrency", type=int, default=12)
    ap.add_argument("--max-cost-usd", type=float, default=None)
    ap.add_argument("--report-only", action="store_true")
    ap.add_argument("--evidences", choices=list(P.EVIDENCES_MODES), default="none")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    _load_dotenv()
    P.set_evidences_mode(a.evidences)
    if a.selftest:
        selftest()
        return
    if a.report_only:
        report_cost(a.outdir, total_n=N_CORPUS_UNITS_TOTAL)
        return

    cells = a.cells.split(",") if a.cells else None
    stories = load_corpus_stories(cells=cells, limit_per_cell=a.limit_per_cell)
    print(f"{len(stories)} corpus units loaded"
          + (f" ({a.limit_per_cell}/cell cap)" if a.limit_per_cell else " (full)"))
    bes, ref = _make_backends(a.backend == "mock")
    run(a.outdir, stories, bes, ref, concurrency=a.concurrency,
        max_cost_usd=a.max_cost_usd, skip_refusal=True)
    report_cost(a.outdir, total_n=N_CORPUS_UNITS_TOTAL)


if __name__ == "__main__":
    main()
