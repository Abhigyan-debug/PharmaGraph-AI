import argparse
import json
import os

import numpy as np
import torch

from ml.models.gcn_ddi import LOW_DEGREE, GCNDDI, labelled, predict, undirected

# A band starts at the lowest score where precision on validation pairs scored at or above it
# reaches the target. Validation is 1:1 positives to negatives, so real-world precision is lower.
BAND_PRECISION = {"medium": 0.95, "high": 0.98}
MIN_PROBABILITY = 0.5  # below this the API returns no prediction


def band_starts(p, y):
    order = np.argsort(-p)
    precision = np.cumsum(y[order]) / np.arange(1, len(y) + 1)  # precision of the top k, for every k
    starts = {"low": MIN_PROBABILITY}
    for band, target in BAND_PRECISION.items():
        ok = np.nonzero(precision >= target)[0]
        if len(ok) == 0:
            raise ValueError(f"validation precision never reaches {target} for the {band} band; "
                             "the model is too weak for these bands, lower BAND_PRECISION or retrain")
        starts[band] = round(float(p[order][ok[-1]]), 4)  # lowest score whose top-k still meets the target
    return starts


def decode_numpy(w, h, pairs):
    """The MLP of GCNDDI.decode in NumPy, so the API doesn't need torch."""
    def mlp(x):
        return np.maximum(x @ w["w1"].T + w["b1"], 0) @ w["w2"].T + w["b2"]
    u, v = h[pairs[:, 0]], h[pairs[:, 1]]
    logit = (mlp(np.hstack([u, v])) + mlp(np.hstack([v, u])))[:, 0] / 2
    return 1 / (1 + np.exp(-logit))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="ml/artifacts/gcn_ddi.pt")
    parser.add_argument("--split", default="data/processed/edge_split.npz")
    parser.add_argument("--out", default="ml/artifacts/gcn_serving.npz")
    parser.add_argument("--bands-out", default="ml/experiments/confidence_bands.json")
    args = parser.parse_args()

    saved = torch.load(args.model)
    model = GCNDDI(**saved["config"])
    model.load_state_dict(saved["state_dict"])
    model.eval()
    n = saved["config"]["n_drugs"]
    split = np.load(args.split)

    val_pairs, val_y = labelled(split, "val")
    val_p = predict(model, undirected(split["train_pos"], n), val_pairs)
    starts = band_starts(val_p, val_y)
    report = {"band_starts": starts, "target_precision": BAND_PRECISION, "on": "validation pairs, 1:1"}
    for band, start in starts.items():
        kept = val_p >= start
        report[band] = {"precision": round(float(val_y[kept].mean()), 4),
                        "share_of_val_positives": round(float(val_y[kept].sum() / val_y.sum()), 4)}

    # Serving sees every known pair: the API scores pairs that have no record at all.
    known = np.concatenate([split[f"{part}_pos"] for part in ("train", "val", "test")])
    with torch.no_grad():
        h = model.encode(undirected(known, n)).numpy()
    mlp = model.mlp
    weights = {"w1": mlp[0].weight.detach().numpy(), "b1": mlp[0].bias.detach().numpy(),
               "w2": mlp[3].weight.detach().numpy(), "b2": mlp[3].bias.detach().numpy()}

    sample = val_pairs[:1000]
    with torch.no_grad():
        expected = torch.sigmoid(model.decode(torch.from_numpy(h), sample)).numpy()
    if not np.allclose(decode_numpy(weights, h, sample.numpy()), expected, atol=1e-5):
        raise ValueError("NumPy decoder disagrees with the torch model")

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    np.savez_compressed(args.out, drug_ids=np.array(saved["drug_ids"]), embeddings=h,
                        degree=np.bincount(known.ravel(), minlength=n), min_degree=LOW_DEGREE,
                        band_names=np.array(list(starts)), band_starts=np.array(list(starts.values())),
                        **weights)
    os.makedirs(os.path.dirname(args.bands_out), exist_ok=True)
    with open(args.bands_out, "w") as f:
        json.dump(report, f, indent=2)
    print(json.dumps(report, indent=2))
    print(f"{n} drugs, {len(known):,} known pairs in message passing -> {args.out}")


if __name__ == "__main__":
    main()
