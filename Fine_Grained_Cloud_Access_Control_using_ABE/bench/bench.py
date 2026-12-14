"""Phase 5: performance evaluation. Writes CSV files to bench/results/.

Experiments (every point is the mean of REPEATS runs; the std is recorded as well):

  E1 vary_levels      k = 1..10 hierarchy levels; the base policy has 10 attributes and every
                      higher level adds one attribute. EH-CP-ABE (1 ciphertext) vs BSW07 (k
                      ciphertexts). Measures encrypt time, decrypt time (top user) and ABE size.
  E2 vary_attributes  n = 5..50 policy attributes, k = 3 levels. Same measurements.
  E3 setup_keygen     Setup, and KeyGen for 5..50 attributes.
  E4 extension        Adding one new top level to a k-level ciphertext: extension vs encrypting
                      everything again from scratch. Also the "tighten" minor update.

Usage:  PYTHONPATH=src python bench/bench.py [--repeats 5] [--quick]
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import platform
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from baseline import cpabe_bsw07 as bsw  # noqa: E402
from ehcpabe import (decrypt, encrypt, extend_external, extend_internal_graft,  # noqa: E402
                     get_group, keygen, setup)

RESULTS = ROOT / "bench" / "results"
FILE_BYTES = 1024          # each level's file; small so that the ABE cost dominates


def hier_policy(n_attrs: int, k: int) -> tuple[str, list[str]]:
    """Nested chain: L_k = AND(a1..a_base); L_{i} = AND(L_{i+1}, x_i). Total attrs = n_attrs."""
    base = n_attrs - (k - 1)
    if base < 1:
        raise ValueError("need n_attrs >= k")
    attrs = [f"a{i}" for i in range(base)]
    pol = f"@l{k}({' and '.join(attrs)})"
    for lvl in range(k - 1, 0, -1):
        extra = f"x{lvl}"
        attrs.append(extra)
        pol = f"@l{lvl}({pol} and {extra})"
    return pol, attrs


def timed(fn, repeats: int):
    times, out = [], None
    for _ in range(repeats):
        t0 = time.perf_counter()
        out = fn()
        times.append((time.perf_counter() - t0) * 1000)
    return statistics.mean(times), (statistics.stdev(times) if len(times) > 1 else 0.0), out


def compare(pk, msk, n_attrs: int, k: int, repeats: int) -> dict:
    pol, attrs = hier_policy(n_attrs, k)
    files = {f"l{i}": os.urandom(FILE_BYTES) for i in range(1, k + 1)}
    sk = keygen(pk, msk, attrs)                      # top user: can read every level

    e_m, e_s, (ct, _) = timed(lambda: encrypt(pk, pol, files), repeats)
    b_m, b_s, bcts = timed(lambda: bsw.encrypt_files(pk, pol, files), repeats)
    d_m, d_s, out = timed(lambda: decrypt(sk, ct), repeats)
    bd_m, bd_s, bout = timed(lambda: bsw.decrypt_files(sk, bcts), repeats)
    assert out == files and bout == files, "correctness failure in benchmark"
    ours = ct.size_breakdown()["abe_overhead"]
    base = sum(c.size_breakdown()["abe_overhead"] for c in bcts.values())
    return {"n_attrs": n_attrs, "levels": k, "leaves_eh": len(ct.leaves),
            "leaves_bsw": sum(len(c.leaves) for c in bcts.values()),
            "enc_eh_ms": e_m, "enc_eh_sd": e_s, "enc_bsw_ms": b_m, "enc_bsw_sd": b_s,
            "dec_eh_ms": d_m, "dec_eh_sd": d_s, "dec_bsw_ms": bd_m, "dec_bsw_sd": bd_s,
            "size_eh_B": ours, "size_bsw_B": base}


def write_csv(name: str, rows: list[dict]) -> None:
    path = RESULTS / f"{name}.csv"
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        for r in rows:
            w.writerow({k: (round(v, 3) if isinstance(v, float) else v) for k, v in r.items()})
    print(f"  wrote {path.relative_to(ROOT)}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repeats", type=int, default=5)
    ap.add_argument("--quick", action="store_true", help="fewer points, 2 repeats")
    args = ap.parse_args()
    reps = 2 if args.quick else args.repeats
    RESULTS.mkdir(parents=True, exist_ok=True)
    grp = get_group()
    print(f"backend={grp.name}  repeats={reps}")

    t_setup, sd_setup, (pk, msk) = timed(setup, reps)

    print("E1: vary levels")
    ks = [1, 2, 3, 5, 7, 10] if args.quick else list(range(1, 11))
    write_csv("vary_levels", [compare(pk, msk, 10 + k - 1, k, reps) for k in ks])

    print("E2: vary attributes")
    ns = [5, 20, 50] if args.quick else [5, 10, 20, 30, 40, 50]
    write_csv("vary_attributes", [compare(pk, msk, n, 3, reps) for n in ns])

    print("E3: setup + keygen")
    rows = []
    for n in ns:
        attrs = [f"a{i}" for i in range(n)]
        m, s, _ = timed(lambda: keygen(pk, msk, attrs), reps)
        rows.append({"n_attrs": n, "keygen_ms": m, "keygen_sd": s,
                     "setup_ms": t_setup, "setup_sd": sd_setup,
                     "sk_bytes": grp.G2_BYTES + n * (grp.G1_BYTES + grp.G2_BYTES)})
    write_csv("setup_keygen", rows)

    print("E4: extension vs re-encryption")
    rows = []
    for k in ks:
        pol, attrs = hier_policy(10 + k - 1, k)
        files = {f"l{i}": os.urandom(FILE_BYTES) for i in range(1, k + 1)}
        ct, st = encrypt(pk, pol, files)
        new_file = os.urandom(FILE_BYTES)
        ext_m, ext_s, (ct2, _, _) = timed(
            lambda: extend_external(pk, ct, st, "board", "audit", new_file), reps)
        new_pol = f"@audit({pol} and board)"
        re_m, re_s, _ = timed(lambda: encrypt(pk, new_pol, {**files, "audit": new_file}), reps)
        gate = ct.tree.transport_nodes()["l1"]          # tighten the TOP gate (worst case)
        tig_m, tig_s, (ct3, _, rep) = timed(
            lambda: extend_internal_graft(pk, ct, st, gate.id, "hipaa", tighten=True), reps)
        sk = keygen(pk, msk, attrs + ["board", "hipaa"])
        assert set(decrypt(sk, ct2)) == set(files) | {"audit"}
        assert set(decrypt(sk, ct3)) == set(files)
        rows.append({"levels": k, "extend_external_ms": ext_m, "extend_external_sd": ext_s,
                     "reencrypt_all_ms": re_m, "reencrypt_all_sd": re_s,
                     "tighten_top_ms": tig_m, "tighten_top_sd": tig_s,
                     "tighten_refreshed_leaves": rep.refreshed_leaves,
                     "tighten_rewrapped_levels": len(rep.rewrapped_levels)})
    write_csv("extension", rows)

    env = {"backend": grp.name, "python": platform.python_version(),
           "machine": platform.machine(), "processor": platform.processor() or "unknown",
           "cpu_count": os.cpu_count(), "repeats": reps, "file_bytes_per_level": FILE_BYTES,
           "date": time.strftime("%Y-%m-%d")}
    try:
        with open("/proc/cpuinfo") as f:
            env["cpu_model"] = next(l.split(":", 1)[1].strip() for l in f if "model name" in l)
    except (OSError, StopIteration):
        pass
    (RESULTS / "environment.json").write_text(json.dumps(env, indent=1))
    print("  wrote bench/results/environment.json")


if __name__ == "__main__":
    main()
