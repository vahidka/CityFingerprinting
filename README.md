# CityFingerprinting

This repository contains the analysis code and numerical workbooks for a study of location identification from road connectivity in 53 cities. It also contains the code used to draw the road maps and statistical figures. Rendered maps and manuscript PDFs are excluded.

The reference graph represents junctions and road endpoints as vertices. Retained car accessible roads become undirected edges. Parallel roads and loops are preserved. Matching uses connectivity and the selected centre only. Coordinates, road lengths, angles, road names and traffic direction are not matching attributes.

## Published numerical results

The `results/cities` directory contains one Excel workbook per city with the vertex results and calculation metadata. `results/reproducibility_summary.xlsx` consolidates the network statistics, hop histograms, quantiles and theoretical predictions. The `results/topology` workbooks contain every retained connection, so all 53 graph topologies can be rebuilt without downloading maps. `results/current_pattern_results.xlsx` contains the corrected pattern and sketch experiments. The separate supplementary workbook preserves explicitly labelled historical numerical records.

File sizes and SHA256 checksums for all 109 Excel workbooks are recorded in `config/result_files.json`.

The corrected Copenhagen study area is Copenhagen Municipality in Denmark. Its network has 7,137 vertices and 10,411 edges. The 99th percentile is five hops and the maximum is seven hops. It replaces a geocoding error that previously selected a small village in New York.

Across the 53 cities the reference graphs contain 3,418,846 vertices. The pooled hop and degree distributions use the same 3,222,867 observations. Three to five hops account for 91.914466 percent of those observations. The pooled 99th percentile is seven hops, with 99.514904 percent covered by that hop. These pooled quantities are not a claim that every city reaches 99 percent at seven hops.

## Installation

Use Python 3.12 or later. The dependency versions are those used to validate this release.

```sh
python -m venv .venv
python -m pip install -e .
```

Activate the virtual environment with the command appropriate for your operating system before installing. No package requires a private runtime or a machine specific directory.

## Reproduction workflow

The study manifest in `config` records the selected places and available source provenance. Downloads and generated files belong under `data` and `generated`. Both directories are ignored by Git.

The analysis stages are source acquisition, car road filtering, graph construction, exact uniqueness analysis, numerical export and figure generation. The command reference in `docs` describes the implemented entry points and their inputs.

A complete city analysis can be substantially more expensive than redrawing a figure from the released workbooks. Start with a single city and reuse checkpoints before running all 53 cities. Separate city jobs may run in parallel. Network services should be queried with their documented rate limits.

## What exact reproduction requires

OpenStreetMap changes over time. The place identifier, boundary, requested road snapshot and server replication date describe different parts of the source provenance. They must not be substituted for one another. A fresh current download is a new dataset even when it has the same city name.

Raw OSM responses and graph files are not bundled. Excel replay preserves the exact reference topology and recomputes the numerical analysis independently. The code also downloads and rebuilds networks, while provenance checks detect changes from the archived reference. Recovering the original source coverage and boundary is additionally required for exact historical road curvature. Newly acquired roads define a separate dataset and may produce different results.

## Numerical conventions

The uniqueness hop is the first integer hop at which the rooted neighbourhood has no isomorphic rooted neighbourhood at another vertex in the same city graph. The comparison preserves the root and the multiplicity of every connection. Sketch searches across cities are a separate experiment and do not change these city level uniqueness values.

Quantiles use the nearest rank definition. Each city retains its full histogram denominator when a plot stops at its 99th percentile. The dashed distribution curve for a size group is the arithmetic mean of city distributions. Pooled distributions weight each observation once instead. The theoretical expected hop is a model estimate under the stated assumptions and particle settings, rather than an identity determined by the vertex and edge counts alone.

## Repository contents

| Directory | Purpose |
| --- | --- |
| `src/road_fingerprinting` | Portable network construction and analysis |
| `figures` | Statistical figures, map drawing and sketch experiments |
| `config` | Study selection and provenance |
| `results` | Numerical results in Excel format |
| `tools` | Export and validation utilities |
| `tests` | Small graph and consistency checks |
| `docs` | Reproduction steps and data definitions |

## Road data attribution

Road data are from OpenStreetMap contributors and are subject to the Open Database License. Generated maps should retain the applicable attribution when distributed. No third party photograph is included in this repository.
