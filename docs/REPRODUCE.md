# Reproduction guide

Run commands from the repository root after installing the pinned requirements with Python 3.12 or later.

## Validate the released workbooks

```sh
python tools/validate_results.py --results-dir results
python -m unittest discover -s tests -v
python figures/validate_algorithms.py
```

Validation checks all 53 node workbooks, edge identities and multiplicities, per city degree counts and the pooled summaries. No map download is needed for these checks.

## Replay one city from Excel

```sh
road-fingerprinting replay --nodes-workbook results/cities/copenhagen.xlsx --edges-workbook results/topology/copenhagen_edges.xlsx --slug copenhagen --name Copenhagen --output data/cities/copenhagen --no-distances --expected
```

The node workbook provides the original OSM identities, coordinates and descriptive metadata. The edge workbook provides every retained source, target and edge key. The loader checks that every endpoint exists and that the reconstructed degrees equal the saved degrees. It preserves parallel connections and loops.

The replay command recomputes uniqueness rather than trusting the stored uniqueness column. Its checkpoints can be reused after an interruption. The distance option controls descriptive distance metrics only and does not change the graph matching rule.

## Replay all cities

```sh
python tools/replay_all.py --jobs 4 --expected
```

Use `--city copenhagen geneva` for a smaller selection. The default omits descriptive distance calculations. Add `--distances` when those additional metrics are required. Choose a worker count that fits local memory.

## Evaluate the theoretical model

```sh
road-fingerprinting expected --nodes-workbook results/cities/copenhagen.xlsx --slug copenhagen --name Copenhagen --output generated/copenhagen_expected.json
```

The default settings use 50,000 branch particles and 100,000 root particles, a horizon of 16 and repeat index 2. The planted modularity assumption is 0.95. The clustering scenarios are combined before conditioning on uniqueness within the horizon. The repeat index selects the deterministic random seed rather than requesting multiple runs. The released summary workbook records the assumptions, complete model curves and resulting comparison.

## Rebuild from road source data

```sh
road-fingerprinting fetch --config config/study_manifest.json --city copenhagen --data-dir data/cities
road-fingerprinting run --config config/study_manifest.json --city copenhagen --data-dir data/cities --jobs 1 --no-distances --expected
```

Fetching uses explicit OSM object identities and country checks. Mumbai uses the declared union of two districts. Every road query uses the recorded snapshot date. The source provenance file distinguishes requested dates from server replication timestamps.

Nominatim returns current boundary geometry. Supply an archived boundary with `--boundary-file` when exact boundary replay is required. Exact historical curved road geometry requires the original raw source files and coverage. Excel replay is the independent route for reproducing the released topology and numerical results without relying on those external services.

## Draw the figures

```sh
road-fingerprinting figures --numeric
road-fingerprinting figures --figure 6 9 10 11 12
```

Statistical figures read the numerical Excel summary directly. City maps and location projections additionally use locally reconstructed graphs. Read `figures/FIGURES.md` for the full mapping from manuscript figures to scripts, illustration selections and refreshed pattern inputs.

Figure 5 and the complete figure run require country outlines first. Run `python figures/download_world_outline.py` before drawing them. The statistical figures need no geographic download.

The versioned `figures/inputs/current` pattern counts belong to the released reference graphs. Exact Excel replay can reuse this input folder. After downloading different roads, run `python figures/recompute_patterns.py` and `python figures/unique_sketches.py`, then select the generated inputs with `ROAD_FINGERPRINT_PATTERN_INPUTS`. Reference count flags do not certify a newly downloaded dataset.

Generated images, downloaded roads, graph files and caches remain in ignored local directories. None are part of the published repository.

## Export a recomputed analysis

After replaying all reference cities with `--expected`, assemble their outputs and export the numerical summary.

```sh
python tools/aggregate_results.py --analysis-dir data/cities --manifest config/study_manifest.json --output-dir generated/aggregate
python tools/export_results.py --source-root generated/aggregate --output-dir generated/results --summary-only --export-cities --export-topology
```

The aggregate command requires the saved model result for each city. Add `--compute-expected` if those model files have not been evaluated yet. A partial city selection is labelled as partial and is not accepted as the complete 53 city release.

The publication exporter validates the reference study counts. This route reproduces the reference topology from Excel. A changed road dataset can be analysed with the core commands but requires its own study validation expectations before publication export.

Set `ROAD_FINGERPRINT_RESULTS` to `generated/results/reproducibility_summary.xlsx` to draw the newly exported numeric results. The exporter preserves the canonical node and hop sheet schemas. The public exporter uses portable Python dependencies and requires no private spreadsheet service.

Use `python tools/export_results.py --help` for individual export options. Historical supplementary records are excluded by `--summary-only` because those records are separate from a new graph analysis.
