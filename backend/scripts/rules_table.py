"""Write docs/rules.md, the rule table of the report, from knowledge/rules.yaml.

    python scripts/rules_table.py
"""

from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from starlight.core import KnowledgeBase, Rule
from starlight.lexicon import KNOWLEDGE_DIR

OUT = Path(__file__).resolve().parents[2] / "docs" / "rules.md"


def cell(text: str) -> str:
    return " ".join(text.split()).replace("|", "\\|")


def conclusions(rule: Rule) -> str:
    return "; ".join(f"`({' '.join(map(str, a.pattern))})`" for a in rule.actions
                     if a.kind == "assert")


def table(kb: KnowledgeBase) -> str:
    rules = list(kb)
    numbers = {r.id.rstrip("abcde").split(".")[0] for r in rules}
    status = Counter(r.status for r in rules)
    lines = ["# Rule table", "",
             "Generated from `backend/knowledge/rules.yaml` by `backend/scripts/rules_table.py`.",
             "", f"{len(rules)} rules under {len(numbers)} numbers (R14, R47–R50 and R54 have "
             "lettered variants, R16 has sub-goals). Status: "
             + ", ".join(f"{n} {s}" for s, n in status.items()) + ".", ""]
    for group in kb.groups:
        members = [r for r in rules if r.group == group]
        lines += [f"## {group} ({len(members)})", "",
                  "| ID | Name | Priority | IF | THEN | Follow-up |", "|---|---|---:|---|---|---|"]
        for r in members:
            when = "<br>".join(f"`{cell(c.describe({}))}`" for c in r.conditions)
            lines.append(f"| {r.id} | {cell(r.name)} | {r.priority} | {when} | "
                         f"{cell(conclusions(r))} | {cell(r.followup or '')} |")
        lines.append("")
    return "\n".join(lines)


if __name__ == "__main__":
    OUT.write_text(table(KnowledgeBase.load(KNOWLEDGE_DIR)), encoding="utf-8")
    print(f"→ {OUT}")
