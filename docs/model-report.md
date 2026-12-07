# Model report and model card: PharmGraph GCN

What the model is, what it was trained and tested on, how well it does, where it fails, and how
to rebuild it. Every number here comes from `ml/experiments/gcn_metrics.json`,
`ml/experiments/gcn_evaluation.json`, `ml/experiments/confidence_bands.json` or a run recorded in
`docs/testing.md`.

## Model

| | |
|---|---|
| Task | Link prediction: does a drug pair with no documented interaction look like one that interacts? |
| Output | A score from 0 to 1 per pair; the app shows only scores of 0.50 and above, in three bands |
| Architecture | A learned 128-number vector per drug → two `GCNConv` layers (256, then 64) over the documented-interaction graph → MLP on the two drug vectors side by side, averaged over both orders → sigmoid |
| Follows | DPDDI, Feng, Zhang and Shi, BMC Bioinformatics 21:419 (2020): GCN embeddings from the interaction network, pair features into a deep network |
| Input | Only the graph of documented interactions. No chemistry, doses or patient data |
| Code | `ml/models/gcn_ddi.py` (train and evaluate), `ml/models/export_gcn.py` (bands and serving file) |
| Served by | `POST /api/v1/interactions/predict`, reading `ml/artifacts/gcn_serving.npz` with NumPy |
| Version | Trained 2026-11-19, seed 42, best epoch 483 of 500 |

## Intended use

A second section on the results page, under the documented interactions, that points out drug
pairs worth asking a pharmacist about. It is a student decision-support prototype.

Not for: deciding whether to take, stop or combine drugs; judging how serious an interaction is
(it gives no severity); drugs outside our 1,706; any clinical or commercial use.

## Data

- Graph: the TDC DrugBank DDI set, 191,392 documented pairs over 1,705 drugs (one drug, DB11630,
  has no fingerprint and is left out of the ML graph).
- Split by pair, 70/15/15, seed 42 (`ml/graph/split_edges.py`): 133,974 train, 28,708 validation,
  28,710 test positive pairs, each with the same number of random non-interacting pairs. No pair
  is in two parts.
- The split is by pair, so every test drug is a node of the training graph (23 of them have no
  training edge). This is a test of new pairs between known drugs, not of new drugs.
- Negatives are uniform random pairs with no record. Absence of a record is not proof of no
  interaction, so some "negatives" may really interact.

## Training

Message passing sees only edges the model may know: train edges while training and for
validation, train + validation edges for test. Each epoch, 20% of the train positives are hidden
from the graph and used as targets, with the same number of fresh random negatives that are never
a train positive or any validation or test pair. Binary cross-entropy, Adam (learning rate 0.01),
dropout 0.3, early stopping on validation AUPR with patience 100, up to 500 epochs. About 8.5
minutes on a CPU.

## Results

Test set: 57,420 pairs (half interacting). AUPR is the main score.

| Model | AUROC | AUPR | F1 at 0.5 |
|---|---|---|---|
| Random scores | 0.502 | 0.501 | 0.503 |
| Logistic regression on the two fingerprints | 0.875 | 0.858 | 0.811 |
| Degree product, no learning | 0.880 | 0.870 | 0.798 |
| **GCN** | **0.975** | **0.974** | **0.919** |

The degree product scores a pair by how many documented partners each drug has. It is there to
show the GCN learned more than "popular drugs interact".

Pairs where a drug has fewer than 5 known edges (5,159 test pairs, few of them interacting):

| Model | AUROC | AUPR |
|---|---|---|
| Degree product | 0.561 | 0.033 |
| GCN | 0.732 | 0.091 |

That is why the API refuses drugs with fewer than 5 documented interactions.

Validation: AUROC 0.975, AUPR 0.975, F1 0.918.

![Precision–recall and ROC curves on the test pairs, GCN against the degree product](img/gcn_pr_roc.png)

### At the 0.50 threshold

From `python -m ml.models.evaluate_gcn` (test pairs, message passing over train + validation
edges):

