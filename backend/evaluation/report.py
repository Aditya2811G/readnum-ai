"""Turn results.json into a Markdown table, a chart and the README block."""

from pathlib import Path

README = Path(__file__).resolve().parents[2] / "README.md"
START, END = "<!-- EVAL:START -->", "<!-- EVAL:END -->"


def results_table(report: dict) -> str:
    lines = [
        "| Method | Recall@1 | Recall@5 (95% CI) | MRR@5 | p50 latency | p95 latency |",
        "|---|---|---|---|---|---|",
    ]
    for name, s in report["systems"].items():
        low, high = s["recall_at_5_ci95"]
        lines.append(
            f"| {name} | {s['recall_at_1']:.3f} "
            f"| {s['recall_at_5']:.3f} ({low:.2f}-{high:.2f}) "
            f"| {s['mrr_at_5']:.3f} "
            f"| {s['latency_p50_ms']:.1f} ms | {s['latency_p95_ms']:.1f} ms |"
        )
    return "\n".join(lines)


def style_table(report: dict) -> str:
    first = next(iter(report["systems"].values()))["by_style"]
    styles = list(first)
    header = " | ".join(f"{s.title()} (n={first[s]['n']})" for s in styles)
    lines = [
        f"| Recall@5 by question style | {header} |",
        "|---" * (len(styles) + 1) + "|",
    ]
    for name, s in report["systems"].items():
        cells = " | ".join(f"{s['by_style'][x]['recall_at_5']:.3f}" for x in styles)
        lines.append(f"| {name} | {cells} |")
    return "\n".join(lines)


def difference_table(report: dict) -> str:
    lines = [
        "| Hybrid (RRF) compared with | Recall@5 difference (95% CI) "
        "| MRR@5 difference (95% CI) |",
        "|---|---|---|",
    ]
    for name, metrics in report["hybrid_minus_other"].items():
        cells = []
        for metric in ("recall_at_5", "mrr_at_5"):
            m = metrics[metric]
            low, high = m["ci95"]
            cells.append(f"{m['difference']:+.3f} ({low:+.2f} to {high:+.2f})")
        lines.append(f"| {name} | {cells[0]} | {cells[1]} |")
    return "\n".join(lines)


def markdown(report: dict, chart_path: str) -> str:
    n = report["questions"]
    reviewed = report["questions_reviewed_by_human"]
    status = (
        f"All {n} questions were reviewed by a person."
        if reviewed == n
        else f"**Provisional:** {reviewed} of {n} questions reviewed by a person so far."
    )
    return "\n\n".join(
        [
            results_table(report),
            f"{n} questions, {report['documents']} documents, {report['chunks']} chunks. "
            f"Dense embeddings: `{report['embedder']}`. Latency: "
            f"{report['timed_runs_per_system']} timed queries per method on a "
            f"{report['cpu_cores']}-core CPU. {status}",
            f"![Retrieval quality and latency by method]({chart_path})",
            style_table(report),
            difference_table(report),
        ]
    )


def draw_chart(report: dict, path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    names = list(report["systems"])
    stats = list(report["systems"].values())
    metrics = [
        ("Recall@1", "recall_at_1", "#9ec5f4"),
        ("MRR@5", "mrr_at_5", "#3987e5"),
        ("Recall@5", "recall_at_5", "#184f95"),
    ]
    ink, muted = "#0b0b0b", "#52514e"
    fig, (left, right) = plt.subplots(
        1, 2, figsize=(11, 4.4), gridspec_kw={"width_ratios": [2, 1]}
    )
    width = 0.26
    for i, (label, key, color) in enumerate(metrics):
        xs = [x + (i - 1) * width for x in range(len(names))]
        bars = left.bar(
            xs, [s[key] for s in stats], width * 0.92, label=label, color=color
        )
        left.bar_label(bars, fmt="%.2f", fontsize=8, color=muted, padding=2)
    left.set_xticks(range(len(names)), names)
    left.set_ylim(0, 1.12)
    left.set_yticks([0, 0.25, 0.5, 0.75, 1.0])
    left.set_title(
        "Retrieval quality (higher is better)", loc="left", color=ink, fontsize=11
    )
    left.legend(frameon=False, ncols=3, loc="upper left", fontsize=8)

    p50 = [s["latency_p50_ms"] for s in stats]
    p95 = [s["latency_p95_ms"] for s in stats]
    rows = range(len(names))
    right.hlines(rows, p50, p95, color="#c3c2b7", linewidth=2, zorder=1)
    right.scatter(p50, rows, color="#3987e5", s=45, label="p50", zorder=2)
    right.scatter(p95, rows, color="#184f95", s=45, label="p95", zorder=2)
    for row, value in zip(rows, p95):
        right.annotate(
            f"{value:.0f} ms",
            (value, row),
            xytext=(8, -3),
            textcoords="offset points",
            fontsize=8,
            color=muted,
        )
    right.set_yticks(rows, names)
    right.invert_yaxis()
    right.set_xlim(0, max(p95) * 1.25)
    right.set_title(
        "Latency per query, ms (lower is better)", loc="left", color=ink, fontsize=11
    )
    right.legend(frameon=False, fontsize=8, loc="upper right")

    for axis, grid in ((left, "y"), (right, "x")):
        axis.spines[["top", "right", "left"]].set_visible(False)
        axis.grid(axis=grid, color="#e1e0d9", linewidth=0.8)
        axis.set_axisbelow(True)
        axis.tick_params(length=0, labelsize=9, colors=muted)
    fig.tight_layout()
    fig.savefig(path, dpi=160, facecolor="white", metadata={"Software": None})
    plt.close(fig)


def replace_block(text: str, block: str) -> str:
    """Swap whatever is between the README markers for the new block."""
    if START not in text or END not in text:
        raise ValueError(f"README is missing the {START} / {END} markers")
    before, rest = text.split(START, 1)
    after = rest.split(END, 1)[1]
    return f"{before}{START}\n{block}\n{END}{after}"


def write_reports(report: dict, out_dir: Path, update_readme: bool) -> None:
    draw_chart(report, out_dir / "chart.png")
    (out_dir / "results.md").write_text(
        "# Retrieval evaluation results\n\n" + markdown(report, "chart.png") + "\n",
        encoding="utf-8",
    )
    print("\n" + results_table(report))
    print("\n" + style_table(report))
    print("\n" + difference_table(report))
    if update_readme:
        chart = f"backend/evaluation/results/{out_dir.name}/chart.png"
        text = README.read_text(encoding="utf-8")
        README.write_text(
            replace_block(text, markdown(report, chart)), encoding="utf-8"
        )
