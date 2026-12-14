"""Phase 6 - performance evaluation.

Measures, on THIS machine:
  * primitive costs (hash, HMAC, ECC key generation, ECDH, AES-GCM) - the T_h, T_ecm ...
    numbers papers use for analytical cost tables;
  * computation cost per protocol step and per entity (SN, CH, BS), old vs enhanced;
  * communication cost: bytes per message and per handshake;
  * DoS cost: time for the BS to reject a fake request vs to serve a genuine one.

    python -m bench.benchmark            # writes bench/results/*.json|md|png
"""
from __future__ import annotations

import json
import os
import platform
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from iotauth.common.clock import ManualClock  # noqa: E402
from iotauth.common.crypto import ECKeyPair, H, MAC, aead_encrypt, random_bytes  # noqa: E402
from iotauth.common.errors import ProtocolError  # noqa: E402
from iotauth.common.wire import payload_size  # noqa: E402
from iotauth.enhanced_scheme import provision_enhanced_network  # noqa: E402
from iotauth.old_scheme import provision_old_network  # noqa: E402

RUNS = int(os.environ.get("BENCH_RUNS", "300"))
OUT = ROOT / "bench" / "results"


def timed(fn):
    t0 = time.perf_counter_ns()
    out = fn()
    return out, (time.perf_counter_ns() - t0) / 1000.0   # microseconds


def summary(samples):
    s = sorted(samples)
    return {"mean_us": statistics.fmean(s), "median_us": statistics.median(s),
            "p95_us": s[int(0.95 * (len(s) - 1))], "n": len(s)}


def bench_primitives():
    k, peer = random_bytes(32), ECKeyPair.generate()
    kp = ECKeyPair.generate()
    cases = {
        "SHA-256 hash (T_h)": lambda: H(b"x" * 64),
        "HMAC-SHA-256 (T_mac)": lambda: MAC(k, b"x" * 64),
        "ECC key generation r*G (T_ecm)": ECKeyPair.generate,
        "ECDH r*R (T_ecm)": lambda: kp.exchange(peer.public_bytes),
        "AES-256-GCM encrypt 32 B (T_aead)": lambda: aead_encrypt(k, b"x" * 32, b""),
    }
    res = {}
    for name, fn in cases.items():
        res[name] = summary([timed(fn)[1] for _ in range(RUNS)])
    return res


def bench_old():
    steps = {s: [] for s in ("SN: build O1", "CH: O1->O2", "BS: O2->O3", "CH: O3->O4", "SN: process O4")}
    sizes = {}
    for _ in range(RUNS):
        bs, chs, sns = provision_old_network(max_records=10**9)
        ch, sn = chs["CH-1"], sns["SN-1"]
        o1, t = timed(sn.start_join); steps["SN: build O1"].append(t)
        o2, t = timed(lambda: ch.on_o1(o1)); steps["CH: O1->O2"].append(t)
        o3, t = timed(lambda: bs.on_o2(o2)); steps["BS: O2->O3"].append(t)
        o4, t = timed(lambda: ch.on_o3(o3)); steps["CH: O3->O4"].append(t)
        _, t = timed(lambda: sn.on_o4(o4)); steps["SN: process O4"].append(t)
        sizes = {"O1": payload_size(o1), "O2": payload_size(o2), "O3": payload_size(o3), "O4": payload_size(o4)}
    return steps, sizes


def bench_enhanced():
    names = ("SN: build M1", "CH: M1->M2", "BS: M2->M3", "CH: M3->M4", "SN: M4->M5", "CH: verify M5")
    steps = {s: [] for s in names}
    sizes, reg = {}, []
    clock = ManualClock()
    bs, chs, sns = provision_enhanced_network(clock=clock)
    ch, sn = chs["CH-1"], sns["SN-1"]
    for i in range(RUNS):
        clock.advance(10)
        m1, t = timed(lambda: sn.start_auth("CH-1")); steps[names[0]].append(t)
        m2, t = timed(lambda: ch.on_m1(m1)); steps[names[1]].append(t)
        m3, t = timed(lambda: bs.on_m2(m2)); steps[names[2]].append(t)
        m4, t = timed(lambda: ch.on_m3(m3)); steps[names[3]].append(t)
        m5, t = timed(lambda: sn.on_m4(m4)); steps[names[4]].append(t)
        _, t = timed(lambda: ch.on_m5(m5)); steps[names[5]].append(t)
        sizes = {k: payload_size(v) for k, v in zip(("M1", "M2", "M3", "M4", "M5"), (m1, m2, m3, m4, m5))}
        kp = ECKeyPair.generate()
        reg.append(timed(lambda: bs.register(f"SN-X{i}", "SN", kp.public_bytes))[1])
    return steps, sizes, summary(reg)