| | Called interacting | Called not interacting |
|---|---|---|
| Really interacting (28,710) | 27,169 | 1,541 |
| Not recorded (28,710) | 3,270 | 25,440 |

Precision at the top of the ranking: the 100 and 1,000 highest-scored test pairs are all real
interactions; the top 10,000 are 99.74%.

### Error analysis: where it goes wrong

Test pairs split by the less-connected drug of the two (its number of documented partners the
model could see):

| Fewer partners of the two | Pairs | Interacting | AUPR | False positive rate | False negative rate |
|---|---|---|---|---|---|
| 0 | 434 | 12 | 0.218 | 0.000 | 1.000 |
| 1–4 | 4,725 | 47 | 0.098 | 0.001 | 1.000 |
| 5–19 | 5,651 | 301 | 0.653 | 0.007 | 0.608 |
| 20–99 | 13,165 | 3,659 | 0.901 | 0.083 | 0.153 |
| 100+ | 33,445 | 24,691 | 0.983 | 0.279 | 0.030 |

The plan expected false positives on sparse drugs; it is the other way round. On drugs with few
partners the model almost never says "interacts" and misses every real interaction (false
negative rate 1.0 below 5 partners). False positives sit on heavily connected drugs: in the 100+
group, 28% of the unrecorded pairs score 0.50 or more. The ten most confident false positives
(scores 0.98 to 0.997) are all between drugs with 115 to 777 documented partners, for example
deferasirox + luliconazole and phenobarbital + fusidic acid. Some of these may be real
interactions missing from TDC, but none has been checked, so they count as errors here.

What this means for the app: drugs under 5 partners are refused (their predictions would only be
misses), and a high score between two drugs with many partners deserves the most scepticism.

Data and model fingerprints for this evaluation: `edge_split.npz` SHA-256 `dcd3766c…6e1765`,
`gcn_ddi.pt` SHA-256 `3faba0e6…335095` (full values in `gcn_evaluation.json`).

## Confidence bands

Set on validation pairs by `export_gcn.py`: a band starts at the lowest score where precision
among pairs scored at or above it reaches the target.

| Band | Starts at | Precision at or above | Interacting validation pairs kept |
|---|---|---|---|
| low | 0.50 | 0.891 | 94.7% |
| medium | 0.7797 | 0.950 | 83.8% |
| high | 0.8969 | 0.980 | 69.5% |

The validation set is half interacting pairs. Among real unrecorded drug pairs interactions are
much rarer, so real precision in each band is lower than shown.

## Limitations and risks

- **Optimistic test.** Random negatives are easier than real non-interacting pairs, and every
  test drug was seen in training. Expect lower scores in real use.
- **Cold start.** A drug's vector is learned only through its edges. Drugs with few documented
  partners get almost no signal (AUPR 0.091 above), and new drugs can't be scored at all.
- **Test set looked at more than once.** Each training run reports test scores, and four runs did
  before the final settings (`docs/testing.md`). Settings were only changed on validation numbers,
  but the test score is not untouched.
- **One seed, one split.** No spread across seeds is known.
- **No severity, no mechanism.** The score says "looks like a pair that interacts", nothing about
  how or how badly.
- **Inherits the source's gaps.** Drugs that are well studied have more documented partners and
  get more confident scores; that reflects research attention, not only pharmacology.
- **Not clinically validated.** No predicted pair has been checked against newer sources or
  literature. Warfarin + daunorubicin at 0.98 is a model score only.

## How the app keeps it safe

Predictions are in their own section and never mixed with documented results; they
carry no severity; documented pairs are never scored; refused and low-score pairs are listed with
the reason, never as "safe"; every prediction shows the disclaimer. The results page also shows
which drugs the two have in common, so a reader can see what the model was looking at.

## Reproducibility

The rebuild commands are in `docs/README.md` ("Data pipeline"); every step uses seed 42 and the
library versions pinned in `ml/requirements.txt`. Training is not bit-for-bit repeatable on a CPU:
a retrain with the same seed gave test AUPR 0.9733 against 0.9744 (`docs/testing.md`).
