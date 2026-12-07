import argparse
import copy
import json
import os
import time

import numpy as np
import torch
import torch.nn.functional as F
from scipy.stats import rankdata
from torch import nn
from torch_geometric.nn import GCNConv
from torch_geometric.utils import negative_sampling, to_undirected

from ml.models.baseline_sklearn import scores

SEED = 42
LOW_DEGREE = 5  # pairs touching a drug with fewer known edges are reported apart (cold start)
SUPERVISION = 0.2  # share of train positives held out of message passing each epoch and used as targets


class GCNDDI(nn.Module):
    """Two GCN layers give each drug an embedding; an MLP scores [h_u || h_v] (DPDDI layout).

    The input is a learned vector per drug, so the model uses graph structure only, as DPDDI does.
    Fingerprint inputs overfitted here (val AUPR peaked near 0.87 by epoch 6, see docs/testing.md).
    """

    def __init__(self, n_drugs, in_dim=128, hidden=256, out=64, dropout=0.3):
        super().__init__()
        self.embedding = nn.Embedding(n_drugs, in_dim)
        self.conv1 = GCNConv(in_dim, hidden)
        self.conv2 = GCNConv(hidden, out)
        self.mlp = nn.Sequential(nn.Linear(2 * out, out), nn.ReLU(), nn.Dropout(dropout), nn.Linear(out, 1))
        self.dropout = dropout

    def encode(self, edge_index):
        x = F.dropout(self.embedding.weight, self.dropout, self.training)
        x = F.relu(self.conv1(x, edge_index))
        x = F.dropout(x, self.dropout, self.training)
        return self.conv2(x, edge_index)

    def decode(self, h, pairs):
        u, v = h[pairs[:, 0]], h[pairs[:, 1]]
        # concatenation depends on order, so average both orders: score(a, b) == score(b, a)
        return (self.mlp(torch.cat([u, v], 1)) + self.mlp(torch.cat([v, u], 1))).squeeze(1) / 2


def undirected(pairs, n_nodes):
    return to_undirected(torch.from_numpy(pairs.T.copy()).long(), num_nodes=n_nodes)


def labelled(split, name):
    pos, neg = split[f"{name}_pos"], split[f"{name}_neg"]
    return torch.from_numpy(np.concatenate([pos, neg])).long(), np.r_[np.ones(len(pos)), np.zeros(len(neg))]


@torch.no_grad()
def predict(model, edge_index, pairs):
    model.eval()
    return torch.sigmoid(model.decode(model.encode(edge_index), pairs)).numpy()


def evaluate(p, y, pairs, degree):
    """GCN and degree-product scores on all pairs and on the low-degree (cold-start) pairs."""
    pairs = pairs.numpy()
    # rank in [0, 1] so F1 at 0.5 means "top half is called an interaction", same footing as a probability
    heuristic = rankdata(degree[pairs[:, 0]] * degree[pairs[:, 1]]) / len(pairs)
    cold = (degree[pairs] < LOW_DEGREE).any(1)
    return {"gcn": scores(y, p), "degree_product": scores(y, heuristic),
            f"gcn_degree_below_{LOW_DEGREE}": scores(y[cold], p[cold]),
            f"degree_product_degree_below_{LOW_DEGREE}": scores(y[cold], heuristic[cold])}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--features", default="data/processed/node_features.npz")
    parser.add_argument("--split", default="data/processed/edge_split.npz")
    parser.add_argument("--model-out", default="ml/artifacts/gcn_ddi.pt")
    parser.add_argument("--out", default="ml/experiments/gcn_metrics.json")
    parser.add_argument("--epochs", type=int, default=500)
    # val AUPR dips for the first ~70 epochs before it climbs, so a short patience stops too early
    parser.add_argument("--patience", type=int, default=100)
    parser.add_argument("--lr", type=float, default=0.01)
    parser.add_argument("--hidden", type=int, default=256)
    parser.add_argument("--emb", type=int, default=64)
    parser.add_argument("--dropout", type=float, default=0.3)
    args = parser.parse_args()

    torch.manual_seed(SEED)
    drug_ids = np.load(args.features)["drug_ids"]  # same node order as the split
    n = len(drug_ids)
    split = np.load(args.split)

    # Message passing only ever sees edges the model may know: train for val, train + val for test.
    train_edges = undirected(split["train_pos"], n)
    train_val_edges = undirected(np.concatenate([split["train_pos"], split["val_pos"]]), n)
    train_pos = torch.from_numpy(split["train_pos"]).long()
    val_pairs, val_y = labelled(split, "val")
    test_pairs, test_y = labelled(split, "test")

    # Fresh negatives each epoch, never a train positive and never a val/test pair (those stay unseen).
    forbidden = undirected(np.concatenate([split["train_pos"], val_pairs.numpy(), test_pairs.numpy()]), n)

    config = {"n_drugs": n, "in_dim": 128, "hidden": args.hidden, "out": args.emb, "dropout": args.dropout}
    model = GCNDDI(**config)
    optimizer = torch.optim.Adam(model.parameters(), lr=args.lr)

    best = {"aupr": -1.0, "epoch": 0, "state": None}
    started = time.time()
    for epoch in range(1, args.epochs + 1):
        model.train()
        optimizer.zero_grad()
        # An edge the GCN can see is trivial to "predict", so targets are kept out of message passing.
        perm = torch.randperm(len(train_pos))
        k = int(len(train_pos) * (1 - SUPERVISION))
        target_pos = train_pos[perm[k:]]
        neg = negative_sampling(forbidden, num_nodes=n, num_neg_samples=len(target_pos)).t()
        neg = neg[neg[:, 0] != neg[:, 1]]
        h = model.encode(undirected(train_pos[perm[:k]].numpy(), n))
        logits = model.decode(h, torch.cat([target_pos, neg]))
        target = torch.cat([torch.ones(len(target_pos)), torch.zeros(len(neg))])
        loss = F.binary_cross_entropy_with_logits(logits, target)
        loss.backward()
        optimizer.step()

        val_aupr = scores(val_y, predict(model, train_edges, val_pairs))["aupr"]
        if val_aupr > best["aupr"]:
            best = {"aupr": val_aupr, "epoch": epoch, "state": copy.deepcopy(model.state_dict())}
        if epoch % 10 == 0:
            print(f"epoch {epoch:3d}  loss {loss.item():.4f}  val AUPR {val_aupr:.4f}  best {best['aupr']:.4f}")
        if epoch - best["epoch"] >= args.patience:
            print(f"no val improvement for {args.patience} epochs, stopping at {epoch}")
            break

    model.load_state_dict(best["state"])
    result = {"model": "2-layer GCN on a learned 128-d vector per drug, MLP on [h_u || h_v]",
              "seed": SEED, "config": config, "lr": args.lr, "best_epoch": best["epoch"],
              "train_seconds": round(time.time() - started, 1),
              "message_passing": {"val": "train edges", "test": "train + val edges"},
              "val": evaluate(predict(model, train_edges, val_pairs), val_y, val_pairs,
                              np.bincount(split["train_pos"].ravel(), minlength=n)),
              "test": evaluate(predict(model, train_val_edges, test_pairs), test_y, test_pairs,
                               np.bincount(np.concatenate([split["train_pos"], split["val_pos"]]).ravel(),
                                           minlength=n))}

    os.makedirs(os.path.dirname(args.model_out), exist_ok=True)
    torch.save({"state_dict": model.state_dict(), "config": config, "drug_ids": drug_ids.tolist()},
               args.model_out)
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w") as f:
        json.dump(result, f, indent=2)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
