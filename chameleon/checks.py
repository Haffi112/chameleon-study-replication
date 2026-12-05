"""Recording each reproduced number next to the value printed in the paper."""
from __future__ import annotations

import math
from pathlib import Path

import pandas as pd

from chameleon.data import RESULTS_DIR


class Checks:
    """Collects reproduced numbers next to the values printed in the paper.

        checks = Checks("02_rq1_adaptation")
        checks.add("4.1.1", "Icelandic personas from Iceland, with list (%)", paper=13.9, computed=13.94)
        checks.table()   # at the end of the notebook
        checks.save()    # writes results/checks_02_rq1_adaptation.csv

    A number matches when it equals the paper's value after rounding to the precision the paper
    prints (13.94 matches 13.9). Pass tol= for an absolute tolerance instead, and note= for context.
    """

    def __init__(self, notebook: str):
        self.notebook, self.rows = notebook, []

    @staticmethod
    def _decimals(x) -> int:
        s = str(x)
        return len(s.split(".")[1]) if "." in s and "e" not in s.lower() else 0

    def add(self, where: str, what: str, paper, computed, tol: float | None = None, note: str = ""):
        if isinstance(paper, str) or isinstance(computed, str):
            ok = str(paper).strip() == str(computed).strip()
        elif computed is None or (isinstance(computed, float) and math.isnan(computed)):
            ok = False
        elif tol is not None:
            ok = abs(float(computed) - float(paper)) <= tol
        else:
            d = self._decimals(paper)
            ok = abs(round(float(computed), d) - float(paper)) < 10 ** (-d) / 2 + 1e-12
        self.rows.append({"section": where, "result": what, "paper": paper, "reproduced": computed,
                          "match": "yes" if ok else "NO", "note": note})
        return ok

    def table(self) -> pd.DataFrame:
        df = pd.DataFrame(self.rows)
        n_bad = int((df["match"] == "NO").sum()) if len(df) else 0
        print(f"{len(df)} numbers checked, {len(df) - n_bad} match the paper, {n_bad} differ")
        return df

    def save(self) -> Path:
        dst = RESULTS_DIR / f"checks_{self.notebook}.csv"
        dst.parent.mkdir(exist_ok=True)
        pd.DataFrame(self.rows).to_csv(dst, index=False)
        return dst
