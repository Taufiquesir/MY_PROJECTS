"""Turn bench/results/*.csv into PNG plots and a Markdown results table (results.md)."""
from __future__ import annotations

import csv
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

RES = Path(__file__).resolve().parent / "results"

# Validated categorical palette (slot 1 blue, slot 2 orange). Ink, grid and axis are recessive.
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
INK, INK2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"


def load(name: str) -> list[dict]:
    with (RES / f"{name}.csv").open() as f:
        return [{k: float(v) for k, v in r.items()} for r in csv.DictReader(f)]


def style(ax, title: str, xlabel: str, ylabel: str) -> None:
    ax.set_title(title, loc="left", fontsize=12, color=INK, pad=12)
    ax.set_xlabel(xlabel, color=INK2)
    ax.set_ylabel(ylabel, color=INK2)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(AXIS)
    ax.tick_params(colors=INK2)
    ax.set_ylim(bottom=0)


def series(ax, xs, ys, sds, color, marker, label):
    ax.errorbar(xs, ys, yerr=sds, color=color, linewidth=2, marker=marker, markersize=7,
                markeredgecolor="white", markeredgewidth=1.5, capsize=0, elinewidth=1)
    # direct label at the line end (identity is never carried by colour alone)
    ax.annotate(f"{label}  {ys[-1]:.0f}", (xs[-1], ys[-1]), xytext=(8, 0),
                textcoords="offset points", va="center", color=INK, fontsize=10)


def two_series_plot(rows, x, a, b, fname, title, xlabel, ylabel, unit_sd=True):
    fig, ax = plt.subplots(figsize=(7.5, 4.2), dpi=130)
    xs = [r[x] for r in rows]
    series(ax, xs, [r[f"{a}_ms" if unit_sd else a] for r in rows],
           [r.get(f"{a}_sd", 0) for r in rows], BLUE, "o", "EH-CP-ABE")
    series(ax, xs, [r[f"{b}_ms" if unit_sd else b] for r in rows],
           [r.get(f"{b}_sd", 0) for r in rows], ORANGE, "s", "BSW07 per file")
    style(ax, title, xlabel, ylabel)
    ax.set_xticks(xs)
    ax.set_xlim(min(xs) - 0.5, max(xs) + (max(xs) - min(xs)) * 0.28)
    fig.tight_layout()
    fig.savefig(RES / fname)
    plt.close(fig)


