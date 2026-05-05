# Ghaffar Farm Autocharter

Vendored copy of the Autocharter chart gallery, wiped to a blank slate for the
Ghaffar Farm investment deck.

## Run

```bash
cd autocharter
node scripts/serve.js 4173
# open http://127.0.0.1:4173/
```

## State

- Built-in `FIGS`, `QA_FIXTURE_CATALOG`, `DEMO_PROJECT_SPECS`, and
  `CATEGORY_SEEDS` are all empty arrays.
- Default project on first load: **Ghaffar Farm** (single empty project).
- localStorage namespace: `ghaffarFarmAutocharterWorkspace` (independent from
  the original Autocharter so prior browser state does not leak in).

## Workflow

1. Start the server.
2. In the sidebar, paste/drop CSV or XLSX data → the importer auto-detects the
   shape and creates a chart.
3. Curate categories, edit titles/colors, save the project file (JSON) for
   handoff.

## Source

Forked from `Projects/Autocharter/index (5).html`. See that folder for the
fixture-driven QA harness; this trimmed copy is for production deck data only.
