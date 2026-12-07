"""Report figures 1 and 4 (cost-quality curves, seen and new model): evaluation only, no training.
Handcrafted router, split 0, k tuned on the validation split as in the unified comparison. Needs the unified
comparison's code (alexandros-handcrafted/, branch alexandros/handcrafted-features) and scikit-learn, pandas,
pyarrow, tiktoken, matplotlib.

    python michal-harness/report_figures.py [out_dir] [new-model instance, default 8 = GPT-5-medium]
Writes out_dir/curves.json, fig_cost_quality.pdf and fig_new_model.pdf."""
import json, os, sys, warnings
from pathlib import Path
import numpy as np

REPO = Path(__file__).resolve().parent.parent
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else REPO / "results" / "report_figures"
INST = int(sys.argv[2]) if len(sys.argv) > 2 else 8
OUT.mkdir(parents=True, exist_ok=True)
for p in (REPO, REPO / "michal-harness", REPO / "alexandros-handcrafted"):
    sys.path.insert(0, str(p))
os.environ["HF_HUB_OFFLINE"] = "1"
warnings.filterwarnings("ignore")
from preproc.data import load_data
from router import evaluate
from handcrafted import fit_handcrafted
from run_handcrafted import labels_for

GRID = (5, 10, 20, 50, 100, 200, 300, 500, 1000)
out = {}
for bench in ("llmrouterbench", "routerbench"):
    data = load_data(bench, split_seed=0)
    fit = fit_handcrafted(data, levels=(1, 2), labels=labels_for("auto", bench, data))
    r = evaluate(data, fit, tune_k=True, k_grid=GRID, n_boot=0)
    # each model's own operating point on the test queries (its mean cost, its mean score)
    models = [(m, float(c), float(data.S[data.test, i].mean())) for i, (m, c) in enumerate(zip(data.models, data.cost))]
    out[bench] = {"k": int(r["k"]), "gain": r["gain"], "A": r["A"],
                  "curves": {n: c.tolist() for n, c in r["curves"].items()}, "models": models}
    print(bench, "k", r["k"], "gain", round(r["gain"], 4), flush=True)

# new model with probes: LLMRouterBench, one example instance
bench = "llmrouterbench"
full = load_data(bench, split_seed=0)
fit_full = fit_handcrafted(full, levels=(1, 2), labels=labels_for("auto", bench, full))
ex = {}
for inst in range(12):
    data = load_data(bench, split_seed=0, instance=inst)
    fit = fit_handcrafted(full, levels=(1, 2), labels=labels_for("auto", bench, full))
    row = {}
    for n in (5, 50, 500):
        r = evaluate(data, fit, new_model=data.new_model, n_probes=n, seed=0, tune_k=True, k_grid=GRID, n_boot=0)
        row[n] = {"gain": r["gain"], "k": int(r["k"]), "curves": {a: c.tolist() for a, c in r["curves"].items()},
                  "cost_range": [float(x) for x in r["cost_range"]]}
    r_seen = evaluate(data, fit, tune_k=True, k_grid=GRID, n_boot=0)
    ex[inst] = {"new_model": data.new_model, "pool": len(data.models), "seen_gain": r_seen["gain"], "n": row}
    print(inst, data.new_model, "pool", len(data.models), {n: (round(row[n]["gain"], 4), row[n]["k"]) for n in row}, flush=True)
out["unseen"] = ex
json.dump(out, open(OUT/"curves.json", "w"))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

D = json.load(open(OUT / "curves.json"))
BLUE, ORANGE, GREEN, PURPLE, GRAY = "#4C72B0", "#DD8452", "#55A868", "#8172B3", "#8C8C8C"
plt.rcParams.update({"font.family": "DejaVu Sans", "axes.facecolor": "#EAEAF2", "axes.edgecolor": "white",
                     "axes.grid": True, "grid.color": "white", "grid.linewidth": 1.4, "axes.axisbelow": True,
                     "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False,
                     "axes.spines.bottom": False, "xtick.color": "#333333", "ytick.color": "#333333",
                     "axes.labelcolor": "#222222", "xtick.major.size": 0, "ytick.major.size": 0,
                     "legend.frameon": False, "font.size": 9})

