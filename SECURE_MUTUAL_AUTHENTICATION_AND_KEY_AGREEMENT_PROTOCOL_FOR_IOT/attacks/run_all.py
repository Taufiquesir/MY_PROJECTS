"""Run every attack against both schemes, print a table, save results.

    python -m attacks.run_all
"""
import json
import sys
from pathlib import Path

from attacks import dos, forward_secrecy, impersonation, mitm, no_mutual_auth, replay
from attacks.common import ROOT

MODULES = [replay, impersonation, dos, mitm, no_mutual_auth, forward_secrecy]


def run() -> list:
    results = []
    for mod in MODULES:
        for r in (mod.attack_old(), mod.attack_enhanced()):
            r.show()
            results.append(r)
    return results


def write_table(results, path: Path) -> str:
    by = {}
    for r in results:
        by.setdefault(r.attack, {})[r.scheme] = r.outcome
    lines = ["# Attack results", "",
             "Each attack was run against both protocols.",
             "**SUCCESS** means the attacker won (bad). **BLOCKED** means the protocol stopped the attack (good).",
             "Re-create this file with `make attacks`. The detailed steps of every attack are in `attack_results.json`.", "",
             "| Attack | Old scheme | Enhanced scheme |", "|---|---|---|"]
    for attack, o in by.items():
        lines.append(f"| {attack} | {o['old']} | {o['enhanced']} |")
    table = "\n".join(lines)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(table + "\n")
    (path.with_suffix(".json")).write_text(json.dumps([r.__dict__ for r in results], indent=2))
    return table


if __name__ == "__main__":
    res = run()
    print()
    print(write_table(res, ROOT / "attacks" / "results" / "attack_results.md"))
    ok = all((r.outcome == "SUCCESS") == (r.scheme == "old") for r in res)
    sys.exit(0 if ok else 1)
