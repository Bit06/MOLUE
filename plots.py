"""Turn results/scores.json into figures and results/summary.md."""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from experiments import ASSUMPTIONS, STEPS, TROUBLE, VOLUME

OUT = Path(__file__).parent / "results"
BLUE, ORANGE, AQUA, GREY = "#257de0", "#f47230", "#00b894", "#9a9a9a"
INK, SOFT = "#191919", "#666666"
plt.rcParams.update({
    "font.family": ["Segoe UI", "DejaVu Sans"], "font.size": 10, "text.color": INK,
    "axes.edgecolor": "#cccccc", "axes.labelcolor": SOFT, "xtick.color": SOFT,
    "ytick.color": SOFT, "axes.spines.top": False, "axes.spines.right": False,
    "grid.color": "#ececec", "axes.axisbelow": True, "axes.titlelocation": "left",
    "axes.titleweight": "bold", "axes.titlesize": 11, "figure.facecolor": "white"})

rows = json.loads((OUT / "scores.json").read_text())
data = defaultdict(dict)                      # (condition, variant) -> seed -> scores
for r in rows:
    data[r["condition"], r["variant"]][r["seed"]] = r
SEEDS = sorted({r["seed"] for r in rows})
# Two-sided 95% Student t values for the seed counts in use.
T95 = {3: 4.303, 10: 2.262, 20: 2.093, 30: 2.045}.get(len(SEEDS), 1.96)


def values(cond, variant, metric):
    return np.array([data[cond, variant][s][metric] for s in SEEDS]) * 100


def mean_ci(x):
    return x.mean(), T95 * x.std(ddof=1) / np.sqrt(len(x))


def save(fig, name):
    for ext in ("png", "pdf"):
        fig.savefig(OUT / f"{name}.{ext}", dpi=170, bbox_inches="tight")
    plt.close(fig)


def ablation():
    bars = [("naive", "Simplest design: whole files, oldest first"),
            ("naive + delta", "  + send only changed chunks"),
            ("naive + resume", "  + resume where it stopped"),
            ("naive + scheduler", "  + MOLUE scheduler"),
            ("molue - resume", "MOLUE without resume"),
            ("molue - delta", "MOLUE without changed-chunks"),
            ("molue", "MOLUE, all three")]
    fig, ax = plt.subplots(figsize=(8.6, 3.9))
    for i, (key, _) in enumerate(bars):
        m, ci = mean_ci(values("default", key, "value"))
        ax.barh(i, m, height=0.58, color=BLUE if key == "molue" else GREY, xerr=ci,
                error_kw=dict(ecolor=INK, lw=1, capsize=2))
        ax.text(m + ci + 1.2, i, f"{m:.1f}%", va="center", fontsize=9.5)
    ax.set_yticks(range(len(bars)), [b[1] for b in bars], color=INK)
    ax.invert_yaxis()
    ax.set_xlim(0, 110)
    ax.set_xlabel(f"Share of content value delivered before its deadline "
                  f"(mean and 95% CI, {len(SEEDS)} simulated 3-week runs)")
    ax.set_title("Which part of the protocol does the work?")
    ax.grid(axis="x")
    ax.tick_params(length=0)
    save(fig, "1_ablation")


def ends(metric, variant, minus=None):
    """(name, low, high) for each assumption. An end that equals the default uses the default."""
    for name in ASSUMPTIONS:
        pair = []
        for end in ("low", "high"):
            c = f"{name} | {end}"
            c = c if (c, variant) in data else "default"
            x = values(c, variant, metric)
            pair.append(mean_ci(x if minus is None else x - values(c, minus, metric)))
        yield name, *pair


def design():
    """Each improvement on its own, then all four together."""
    names = {"first design": "First design", "first + better placement": "+ 2 in 3 receivers at bus stops",
             "first + smaller videos": "+ 60 MB videos, not 200 MB",
             "first + exams released earlier": "+ exams released 4 days ahead",
             "first + spare bus": "+ spare bus", "default": "Improved design, all four"}
    assert set(names) == {*STEPS, "default"}
    panels = [("value", "All content, by value"), ("on_time_enrichment", "Lecture videos"),
              ("worst_school", "Worst-served school")]
    fig, axes = plt.subplots(1, 3, figsize=(11.5, 3.9), sharey=True)
    for ax, (metric, title) in zip(axes, panels):
        for v, label, color, marker, dy in (("naive", "Simplest method", GREY, "D", 0.2),
                                            ("priority", "Strict priority", ORANGE, "s", 0),
                                            ("molue", "MOLUE", BLUE, "o", -0.2)):
            stat = np.array([mean_ci(values(c, v, metric)) for c in names])
            ax.errorbar(stat[:, 0], np.arange(len(names)) + dy, xerr=stat[:, 1], fmt=marker, color=color,
                        ms=6, lw=1.5, capsize=2, label=label)
        ax.set_title(title)
        ax.set_xlim(0, 103)
        ax.set_xlabel("On time (%)")
        ax.grid(axis="x")
    axes[0].set_yticks(range(len(names)), names.values(), color=INK)
    axes[0].invert_yaxis()
    fig.legend(*axes[0].get_legend_handles_labels(), frameon=False, ncol=3,
               loc="upper center", bbox_to_anchor=(0.5, 1.08))
    fig.tight_layout()
    save(fig, "2_design_changes")


