"""Static charts for the README."""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

BLUE, ORANGE, INK, MUTED, GRID = "#257de0", "#f47230", "#191919", "#666666", "#e6e6e6"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.edgecolor": GRID,
                     "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": MUTED, "text.color": INK,
                     "axes.spines.top": False, "axes.spines.right": False, "axes.axisbelow": True})


def _start(title, subtitle, height=4.2):
    fig, ax = plt.subplots(figsize=(8, height), dpi=150)
    fig.text(0.02, 0.97, title, fontsize=13, fontweight="bold", va="top")
    fig.text(0.02, 0.97 - 0.30 / height, subtitle, fontsize=9.5, color=MUTED, va="top")
    ax.tick_params(length=0)
    return fig, ax


def _save(fig, path, height=4.2):
    fig.tight_layout(rect=(0.01, 0, 0.99, 1 - 0.62 / height))
    fig.savefig(path, facecolor="white")
    plt.close(fig)


def issues_chart(summary, path):
    s = summary.sort_values("records")
    fig, ax = _start("Records flagged, by check", "Synthetic data, one bar per check", 5.4)
    ax.barh(s.check_name.str.replace("_", " ").str.capitalize(), s.records, color=BLUE, height=0.62)
    for y, v in enumerate(s.records):
        ax.text(v + 0.8, y, str(v), va="center", fontsize=9)
    ax.set_xticks([])
    ax.spines[["bottom", "left"]].set_visible(False)
    _save(fig, path, 5.4)


def ageing_chart(ageing, path):
    fig, ax = _start("Overdue arrears by age of debt", "£ outstanding on cleaned synthetic data, by days past the due date")
    ax.bar(ageing.age_band, ageing.outstanding, color=BLUE, width=0.55)
    for x, v in enumerate(ageing.outstanding):
        ax.text(x, v + ageing.outstanding.max() * 0.015, f"£{v:,.0f}", ha="center", fontsize=9)
    ax.set_yticks([])
    ax.spines["left"].set_visible(False)
    _save(fig, path)


def collection_chart(rates, path):
    fig, ax = _start("Share of billing collected within 60 days", "% of amount billed, by bill month and tariff. Axis starts at 70%.")
    x = range(len(rates))
    for col, colour in (("standard", BLUE), ("social", ORANGE)):
        ax.plot(x, rates[col], color=colour, lw=2, label=f"{col.capitalize()} tariff")
        ax.plot(len(rates) - 1, rates[col].iloc[-1], "o", color=colour, ms=7, mec="white", mew=1.5)
        ax.text(len(rates) - 0.75, rates[col].iloc[-1], f"{rates[col].iloc[-1]:.1f}%", va="center", fontsize=9)
    labels = [f"{m[5:7]}/{m[2:4]}" for m in rates.bill_month]
    ax.set_xticks(list(x)[::3], labels[::3])
    ax.set_ylim(70, 95)
    ax.set_yticks([70, 75, 80, 85, 90, 95], [f"{v}%" for v in (70, 75, 80, 85, 90, 95)])
    ax.grid(axis="y", color=GRID, lw=0.8)
    ax.spines["left"].set_visible(False)
    ax.legend(frameon=False, loc="upper left", ncols=2, labelcolor=INK)
    _save(fig, path)


def kpi_error_chart(accuracy, path):
    a = accuracy[accuracy.kpi != "collection_rate_pct"]
    names = a.kpi.str.replace("_", " ").str.capitalize()
    fig, ax = _start("How far each KPI is from the true figure", "Absolute error in £, before and after the pipeline")
    for k, (col, colour, label) in enumerate((("raw_error", ORANGE, "Raw data"), ("cleaned_error", BLUE, "Cleaned data"))):
        xs = [i + (k - 0.5) * 0.36 for i in range(len(a))]
        ax.bar(xs, a[col].abs(), width=0.34, color=colour, label=label)
        for x, v in zip(xs, a[col].abs()):
            ax.text(x, v + a.raw_error.abs().max() * 0.015, f"£{v:,.0f}", ha="center", fontsize=9)
    ax.set_xticks(range(len(a)), names)
    ax.set_yticks([])
    ax.spines["left"].set_visible(False)
    ax.legend(frameon=False, loc="upper left", labelcolor=INK)
    _save(fig, path)


def draw_all(summary, ageing, rates, accuracy, out_dir):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    issues_chart(summary, out / "issues_by_check.png")
    ageing_chart(ageing, out / "arrears_ageing.png")
    collection_chart(rates, out / "collected_within_60_days.png")
    kpi_error_chart(accuracy, out / "kpi_error.png")
