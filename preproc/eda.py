"""Exploratory analysis of the processed benchmarks, for the Data section of the report.

    python -m preproc.eda [--out-fig path.pdf] [--out-json path.json] [--split-seed 0]

Reads only preproc/data/ (no model, no representation). Statistics use the training queries of one split seed, so no
test query enters them. Writes one figure (model x theme mean score, both benchmarks) and a JSON of the numbers quoted
in the text."""
import argparse
import json
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402

from preproc.data import BENCHMARKS, DATA_DIR, load_data  # noqa: E402

HERE = Path(__file__).parent
NAMES = {"llmrouterbench": "LLMRouterBench", "routerbench": "RouterBench"}
# one-hue sequential ramp, light (low score) to dark (high score)
RAMP = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]
INK, INK_ON_DARK = "#1f1f1f", "#ffffff"


def stats(d):
    """Descriptive numbers on the training queries of `d` (scores at lambda = 0, plus the cost spread)."""
    S = d.S[d.train]
    mean = S.mean(0)
    best = int(np.argmax(mean))
    cheaper = d.cost < d.cost[best]
    best_col = S[:, best]
    corr = np.corrcoef(S.T)
    off = corr[~np.eye(len(d.models), dtype=bool)]
    disagree = S.max(1) > S.min(1)  # queries on which the choice of model matters at all
    cheap_ok = (S[:, cheaper] >= best_col[:, None]).any(1)
    return {
        "train_queries": int(len(d.train)),
        "models": len(d.models),
        "themes": int(len(set(d.theme))),
        "best_single_model": d.models[best],
        "best_single_mean_score": float(mean[best]),
        "oracle_mean_score": float(S.max(1).mean()),
        "share_some_model_better_than_best": float((S.max(1) > best_col).mean()),
        "share_cheaper_model_at_least_as_good_as_best": float(cheap_ok.mean()),
        "share_cheaper_model_at_least_as_good_as_best_where_models_disagree": float(cheap_ok[disagree].mean()),
        "share_some_model_better_than_best_where_models_disagree": float((S.max(1) > best_col)[disagree].mean()),
        "share_all_models_zero": float((S.max(1) == 0).mean()),
        "share_all_models_equal": float((S.max(1) == S.min(1)).mean()),
        "share_nonbinary_scores": float((~np.isin(S, (0.0, 1.0))).mean()),
        "cost_max_over_min": float(d.cost.max() / d.cost.min()),
        "cheapest_model": d.models[int(np.argmin(d.cost))],
        "most_expensive_model": d.models[int(np.argmax(d.cost))],
        "mean_pairwise_score_correlation": float(off.mean()),
        "min_pairwise_score_correlation": float(off.min()),
    }


def theme_table(d, display):
    """Mean training score of each model (columns, release order) on each theme (rows, by size)."""
    tr = d.train
    df = pd.DataFrame(d.S[tr], columns=[display[m] for m in d.models])
    df["theme"] = d.theme[tr]
    order = pd.Series(d.theme[tr]).value_counts().index
    return df.groupby("theme").mean().loc[order]


def heatmap(ax, table, title, cmap):
    v = table.to_numpy()
    im = ax.imshow(v, cmap=cmap, vmin=0, vmax=1, aspect="auto")
    ax.set_xticks(range(v.shape[1]), table.columns, rotation=60, ha="right", fontsize=5.5)
    ax.set_yticks(range(v.shape[0]), table.index, fontsize=6)
    ax.tick_params(length=0, colors=INK)
    for s in ax.spines.values():
        s.set_visible(False)
    # white gaps between cells
    ax.set_xticks(np.arange(v.shape[1] + 1) - 0.5, minor=True)
    ax.set_yticks(np.arange(v.shape[0] + 1) - 0.5, minor=True)
    ax.grid(which="minor", color="white", linewidth=1.2)
    ax.tick_params(which="minor", length=0)
    for i in range(v.shape[0]):
        for j in range(v.shape[1]):
            ax.text(j, i, f"{v[i, j]:.2f}"[1:] if v[i, j] < 1 else "1", ha="center", va="center", fontsize=4.5,
                    color=INK_ON_DARK if v[i, j] > 0.55 else INK)
    ax.set_title(title, fontsize=7.5, color=INK, loc="left")
    return im


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--split-seed", type=int, default=0)
    ap.add_argument("--out-fig", type=Path, default=HERE / "reports/fig_data_scores.pdf")
    ap.add_argument("--out-json", type=Path, default=HERE / "reports/eda_stats.json")
    args = ap.parse_args()

    cmap = LinearSegmentedColormap.from_list("seq_blue", RAMP)
    fig, axes = plt.subplots(1, 2, figsize=(6.9, 2.7), gridspec_kw={"width_ratios": [13, 11], "wspace": 0.42})
    out = {"split_seed": args.split_seed, "note": "training queries of this split seed only; scores at lambda = 0"}
    for ax, b in zip(axes, BENCHMARKS):
        d = load_data(b, split_seed=args.split_seed)
        models = pd.read_csv(DATA_DIR / b / "models.csv")
        display = dict(zip(models.model, models.display_name))
        out[b] = stats(d)
        out[b]["best_single_model"] = display[out[b]["best_single_model"]]
        out[b]["cheapest_model"] = display[out[b]["cheapest_model"]]
        out[b]["most_expensive_model"] = display[out[b]["most_expensive_model"]]
        im = heatmap(ax, theme_table(d, display), f"{NAMES[b]} ({len(d.train):,} training queries)", cmap)
    cb = fig.colorbar(im, ax=axes, fraction=0.025, pad=0.02)
    cb.set_label("mean score", fontsize=6.5, color=INK)
    cb.ax.tick_params(labelsize=6, length=0)
    cb.outline.set_visible(False)

    args.out_fig.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(args.out_fig, bbox_inches="tight")
    fig.savefig(args.out_fig.with_suffix(".png"), bbox_inches="tight", dpi=200)

    # single-column version: the primary benchmark only
    b = BENCHMARKS[0]
    d = load_data(b, split_seed=args.split_seed)
    models = pd.read_csv(DATA_DIR / b / "models.csv")
    fig1, ax = plt.subplots(figsize=(3.3, 2.5))
    im = heatmap(ax, theme_table(d, dict(zip(models.model, models.display_name))),
                 f"{NAMES[b]} ({len(d.train):,} training queries)", cmap)
    cb = fig1.colorbar(im, ax=ax, fraction=0.04, pad=0.02)
    cb.set_label("mean score", fontsize=6.5, color=INK)
    cb.ax.tick_params(labelsize=6, length=0)
    cb.outline.set_visible(False)
    one = args.out_fig.with_name(args.out_fig.stem + "_" + b + ".pdf")
    fig1.savefig(one, bbox_inches="tight")
    fig1.savefig(one.with_suffix(".png"), bbox_inches="tight", dpi=200)
    args.out_json.write_text(json.dumps(out, indent=2) + "\n")
    print(json.dumps(out, indent=2))
    print(f"figure: {args.out_fig}\nstats: {args.out_json}")


if __name__ == "__main__":
    main()