def assumptions():
    """Do the conclusions survive if each estimate is wrong?"""
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 6.6), sharey=True)
    for v, color, label in (("naive", GREY, "Simplest method"), ("molue", BLUE, "MOLUE")):
        for i, (_, lo, hi) in enumerate(ends("value", v)):
            axes[0].plot([lo[0], hi[0]], [i, i], color=color, lw=2, alpha=0.5)
            axes[0].plot(lo[0], i, "o", mfc="white", mec=color, mew=1.8, ms=7,
                         label=f"{label}, first value" if i == 0 else None)
            axes[0].plot(hi[0], i, "o", color=color, ms=7, label=f"{label}, second value" if i == 0 else None)
        axes[0].axvline(values("default", v, "value").mean(), color=color, lw=1, ls=":")
    for i, (_, lo, hi) in enumerate(ends("value", "molue", "priority")):
        for (m, ci), dy, fill in ((lo, -0.15, "white"), (hi, 0.15, BLUE)):
            axes[1].errorbar(m, i + dy, xerr=ci, fmt="o", color=BLUE, mfc=fill, mew=1.8, ms=6, lw=1.5, capsize=2)
    axes[1].axvline(0, color=INK, lw=1)
    axes[0].set_title("Value delivered on time")
    axes[0].set_xlabel("%  (dotted lines: default)")
    axes[0].set_xlim(0, 103)
    axes[1].set_title("MOLUE minus strict priority")
    axes[1].set_xlabel("Percentage points of value, 95% CI")
    for ax in axes:
        ax.grid(axis="x")
    axes[0].set_yticks(range(len(ASSUMPTIONS)), list(ASSUMPTIONS), color=INK)
    axes[0].invert_yaxis()
    fig.legend(*axes[0].get_legend_handles_labels(), frameon=False, ncol=4,
               loc="upper center", bbox_to_anchor=(0.5, 1.04))
    fig.tight_layout()
    save(fig, "3_if_my_estimates_are_wrong")


def one_bus():
    """What relying on a single bus costs before and after the design changes."""
    xs = [0.0, 0.03, 0.1, 0.25]
    before = ["first, breakdown=0.0", "first design", "first, breakdown=0.1", "first, breakdown=0.25"]
    after = ["Breakdowns, 25% / none | high", "default", "breakdown=0.1", "Breakdowns, 25% / none | low"]
    fig, axes = plt.subplots(1, 3, figsize=(11.5, 3.7), sharey=True)
    for ax, metric, title in zip(axes, ("on_time_exam", "on_time_notice", "on_time_core"),
                                 ("Exams", "Last-minute notices", "Lessons")):
        for conds, label, color, marker in ((before, "First design", GREY, "D"),
                                            (after, "Improved design", BLUE, "o")):
            m, ci = np.array([mean_ci(values(c, "molue", metric)) for c in conds]).T
            x = np.array(xs) * 100
            ax.plot(x, m, color=color, marker=marker, ms=6, lw=2, label=label,
                    markeredgecolor="white", markeredgewidth=1)
            ax.fill_between(x, m - ci, m + ci, color=color, alpha=0.15, lw=0)
        ax.set_xticks(x, [f"{v:.0%}" for v in xs])
        ax.set_xlabel("Chance of a breakdown each day")
        ax.set_title(title)
        ax.grid(axis="y")
        ax.set_ylim(70, 101)                  # zoomed in; lines, not bars, so this is fair
    axes[0].set_ylabel("On time (%), axis starts at 70")
    axes[0].legend(frameon=False, loc="lower left")
    fig.tight_layout()
    save(fig, "4_one_bus_risk")


def trouble():
    """How far results fall when things go wrong."""
    lines = [("Nothing extra", "default")]
    for name, (a, _, b, _) in TROUBLE.items():
        lines += [(f"{name}: {how}", f"trouble: {name}, {how}") for how in (a, b)]
    fig, axes = plt.subplots(1, 3, figsize=(12.5, 5), sharey=True)
    for ax, (metric, title) in zip(axes, (("value", "All content, by value"), ("on_time_exam", "Exams"),
                                          ("worst_school", "Worst-served school"))):
        for v, name, color, marker, dy in (("naive", "Simplest method", GREY, "D", 0.2),
                                           ("priority", "Strict priority", ORANGE, "s", 0),
                                           ("molue", "MOLUE", BLUE, "o", -0.2)):
            m, ci = np.array([mean_ci(values(c, v, metric)) for _, c in lines]).T
            ax.errorbar(m, np.arange(len(lines)) + dy, xerr=ci, fmt=marker, color=color, ms=5.5, lw=1.5,
                        capsize=2, label=name)
        ax.set_title(title)
        ax.set_xlim(0, 103)
        ax.set_xlabel("On time (%)")
        ax.grid(axis="x")
    axes[0].set_yticks(range(len(lines)), [n for n, _ in lines], color=INK)
    axes[0].invert_yaxis()
    fig.legend(*axes[0].get_legend_handles_labels(), frameon=False, ncol=3,
               loc="upper center", bbox_to_anchor=(0.5, 1.06))
    fig.tight_layout()
    save(fig, "5_when_things_go_wrong")