def env(c):
    c = np.asarray(c); c = c[np.argsort(c[:, 0])]
    return c[:, 0], np.maximum.accumulate(c[:, 1])

def line(ax, c, color, label, marker, ls="-", nmark=6, phase=0.0):
    x, y = env(c)
    ax.plot(x, y, color=color, ls=ls, lw=2, label=label)
    xs = np.geomspace(x[0], x[-1], nmark + 1)[:-1] * (x[-1] / x[0]) ** (phase / nmark)
    ax.plot(xs, np.interp(xs, x, y), ls="none", marker=marker, color=color, markersize=6.5,
            markeredgecolor="white", markeredgewidth=0.8)
    ax.plot([], [], color=color, ls=ls, lw=2, marker=marker, markersize=6.5, markeredgecolor="white", label="_")

# Figure 1: seen models, both benchmarks
fig, axes = plt.subplots(1, 2, figsize=(7.2, 2.9))
for ax, (bench, title) in zip(axes, [("llmrouterbench", "LLMRouterBench"), ("routerbench", "RouterBench")]):
    d = D[bench]
    line(ax, d["curves"]["oracle"], GREEN, "Oracle", "s", phase=0.0)
    line(ax, d["curves"]["router"], BLUE, "kNN router", "o", phase=0.33)
    line(ax, d["curves"]["single_best"], ORANGE, "Best single model", "^", ls="--", phase=0.66)
    ms = d["models"]
    ax.scatter([m[1] for m in ms], [m[2] for m in ms], s=22, color=GRAY, edgecolor="white", linewidth=0.7,
               zorder=3, label="Individual models")
    ax.set_xscale("log"); ax.set_title(title, fontsize=9.5)
    ax.set_xlabel("Mean cost per query ($)")
axes[0].set_ylabel("Mean score")
h, l = axes[0].get_legend_handles_labels()
keep = [(a, b) for a, b in zip(h, l) if b != "_"]
fig.legend([a for a, b in keep], [b for a, b in keep], loc="upper center", ncol=4, fontsize=8, handlelength=2.4, columnspacing=1.6)
fig.tight_layout(w_pad=1.5, rect=(0, 0, 1, 0.9))
fig.savefig(OUT / "fig_cost_quality.pdf"); fig.savefig(OUT / "fig_cost_quality.png", dpi=200)

# Figure 2: a new model arrives; the router knows it only from n probes. Score minus the best single model's score
e = D["unseen"][str(INST)]
lo, hi = e["n"]["500"]["cost_range"]
budget = np.geomspace(lo, hi, 300)
def at(c):
    x, y = env(c); return np.interp(budget, x, y)
base = at(e["n"]["500"]["curves"]["single_best"])
fig, ax = plt.subplots(figsize=(3.4, 2.7))
ax.axhline(0, color=ORANGE, ls="--", lw=2, label="Best single model")
for (n, col, mk), ph in zip((("5", PURPLE, "D"), ("50", GREEN, "s"), ("500", BLUE, "o")), (0, 0.33, 0.66)):
    d = (at(e["n"][n]["curves"]["router"]) - base) * 100
    ax.plot(budget, d, color=col, lw=2, label=f"Router, {n} probes")
    xs = np.geomspace(lo, hi, 7)[:-1] * (hi / lo) ** (ph / 6)
    ax.plot(xs, np.interp(xs, budget, d), ls="none", marker=mk, color=col, markersize=6, markeredgecolor="white", markeredgewidth=0.8)
ax.set_xscale("log"); ax.set_xlim(9e-4, hi); ax.set_xlabel("Mean cost per query ($)"); ax.set_ylabel("Score minus best single (points)")
ax.legend(loc="upper left", fontsize=7.5, handlelength=2.2, borderaxespad=0.3)
fig.tight_layout()
fig.savefig(OUT / "fig_new_model.pdf"); fig.savefig(OUT / "fig_new_model.png", dpi=200)
print("ok", e["new_model"], {n: round(e["n"][n]["gain"], 4) for n in e["n"]})