def main() -> None:
    lv, at, ext, kg = load("vary_levels"), load("vary_attributes"), load("extension"), \
        load("setup_keygen")

    two_series_plot(lv, "levels", "enc_eh", "enc_bsw", "enc_vs_levels.png",
                    "Encryption time vs number of hierarchy levels (base policy: 10 attributes)",
                    "hierarchy levels k", "encrypt time (ms)")
    two_series_plot(lv, "levels", "dec_eh", "dec_bsw", "dec_vs_levels.png",
                    "Decryption time vs levels (user entitled to every level)",
                    "hierarchy levels k", "decrypt time (ms)")
    two_series_plot(lv, "levels", "size_eh_B", "size_bsw_B", "size_vs_levels.png",
                    "ABE ciphertext overhead vs levels (file bodies excluded)",
                    "hierarchy levels k", "bytes", unit_sd=False)
    two_series_plot(at, "n_attrs", "enc_eh", "enc_bsw", "enc_vs_attributes.png",
                    "Encryption time vs number of policy attributes (3 levels)",
                    "attributes in policy n", "encrypt time (ms)")
    two_series_plot(at, "n_attrs", "dec_eh", "dec_bsw", "dec_vs_attributes.png",
                    "Decryption time vs number of policy attributes (3 levels)",
                    "attributes in policy n", "decrypt time (ms)")

    # extension: three strategies to add/modify one level, one axis (ms)
    fig, ax = plt.subplots(figsize=(7.5, 4.2), dpi=130)
    xs = [r["levels"] for r in ext]
    series(ax, xs, [r["reencrypt_all_ms"] for r in ext], [r["reencrypt_all_sd"] for r in ext],
           ORANGE, "s", "re-encrypt everything")
    series(ax, xs, [r["tighten_top_ms"] for r in ext], [r["tighten_top_sd"] for r in ext],
           AQUA, "^", "tighten top gate (worst case)")
    series(ax, xs, [r["extend_external_ms"] for r in ext], [r["extend_external_sd"] for r in ext],
           BLUE, "o", "external extension")
    style(ax, "Cost of changing a k-level ciphertext's policy",
          "existing hierarchy levels k", "time (ms)")
    ax.set_xticks(xs)
    ax.set_xlim(0.5, 10 + 9 * 0.45)
    fig.tight_layout()
    fig.savefig(RES / "extension.png")
    plt.close(fig)

    # ---------------------------------------------------------------- markdown table
    env = json.loads((RES / "environment.json").read_text())
    md = [f"Environment: {env.get('cpu_model', env['processor'])}, Python {env['python']}, "
          f"backend `{env['backend']}`, mean of {env['repeats']} runs, "
          f"{env['file_bytes_per_level']} B file per level, {env['date']}.", "",
          "### Varying hierarchy levels (base policy 10 attributes, +1 attribute per level)", "",
          "| k | leaves EH / BSW | Enc EH (ms) | Enc BSW (ms) | speed-up | Dec EH (ms) | "
          "Dec BSW (ms) | speed-up | Size EH (B) | Size BSW (B) | saved |",
          "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in lv:
        md.append(f"| {r['levels']:.0f} | {r['leaves_eh']:.0f} / {r['leaves_bsw']:.0f} | "
                  f"{r['enc_eh_ms']:.1f} | {r['enc_bsw_ms']:.1f} | "
                  f"{r['enc_bsw_ms'] / r['enc_eh_ms']:.2f}× | {r['dec_eh_ms']:.1f} | "
                  f"{r['dec_bsw_ms']:.1f} | {r['dec_bsw_ms'] / r['dec_eh_ms']:.2f}× | "
                  f"{r['size_eh_B']:.0f} | {r['size_bsw_B']:.0f} | "
                  f"{100 * (1 - r['size_eh_B'] / r['size_bsw_B']):.1f}% |")
    md += ["", "### Varying policy attributes (3 levels)", "",
           "| n | Enc EH (ms) | Enc BSW (ms) | speed-up | Dec EH (ms) | Dec BSW (ms) | "
           "speed-up | Size EH (B) | Size BSW (B) | saved |",
           "|---|---|---|---|---|---|---|---|---|---|"]
    for r in at:
        md.append(f"| {r['n_attrs']:.0f} | {r['enc_eh_ms']:.1f} | {r['enc_bsw_ms']:.1f} | "
                  f"{r['enc_bsw_ms'] / r['enc_eh_ms']:.2f}× | {r['dec_eh_ms']:.1f} | "
                  f"{r['dec_bsw_ms']:.1f} | {r['dec_bsw_ms'] / r['dec_eh_ms']:.2f}× | "
                  f"{r['size_eh_B']:.0f} | {r['size_bsw_B']:.0f} | "
                  f"{100 * (1 - r['size_eh_B'] / r['size_bsw_B']):.1f}% |")
    md += ["", "### Setup and KeyGen", "", f"Setup: {kg[0]['setup_ms']:.2f} ms.", "",
           "| attributes | KeyGen (ms) | key size (B) |", "|---|---|---|"]
    for r in kg:
        md.append(f"| {r['n_attrs']:.0f} | {r['keygen_ms']:.1f} | {r['sk_bytes']:.0f} |")
    md += ["", "### Extension vs re-encryption (adding one new top level)", "",
           "| k | external ext. (ms) | re-encrypt all (ms) | speed-up | tighten top gate (ms) | "
           "leaves refreshed | DEKs re-wrapped |", "|---|---|---|---|---|---|---|"]
    for r in ext:
        md.append(f"| {r['levels']:.0f} | {r['extend_external_ms']:.2f} | "
                  f"{r['reencrypt_all_ms']:.1f} | "
                  f"{r['reencrypt_all_ms'] / r['extend_external_ms']:.1f}× | "
                  f"{r['tighten_top_ms']:.1f} | {r['tighten_refreshed_leaves']:.0f} | "
                  f"{r['tighten_rewrapped_levels']:.0f} |")
    (RES / "results.md").write_text("\n".join(md) + "\n")
    print("wrote plots + bench/results/results.md")


if __name__ == "__main__":
    main()
