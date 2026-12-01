#!/usr/bin/env python3
"""Draw the paper's figures from results/*.json and the corpus. No numbers are typed here."""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
import numpy as np
import pandas as pd

import common as c

# RogoLabs chart tokens: accent blues, slate for context, and one highlight. The highlight
# is teal, the same as on the talk's slides.
for _f in sorted((c.ROOT / "fonts").glob("Inter-*.ttf")):
    font_manager.fontManager.addfont(str(_f))
SURFACE, INK, INK2, MUTED = "#ffffff", "#0f172a", "#64748b", "#94a3b8"
GRID, AXIS = "#e2e8f0", "#cbd5e1"
BLUE, DEEP, HILITE = "#2563eb", "#1d4ed8", "#0e9384"
SERIES = [BLUE] * 5

plt.rcParams.update({
    "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE,
    "font.family": "sans-serif", "font.sans-serif": ["Inter", "Helvetica Neue", "Helvetica", "Arial", "DejaVu Sans"],
    "font.size": 9, "text.color": INK, "axes.labelcolor": INK2,
    "xtick.color": MUTED, "ytick.color": MUTED, "xtick.labelcolor": INK2, "ytick.labelcolor": INK2,
    "axes.edgecolor": AXIS, "axes.spines.top": False, "axes.spines.right": False,
    "axes.spines.left": False, "axes.grid": True, "axes.grid.axis": "y",
    "grid.color": GRID, "grid.linewidth": 0.6, "axes.axisbelow": True,
    "xtick.major.size": 0, "ytick.major.size": 0, "legend.frameon": False,
    "axes.titlesize": 10, "axes.titleweight": "bold", "axes.titlelocation": "left",
})


def thousands(ax, axis="y"):
    fmt = matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:,.0f}")
    (ax.yaxis if axis == "y" else ax.xaxis).set_major_formatter(fmt)


def save(fig, name):
    c.FIGURES.mkdir(exist_ok=True)
    fig.savefig(c.FIGURES / f"{name}.png", dpi=300, bbox_inches="tight")
    fig.savefig(c.FIGURES / f"{name}.pdf", bbox_inches="tight")
    plt.close(fig)


def fig_cumulative():
    df, a = c.records(), c.as_of()
    cy = a.year
    F = c.FIRST_2026
    fig, ax = plt.subplots(figsize=(6.5, 3.6))
    for y, col, lw in ((cy - 1, MUTED, 1.4), (cy, BLUE, 2.0)):
        d = df[df.year == y].groupby(df["pub"].dt.dayofyear).size()
        end = a.dayofyear if y == cy else 365
        d = d.reindex(range(1, end + 1), fill_value=0).cumsum()
        ax.plot(d.index, d.values, color=col, lw=lw, solid_capstyle="round")
        ax.annotate(f"{y}: {d.iloc[-1]:,.0f}" + (f" by {a.day} {a.strftime('%b')}" if y == cy else ""),
                    (d.index[-1], d.iloc[-1]), xytext=(4, 0) if y != cy else (-6, 6),
                    textcoords="offset points", ha="left" if y != cy else "right",
                    va="center" if y != cy else "bottom", color=INK, fontsize=8.5)
    ax.axhspan(F["lo90"], F["hi90"], color=HILITE, alpha=0.09, lw=0)
    ax.axhline(F["median"], color=HILITE, lw=1.4, ls=(0, (4, 3)))
    ax.text(4, F["median"] + 1500, f"FIRST median forecast, {F['median']:,}", color=INK, fontsize=8.5)
    ax.text(4, F["hi90"] - 5500, f"FIRST 90% interval, {F['lo90']:,} to {F['hi90']:,}",
            color=INK2, fontsize=8.5)
    ax.set_xlim(1, 400)
    ax.set_ylim(0, 130000)
    starts = pd.date_range(f"{cy}-01-01", f"{cy}-12-01", freq="MS")
    ax.set_xticks([d.dayofyear for d in starts])
    ax.set_xticklabels([d.strftime("%b") for d in starts])
    thousands(ax)
    ax.set_title(f"Cumulative CVEs published in {cy}, against the February forecast")
    save(fig, "fig1_cumulative")


def fig_replay():
    r = pd.read_csv(c.RESULTS / "a02_replay_long.csv")
    cy = c.as_of().year
    fig, ax = plt.subplots(figsize=(6.5, 3.6))
    rng = np.random.default_rng(3)
    for y, g in r.groupby("year"):
        col = HILITE if y == cy else BLUE
        x = y + rng.uniform(-0.22, 0.22, len(g))
        ax.scatter(x, g.ratio, s=14, color=col, alpha=0.75, lw=0.4, edgecolor=SURFACE, zorder=3)
    ax.axhline(1, color=AXIS, lw=1)
    ax.set_yscale("log")
    ax.set_yticks([0.5, 0.75, 1, 1.5, 2, 3])
    ax.set_yticklabels(["0.5x", "0.75x", "1x", "1.5x", "2x", "3x"])
    ax.yaxis.set_minor_locator(matplotlib.ticker.NullLocator())
    ax.set_xticks(range(int(r.year.min()), cy + 1))
    ax.set_xticklabels([f"'{str(y)[2:]}" for y in range(int(r.year.min()), cy + 1)])
    ax.set_ylabel("actual / forecast")
    a2 = c.load("a02_replay")
    ax.annotate(f"{cy}: every method low,\n{a2['window_ratio']['min']:.2f}x to {a2['window_ratio']['max']:.2f}x",
                (cy - 0.3, a2["window_ratio"]["median"]), xytext=(-70, 4), textcoords="offset points",
                fontsize=8.5, color=INK, ha="right", va="center")
    ax.annotate("2017", (2017, r[r.year == 2017].ratio.max()), xytext=(0, 6),
                textcoords="offset points", fontsize=8.5, ha="center", color=INK2)
    ax.set_title(f"The February forecast replayed: {a2['n_methods']} methods, one dot each")
    save(fig, "fig2_replay")


def fig_drivers():
    a3 = c.load("a03_decomposition")
    ser = a3["top5_series"]
    names = [k for k in ser if k != "all other CNAs"]
    s = c.monthly("2024-01")
    label = {"GitHub_M": "GitHub", "oracle": "Oracle", "microsoft": "Microsoft"}
    fig, axes = plt.subplots(2, 3, figsize=(6.5, 4.0), sharex=True)
    x = [p.to_timestamp() + pd.Timedelta(days=14) for p in s.index]   # mid-month
    for ax, k, col in zip(axes.flat, names + ["all other CNAs"], SERIES + [MUTED]):
        y = pd.Series(ser[k]).reindex([str(p) for p in s.index]).values / s.bd.values
        ax.plot(x, y, color=col, lw=1.8, solid_capstyle="round")
        ax.fill_between(x, 0, y, color=col, alpha=0.10, lw=0)
        ax.set_title(label.get(k, k), fontsize=9)
        ax.set_ylim(0, None)
        ax.axvline(pd.Timestamp(f"{c.as_of().year}-02-11"), color=AXIS, lw=1, ls=(0, (2, 2)))
        ax.xaxis.set_major_locator(matplotlib.dates.YearLocator())
        ax.xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%Y"))
        thousands(ax)
    fig.suptitle("CVEs published per business day, by CNA. Each panel has its own scale",
                 x=0.01, ha="left", fontsize=10, fontweight="bold")
    fig.tight_layout()
    save(fig, "fig3_drivers")



if __name__ == "__main__":
    fig_cumulative()
    fig_replay()
    fig_drivers()
    print("figures written to", c.FIGURES)
