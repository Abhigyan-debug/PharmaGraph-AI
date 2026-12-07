# PharmGraph AI

A drug–drug interaction checker. Pick 2–10 medicines, by name or from a photo of a printed
prescription (read in the browser, never uploaded), and it shows two separate lists: the
interactions documented in drug databases, with severity where a source gives one, and the
interactions a graph neural network predicts but nobody has confirmed.

Decision-support prototype for a GLA University project (Neural Cyphers T-100). It doesn't
prescribe and stores no patient data.

## Folders

```
PharmaGraph-AI/
├── backend/            FastAPI app
│   ├── app/
│   │   ├── api/routes/     endpoints (drugs, interactions)
│   │   ├── core/           config, database, errors, request logging
│   │   ├── models/         database tables and request/response shapes
│   │   ├── services/       search, interaction lookup, severity rules
│   │   ├── main.py
│   │   └── seed.py         loads the pipeline tables into PostgreSQL
│   ├── tests/
│   └── requirements.txt
├── frontend/           React + Vite
│   └── src/
│       ├── components/     Landing, SearchPanel, PrescriptionReader, ResultsPanel, SafetyPanel, …
│       ├── api.js          calls the backend
│       └── App.jsx
├── ml/
│   ├── pipelines/      data pipeline, run in the order below
│   ├── graph/          edge split and PyG graph
│   ├── models/         baseline, GCN training, export for serving, evaluation
│   ├── tests/          model tests
│   ├── experiments/    model scores (committed)
│   ├── artifacts/      trained model files (not committed)
│   └── requirements.txt
├── data/               README and checksums are committed; raw/ and processed/ are not
└── docs/               all project documents (list below)
```

The frontend also has `e2e/check-flow.cjs`, the end-to-end check of the main flow.

## Production deployment