def bench_dos():
    clock = ManualClock()
    bs, chs, sns = provision_enhanced_network(clock=clock)
    ch, sn = chs["CH-1"], sns["SN-1"]
    reject_replay, reject_forged = [], []
    clock.advance(10)
    m2 = ch.on_m1(sn.start_auth("CH-1"))
    bs.on_m2(m2)
    for _ in range(RUNS):
        t0 = time.perf_counter_ns()
        try:
            bs.on_m2(m2)
        except ProtocolError:
            reject_replay.append((time.perf_counter_ns() - t0) / 1000)
        forged = dict(m2, mac2=os.urandom(32))
        t0 = time.perf_counter_ns()
        try:
            bs.on_m2(forged)
        except ProtocolError:
            reject_forged.append((time.perf_counter_ns() - t0) / 1000)
    return {"BS rejects replayed M2": summary(reject_replay), "BS rejects forged M2": summary(reject_forged)}


def per_entity(steps):
    ent = {"SN": 0.0, "CH": 0.0, "BS": 0.0}
    for name, samples in steps.items():
        ent[name.split(":")[0]] += statistics.median(samples)
    return ent


def plot(results):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    BLUE, ORANGE, INK, INK2, GRID = "#257de0", "#f47230", "#191919", "#666666", "#e6e6e6"
    plt.rcParams.update({"font.size": 10, "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2,
                         "ytick.color": INK2, "axes.spines.top": False, "axes.spines.right": False})

    # ---- 1. computation per entity (median, ms)
    ents = ["SN", "CH", "BS"]
    old = [results["old"]["per_entity_us"][e] / 1000 for e in ents]
    new = [results["enhanced"]["per_entity_us"][e] / 1000 for e in ents]
    fig, ax = plt.subplots(figsize=(7, 3.8))
    x = range(len(ents))
    w = 0.36
    b1 = ax.bar([i - w / 2 - 0.01 for i in x], old, w, color=ORANGE, label="Old scheme")
    b2 = ax.bar([i + w / 2 + 0.01 for i in x], new, w, color=BLUE, label="Enhanced scheme")
    for bars, vals in ((b1, old), (b2, new)):
        for b, v in zip(bars, vals):
            ax.annotate(f"{v:.3f} ms", (b.get_x() + b.get_width() / 2, v), xytext=(0, 3),
                        textcoords="offset points", ha="center", fontsize=9, color=INK)
    ax.set_xticks(list(x), ["Sensor node", "Cluster head", "Base station"])
    ax.set_ylabel("Median computation per handshake (ms)")
    ax.yaxis.grid(True, color=GRID)
    ax.set_axisbelow(True)
    ax.set_ylim(0, max(old + new) * 1.35)          # headroom so the legend never touches a label
    ax.legend(frameon=False, loc="upper left", ncol=2)
    ax.set_title("Computation cost per entity (lower is cheaper)", loc="left", color=INK)
    fig.tight_layout()
    fig.savefig(OUT / "computation_per_entity.png", dpi=160)
    plt.close(fig)

    # ---- 2. communication: bytes per message, small multiples with a shared y axis
    fig, axes = plt.subplots(1, 2, figsize=(8, 3.6), sharey=True, gridspec_kw={"width_ratios": [4, 5]})
    for ax, key, colour, title in ((axes[0], "old", ORANGE, "Old scheme"), (axes[1], "enhanced", BLUE, "Enhanced scheme")):
        sizes = results[key]["message_bytes"]
        bars = ax.bar(list(sizes), list(sizes.values()), 0.6, color=colour)
        for b, v in zip(bars, sizes.values()):
            ax.annotate(f"{v} B", (b.get_x() + b.get_width() / 2, v), xytext=(0, 3), textcoords="offset points",
                        ha="center", fontsize=9, color=INK)
        ax.set_title(f"{title}: {sum(sizes.values())} B total", loc="left", color=INK)
        ax.yaxis.grid(True, color=GRID)
        ax.set_axisbelow(True)
    axes[0].set_ylabel("Payload bytes per message")
    fig.tight_layout()
    fig.savefig(OUT / "communication_per_message.png", dpi=160)
    plt.close(fig)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    old_steps, old_sizes = bench_old()
    new_steps, new_sizes, reg = bench_enhanced()
    results = {
        "machine": {"python": platform.python_version(), "platform": platform.platform(),
                    "processor": platform.processor() or platform.machine(), "runs": RUNS},
        "primitives_us": bench_primitives(),
        "old": {"steps_us": {k: summary(v) for k, v in old_steps.items()}, "message_bytes": old_sizes,
                "per_entity_us": per_entity(old_steps)},
        "enhanced": {"steps_us": {k: summary(v) for k, v in new_steps.items()}, "message_bytes": new_sizes,
                     "per_entity_us": per_entity(new_steps), "registration_us": reg},
        "dos_us": bench_dos(),
    }
    genuine = results["enhanced"]["steps_us"]["BS: M2->M3"]["median_us"]
    results["dos_us"]["BS serves genuine M2"] = results["enhanced"]["steps_us"]["BS: M2->M3"]
    (OUT / "results.json").write_text(json.dumps(results, indent=2))

    md = ["# Benchmark results (speed and size)\n",
          "How to read this file, in simple words:\n",
          "* **µs** = microsecond = one millionth of a second. 1000 µs = 1 ms.",
          "* **median** = the middle value of all runs (not disturbed by rare slow runs).",
          "* **p95** = 95% of runs were faster than this (shows the slow tail).",
          "* **SN / CH / BS** = sensor node / cluster head / base station.",
          "* **bytes** = how much data is sent over the radio. Fewer bytes = less battery used.",
          "* Times change from run to run, depending on how busy the computer is. Compare the RATIOS, not single numbers.\n",
          f"Machine: {results['machine']['platform']}, Python {results['machine']['python']}, "
          f"{RUNS} runs per measurement.\n",
          "## Primitive operations\n", "| Operation | median µs | p95 µs |", "|---|---|---|"]
    for k, v in results["primitives_us"].items():
        md.append(f"| {k} | {v['median_us']:.1f} | {v['p95_us']:.1f} |")
    for key, title in (("old", "Old scheme"), ("enhanced", "Enhanced scheme")):
        md += [f"\n## {title}: computation per step\n", "| Step | median µs | p95 µs |", "|---|---|---|"]
        for k, v in results[key]["steps_us"].items():
            md.append(f"| {k} | {v['median_us']:.1f} | {v['p95_us']:.1f} |")
        pe = results[key]["per_entity_us"]
        md.append(f"| **per entity** | SN {pe['SN']:.1f} · CH {pe['CH']:.1f} · BS {pe['BS']:.1f} | |")
        sz = results[key]["message_bytes"]
        md.append(f"\nMessage sizes (payload bytes): " + ", ".join(f"{k} = {v}" for k, v in sz.items())
                  + f", **total = {sum(sz.values())} B**")
    md.append(f"\nRegistration (BS side, per node): {results['enhanced']['registration_us']['median_us']:.1f} µs")
    md += ["\n## DoS: how much a fake request costs the base station, compared with a real one\n", "| Case | median µs |", "|---|---|"]
    for k, v in results["dos_us"].items():
        md.append(f"| {k} | {v['median_us']:.1f} |")
    md.append(f"\nA forged request costs the BS {results['dos_us']['BS rejects forged M2']['median_us'] / genuine:.0%} "
              "of a genuine one, and nothing is stored for it. This is why flooding the base station with fakes does not work.")
    (OUT / "results.md").write_text("\n".join(md) + "\n")
    plot(results)
    print("\n".join(md))


if __name__ == "__main__":
    main()
