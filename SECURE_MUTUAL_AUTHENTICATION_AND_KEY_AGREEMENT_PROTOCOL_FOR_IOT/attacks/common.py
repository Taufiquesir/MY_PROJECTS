"""Shared helpers for the attack scripts."""
from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:      # allow `python attacks/replay.py` without installing
    sys.path.insert(0, str(ROOT / "src"))

from iotauth.common.errors import ProtocolError  # noqa: E402

SUCCESS = "SUCCESS"   # the attack worked (bad for the defender)
BLOCKED = "BLOCKED"   # every attempt was rejected


@dataclass
class AttackResult:
    attack: str
    scheme: str
    outcome: str
    details: list[str] = field(default_factory=list)

    def log(self, line: str) -> None:
        self.details.append(line)

    def show(self) -> None:
        colour = "\033[91m" if self.outcome == SUCCESS else "\033[92m"
        print(f"[{self.scheme:8}] {self.attack:<38} {colour}{self.outcome}\033[0m")
        for d in self.details:
            print(f"           - {d}")


def try_step(res: AttackResult, label: str, fn) -> bool:
    """Run one attacker attempt. Returns True if the victim ACCEPTED it."""
    try:
        fn()
    except (ProtocolError, ValueError) as exc:
        reason = getattr(exc, "reason", type(exc).__name__)
        res.log(f"{label}: rejected ({reason})")
        return False
    res.log(f"{label}: ACCEPTED")
    return True


def main(module) -> None:
    for r in (module.attack_old(), module.attack_enhanced()):
        r.show()