| Component | Host | URL |
|---|---|---|
| Frontend | Vercel | [pharma-graph-ai.vercel.app](https://pharma-graph-ai.vercel.app/) |
| Backend API | Render | [pharmagraph-ai.onrender.com](https://pharmagraph-ai.onrender.com) |
| Database | Supabase | Hosted PostgreSQL |

The deployed frontend uses the Render API, which connects to the Supabase PostgreSQL database.
The API health check is available at [pharmagraph-ai.onrender.com/health](https://pharmagraph-ai.onrender.com/health).

## Documents

| Document | What's in it |
|---|---|
| `docs/scope.md` | What the project is for, its sources and its boundaries |
| `docs/model-report.md` | The GCN: data, training, results, curves, error analysis, limits |
| `docs/testing.md` | Every check that was run, with its date and real result |
| `docs/CONTRIBUTING.md` | Setup, checks before a commit, and the rules that keep results honest |

What users are told about the app's limits is on its Limitations page (`#/about/limitations`).

## Setup

Python 3.10, Node 20+ and PostgreSQL 17.

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install torch==2.14.1 --index-url https://download.pytorch.org/whl/cpu
.venv\Scripts\python.exe -m pip install -r backend/requirements.txt -r ml/requirements.txt
cd frontend; npm install; cd ..
```

Database: one user and one database, both `pharmgraph`.

```powershell
$psql = "C:\Program Files\PostgreSQL\17\bin\psql.exe"
& $psql -U postgres -h localhost -c "CREATE ROLE pharmgraph LOGIN PASSWORD '<password>';"
& $psql -U postgres -h localhost -c "CREATE DATABASE pharmgraph OWNER pharmgraph;"
```

Then create `.env` in the repo root (Git ignores it) with:

```
DATABASE_URL=postgresql+psycopg://pharmgraph:<password>@localhost:5432/pharmgraph
```

`MODEL_PATH` defaults to `ml/artifacts/gcn_serving.npz`. If an older `.env` sets it to
`ml/artifacts/gcn_ddi.pt`, change or remove that line, or `/predict` fails.

When the site is served over HTTPS, also set `HTTPS=true` (marks the session cookie `Secure`
and turns on HSTS). Leave it unset for local `http://` development, or sign-in won't stick.

## Data pipeline

The raw files go in `data/raw/`; `data/checksums.txt` lists every file and its source, and
`data/README.md` and `docs/scope.md` say why each source is used. From the repo root:

```powershell
.venv\Scripts\python.exe -m ml.pipelines.map_ddinter_ids
.venv\Scripts\python.exe -m ml.pipelines.load_ayvaz
.venv\Scripts\python.exe -m ml.pipelines.load_kegg
.venv\Scripts\python.exe -m ml.pipelines.merge_severity
.venv\Scripts\python.exe -m ml.pipelines.fetch_pubchem_names
.venv\Scripts\python.exe -m ml.pipelines.build_tables
.venv\Scripts\python.exe -m ml.pipelines.quality_report
.venv\Scripts\python.exe -m ml.pipelines.featurize
.venv\Scripts\python.exe -m ml.pipelines.conformers
.venv\Scripts\python.exe -m ml.pipelines.identifiers
.venv\Scripts\python.exe -m ml.pipelines.descriptions
.venv\Scripts\python.exe -m ml.pipelines.drug_uses
.venv\Scripts\python.exe -m ml.graph.split_edges
.venv\Scripts\python.exe -m ml.graph.build_graph   # optional: nothing reads its output (plan commit 20)
.venv\Scripts\python.exe -m ml.models.baseline_sklearn
.venv\Scripts\python.exe -m ml.models.gcn_ddi
.venv\Scripts\python.exe -m ml.models.export_gcn
.venv\Scripts\python.exe -m ml.models.evaluate_gcn
```

`load_kegg` and `fetch_pubchem_names` call public APIs and take a while the first time; both
cache what they fetch and pick up where they stopped. `split_edges`, `build_graph` and
`baseline_sklearn` build the graph and score the baseline (about a minute). `gcn_ddi` trains the
GCN on the CPU (about 8 minutes), saves it to `ml/artifacts/gcn_ddi.pt` and its scores to
`ml/experiments/gcn_metrics.json`. `export_gcn` (a few seconds) sets the confidence bands and
writes `ml/artifacts/gcn_serving.npz`, the file the predict endpoint reads; rerun it after every
retrain. `evaluate_gcn` writes the confusion matrix, error analysis and data hashes to
`ml/experiments/gcn_evaluation.json` and the curves to `docs/img/gcn_pr_roc.png`.

### Optional: what each drug may treat, and AI summaries

Two more steps fill "May treat" and the "In simple words" summary on drug pages and check results.
Without them the app works and leaves those parts out.

```powershell
.venv\Scripts\python.exe -m ml.pipelines.drug_conditions
$env:GEMINI_API_KEY = "<your key from aistudio.google.com>"
.venv\Scripts\python.exe -m ml.pipelines.ai_explanations --limit 20   # trial: check these first
.venv\Scripts\python.exe -m ml.pipelines.ai_explanations              # then the rest
cd backend; ..\.venv\Scripts\python.exe -m app.seed; cd ..
```

`drug_conditions` asks NLM's RxClass API for each drug's MED-RT "may treat" conditions (by the
RxCUI in the DDInter knowledge base; 1,227 drugs have one) and caches the answers in
`data/raw/rxclass_cache.json`. `ai_explanations` sends each drug's MeSH definition, MeSH classes and
MED-RT conditions to Google's Gemini (`gemini-3.5-flash-lite`) with the rule to reword only those
facts, and caches the answers in `data/raw/ai_explanations_cache.json`, so a rerun only asks about
drugs whose facts changed. It pauses 4 s between requests (`--pause`) to stay inside free-tier
limits. On Gemini's free tier Google may use what is sent to improve its products; only public
MeSH and MED-RT text is sent, never anything a user enters. Keep the key out of the repo: set it in
the terminal as above, not in a committed file.

## Run

```powershell
cd backend
..\.venv\Scripts\python.exe -m app.seed
..\.venv\Scripts\python.exe -m g
```

`seed` rebuilds only the drug tables; accounts and saved checks survive it. It needs
`conformers.parquet`, `identifiers.parquet`, `descriptions.parquet` and `uses.parquet`, so run those
pipeline steps first (`descriptions` and `drug_uses` ask NLM's MeSH service and cache answers in
`data/raw/mesh_cache.json` and `data/raw/mesh_uses_cache.json`). Restart
the API after a reseed so `/stats` is recomputed. If `--reload` stops
picking up changes on Windows (the log says "Reloading..." and nothing else), stop and start
uvicorn.

API docs at http://127.0.0.1:8000/docs. In another terminal:

```powershell
cd frontend
npm run dev
```

The app runs at http://localhost:5173.

## Tests

```powershell
cd backend
..\.venv\Scripts\python.exe -m pytest
```

The model tests run from the repo root and need no data files:

```powershell
.venv\Scripts\python.exe -m pytest ml/tests
```

The API tests use the seeded database and skip themselves if it isn't there.

GitHub Actions (`.github/workflows/ci.yml`) runs the model and backend tests, both dependency
audits and the production build on every push to main and every pull request, and keeps the
built site as the `frontend-dist` artifact on main. The database tests skip there.

With the API and `npm run dev` running, the end-to-end checks drive a real browser through search,
three drugs and both result sections, and through a prescription photo. Each prints its checks
and exits 0 only if all pass; the first also saves screenshots to the folder you give it:

```powershell
cd frontend
node e2e\check-flow.cjs <path to a playwright-core folder> $env:TEMP
node e2e\prescription-photo.cjs <path to a playwright-core folder>
```

The prescription reader needs no setup: `npm install` brings Tesseract.js and its English model,
and the build serves them from the site itself.
