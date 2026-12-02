import numpy as np
import torch

from ml.models.gcn_ddi import GCNDDI, undirected


def toy_model():
    torch.manual_seed(0)
    model = GCNDDI(n_drugs=5, in_dim=8, hidden=8, out=4)
    model.eval()
    return model, undirected(np.array([[0, 1], [1, 2], [3, 4]]), 5)


def test_score_does_not_depend_on_pair_order():
    model, edges = toy_model()
    h = model.encode(edges)
    pairs = torch.tensor([[0, 2], [1, 4]])
    assert torch.allclose(model.decode(h, pairs), model.decode(h, pairs.flip(1)))


def test_one_score_per_pair():
    model, edges = toy_model()
    assert model.decode(model.encode(edges), torch.tensor([[0, 1], [2, 3], [0, 4]])).shape == (3,)