def published_gb_per_day(k):
    """New content Oshodi publishes per day, in GB, at k times today's amount (first 10 worlds)."""
    from molue.config import Config
    from molue.world import build_world
    out = []
    for seed in range(10):
        cfg = Config(seed=seed, load=float(k))
        w = build_world(cfg)
        chunks = {c for it in w.items.values() for v in it.versions for c in v.chunks}
        out.append(len(chunks) * cfg.chunk_bytes / 1e9 / cfg.days)
    return float(np.mean(out))


def volume():
    """How much one bus can carry: results as the daily amount published grows."""
    gb = [published_gb_per_day(k) for k in VOLUME]
    fig, axes = plt.subplots(1, 4, figsize=(15, 4.2), sharey=True)
    for ax, (metric, title) in zip(axes, (("value", "All content, by value"), ("on_time_exam", "Exams"),
                                          ("on_time_enrichment", "Videos"), ("worst_school", "Worst-served school"))):
        for v, name, color, marker in (("naive", "Simplest method", GREY, "D"),
                                       ("priority", "Strict priority", ORANGE, "s"),
                                       ("molue", "MOLUE", BLUE, "o")):
            m, ci = np.array([mean_ci(values(f"volume: x{k}", v, metric)) for k in VOLUME]).T
            ax.plot(gb, m, color=color, lw=2, marker=marker, ms=5.5, label=name)
            ax.fill_between(gb, m - ci, m + ci, color=color, alpha=0.15, lw=0)
        ax.axvline(gb[VOLUME.index(1)], color=SOFT, lw=1, ls=":")
        ax.text(gb[VOLUME.index(1)], 3, " today's assumption", color=SOFT, fontsize=8.5)
        ax.set_title(title)
        ax.set_ylim(0, 103)
        ax.set_xlabel("New content published per day (GB)")
        ax.grid(axis="y")
    axes[0].set_ylabel("On time (%)")
    fig.legend(*axes[0].get_legend_handles_labels(), frameon=False, ncol=3,
               loc="upper center", bbox_to_anchor=(0.5, 1.07))
    fig.tight_layout()
    save(fig, "6_how_much_one_bus_carries")
    return dict(zip(VOLUME, gb))


def label(condition):
    return condition.replace(" | ", ": ")      # a bar would break the tables


def summary():
    cols = [("value", "Value on time"), ("on_time_exam", "Exams"), ("on_time_notice", "Notices"),
            ("on_time_core", "Lessons"), ("on_time_enrichment", "Video"),
            ("worst_school", "Worst school"), ("wasted", "Bytes wasted")]
    md = [f"# Results ({len(SEEDS)} seeds, mean ± 95% CI, %)", "",
          "Generated by `plots.py` from `scores.json`. Each simulated world covers 21 days.",
          "`default` is the improved design. For each assumption, `low` is the first value named.", ""]
    conds = list(dict.fromkeys(r["condition"] for r in rows))
    for c in conds:
        md += [f"## {label(c)}", "", "| Method | " + " | ".join(n for _, n in cols) + " |",
               "|---|" + "---|" * len(cols)]
        for v in dict.fromkeys(r["variant"] for r in rows if r["condition"] == c):
            cells = ["{:.1f} ± {:.1f}".format(*mean_ci(values(c, v, m))) for m, _ in cols]
            md.append(f"| {v} | " + " | ".join(cells) + " |")
        md.append("")
    md += ["## MOLUE minus rival (paired, percentage points)", "",
           "| Condition | Value, vs priority | Video, vs priority | Value, vs smallest | Lessons, vs smallest |"
           " Video, vs smallest |", "|---|---|---|---|---|---|"]
    for c in conds:
        if (c, "priority") not in data:
            continue
        cells = ["{:+.2f} ± {:.2f}".format(*mean_ci(values(c, "molue", m) - values(c, r, m)))
                 for r, m in (("priority", "value"), ("priority", "on_time_enrichment"), ("smallest", "value"),
                              ("smallest", "on_time_core"), ("smallest", "on_time_enrichment"))]
        md.append(f"| {label(c)} | " + " | ".join(cells) + " |")
    (OUT / "summary.md").write_text("\n".join(md) + "\n", encoding="utf-8")


if __name__ == "__main__":
    ablation()
    design()
    assumptions()
    one_bus()
    trouble()
    print("GB per day:", volume())
    summary()
    print(f"figures and summary written to {OUT}")
