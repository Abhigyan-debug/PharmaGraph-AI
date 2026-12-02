import argparse
import hashlib
import json
import os

import matplotlib

matplotlib.use("Agg")  # write files only, no window
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import torch
from sklearn.metrics import average_precision_score, precision_recall_curve, roc_auc_score, roc_curve

from ml.models.gcn_ddi import GCNDDI, labelled, predict, undirected

DEGREE_BUCKETS = [(0, 0), (1, 4), (5, 19), (20, 99), (100, None)]
TOP_K = (100, 1000, 10000)


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def by_degree(p, y, pairs, degree):
    """Errors split by the less-connected drug of each pair: where the model is weak."""
    low = degree[pairs].min(1)
    rows = []
    for lo, hi in DEGREE_BUCKETS:
        mask = (low >= lo) & (low <= (hi if hi is not None else low.max()))
        yy, pp = y[mask], p[mask] >= 0.5
        rows.append({
            "fewer_partners_of_the_two": f"{lo}+" if hi is None else f"{lo}-{hi}",
            "pairs": int(mask.sum()), "interacting": int(yy.sum()),
            "aupr": round(average_precision_score(yy, p[mask]), 4) if 0 < yy.sum() < len(yy) else None,
            "false_positive_rate": round(float((pp & (yy == 0)).sum() / max((yy == 0).sum(), 1)), 4),
            "false_negative_rate": round(float((~pp & (yy == 1)).sum() / max(yy.sum(), 1)), 4),
        })
    return rows


def plot_curves(y, scores, out):
    fig, (pr, roc) = plt.subplots(1, 2, figsize=(10, 4.2))
    for label, p in scores.items():
        precision, recall, _ = precision_recall_curve(y, p)
        fpr, tpr, _ = roc_curve(y, p)
        pr.plot(recall, precision, label=f"{label} (AUPR {average_precision_score(y, p):.3f})")
        roc.plot(fpr, tpr, label=f"{label} (AUROC {roc_auc_score(y, p):.3f})")
    pr.axhline(y.mean(), color="grey", linestyle=":", label="random")
    roc.plot([0, 1], [0, 1], color="grey", linestyle=":", label="random")
    pr.set(xlabel="Recall", ylabel="Precision", title="Precision–recall, test pairs", ylim=(0.4, 1.01))
    roc.set(xlabel="False positive rate", ylabel="True positive rate", title="ROC, test pairs")
    for ax in (pr, roc):
        ax.legend(loc="lower left" if ax is pr else "lower right", fontsize=8)
        ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(out, dpi=150)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="ml/artifacts/gcn_ddi.pt")
    parser.add_argument("--split", default="data/processed/edge_split.npz")
    parser.add_argument("--drugs", default="data/processed/drugs.parquet")
    parser.add_argument("--out", default="ml/experiments/gcn_evaluation.json")
    parser.add_argument("--figure", default="docs/img/gcn_pr_roc.png")
    args = parser.parse_args()

    saved = torch.load(args.model)
    model = GCNDDI(**saved["config"])
    model.load_state_dict(saved["state_dict"])
    n = saved["config"]["n_drugs"]
    split = np.load(args.split)

    # Same setting as the test score in gcn_metrics.json: message passing over train + val edges.
    seen = np.concatenate([split["train_pos"], split["val_pos"]])
    pairs, y = labelled(split, "test")
    p = predict(model, undirected(seen, n), pairs)
    pairs = pairs.numpy()
    degree = np.bincount(seen.ravel(), minlength=n)
    heuristic = (degree[pairs[:, 0]] * degree[pairs[:, 1]]).astype(float)

    called = p >= 0.5
    order = np.argsort(-p)
    names = pd.read_parquet(args.drugs, columns=["drug_id", "name"]).set_index("drug_id")["name"]
    ids = saved["drug_ids"]
    false_pos = [i for i in order if y[i] == 0][:10]

    report = {
        "test_pairs": int(len(y)), "threshold": 0.5,
        "confusion": {"true_positive": int((called & (y == 1)).sum()), "false_positive": int((called & (y == 0)).sum()),
                      "true_negative": int((~called & (y == 0)).sum()), "false_negative": int((~called & (y == 1)).sum())},
        "precision_at_k": {str(k): round(float(y[order[:k]].mean()), 4) for k in TOP_K},
        "by_degree": by_degree(p, y, pairs, degree),
        "most_confident_false_positives": [
            {"pair": [names[ids[a]], names[ids[b]]], "score": round(float(p[i]), 4),
             "partners": [int(degree[a]), int(degree[b])]}
            for i in false_pos for a, b in [pairs[i]]],
        "data_sha256": {os.path.basename(f): sha256(f) for f in (args.split, args.model)},
    }

    os.makedirs(os.path.dirname(args.figure), exist_ok=True)
    plot_curves(y, {"GCN": p, "Degree product": heuristic}, args.figure)
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w") as f:
        json.dump(report, f, indent=2)
    print(json.dumps(report, indent=2))
    print(f"curves -> {args.figure}")


if __name__ == "__main__":
    main()
