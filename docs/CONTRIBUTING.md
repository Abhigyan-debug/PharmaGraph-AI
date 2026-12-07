# Contributing

How to set up, what to run before a commit, and the rules that keep the app honest.

## Setup

Follow `docs/README.md`: Python 3.10 venv in `.venv`, Node 20+, PostgreSQL 17, `.env` in the repo
root, the data pipeline, then `app.seed`. Raw data files come from the sources in
`data/README.md`; compare them with `data/checksums.txt`.

## Before you commit

```powershell
cd backend
..\.venv\Scripts\python.exe -m pytest          # API tests; DB tests skip without the seeded database
cd ..
.venv\Scripts\python.exe -m pytest ml/tests    # model tests, no data needed
cd frontend
npm run build                                  # catches JSX and import errors
npm audit                                      # known vulnerabilities in frontend packages
```

Before adding or upgrading a Python package, check it with `pip-audit` (run from its own venv so
it doesn't end up in the project's).

GitHub runs the same checks on every push to main and every pull request
(`.github/workflows/ci.yml`, the "CI" tab on GitHub). A red run means don't merge. The database
tests skip there, so run them locally before you push changes to the API.

If you changed what the user sees, open it in the browser (`npm run dev`) in both themes and at
phone width. Record what you checked, with the date and the real result, in `docs/testing.md`.

## Commit messages

`type(scope): what changed`, as in the history: `feat(ml): …`, `feat(api): …`,
`feat(frontend): …`, `test(api): …`, `docs: …`, `data: …`, `refactor(…): …`, `chore: …`; use
`fix(…): …` for bug fixes. One topic per commit.

## Rules that are not negotiable

- **Never commit data.** `data/raw/`, `data/processed/`, `ml/artifacts/`, `*.parquet`, `*.npz`
  and `*.pt` are ignored. DDInter is CC BY-NC-SA and KEGG and Ayvaz can't be redistributed. Add
  a line to `data/checksums.txt` for any new input file.
- **Keep documented and predicted apart.** Every result carries `result_type`; the two never go
  in one list.
- **Never invent a severity.** Unmapped is `unknown`; predictions have none.
  "Contraindicated" only from a source label.
- **No record is not safe.** Anything that lists pairs must say so.
- **Keep the source.** Every interaction keeps its `source` and raw severity labels.
- **No secrets in code.** Settings come from `.env` (`backend/app/core/config.py`).

## Docs to update with a change

| You changed | Update |
|---|---|
| Anything you tested | `docs/testing.md` |
| The model, its data or its scores | `docs/model-report.md` |
| Setup, commands or the pipeline | `docs/README.md` |
| What the project covers, or a data source | `docs/scope.md` |
| A limitation users should know | the app's Limitations page (`frontend/src/components/SafetyPanel.jsx`) |

Explain why a change was made in its commit message and in a comment beside the code it concerns.

## Reporting problems

Use the GitHub issue templates: bug report, data issue (wrong severity, bad ID mapping, changed
source file) or task. Anything where a prediction was shown as documented, or a severity no
source gave, is fixed first.
