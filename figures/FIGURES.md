The figure scripts use the released Excel workbook for city counts, hop counts, quantiles and pooled distributions. Temporary numeric adapters are written to the ignored cache. Generated figures stay outside the tracked source files.

Run the statistical figures from the repository folder with this command.

```sh
python figures/run.py --numeric
```

Choose a manuscript figure with this command. Repeating the figure option renders several figures.

```sh
python figures/run.py --figure 6 --figure 9
```

The default results workbook is `results/reproducibility_summary.xlsx`. The default local graph folder is `data/cities`. The default output folder is `generated/figures`. The environment variables below select other folders without editing the scripts.

```text
ROAD_FINGERPRINT_RESULTS
ROAD_FINGERPRINT_CITIES
ROAD_FINGERPRINT_FIGURES
ROAD_FINGERPRINT_CACHE
ROAD_FINGERPRINT_PATTERN_INPUTS
```

Figure 1 uses `draw_illustration_maps.py` for the Makkasan road map. Its original geographic crop was not preserved. The versioned default is a broader representative map around the landmark area, with 1338 retained nodes and 1647 edges. The explicit bounds and reconstruction status are stored in `inputs/makkasan_selection.json`. The photograph is excluded from the release.

Figure 2 uses `draw_equivalence.py`. The original four source graphs were not preserved. This generator draws three equivalent rooted graphs and one counterexample with new graph layouts. Its assertions verify the stated equivalence relation. This is an explanatory reconstruction rather than the original artwork.

Figure 3 uses `draw_illustration_maps.py` for the Ottawa road and graph panels. The original node list and crop were not preserved. A deterministic search across all Ottawa centers and neighborhoods from six through sixteen hops found one representative neighborhood with the same 273 vertices and 427 edges. Its stable node identities and reconstruction status are stored in `inputs/ottawa_selection.json`. Matching these counts does not establish recovery of the original crop. The generator verifies the selected node and edge counts before plotting.

Both figures use their versioned selection by default. An explicit file can replace either selection with the commands below. Accepted selection fields are also shown.

```sh
python figures/draw_illustration_maps.py --kind makkasan --selection data/illustrations/makkasan_selection.json
python figures/draw_illustration_maps.py --kind ottawa --selection data/illustrations/ottawa_selection.json
```

The deterministic search and geographic selection can also be rerun against the current local city graphs. It writes new selection metadata to the generated output folder and preserves the versioned defaults.

```sh
python figures/prepare_illustration_selections.py
```

```json
{
  "node_ids": ["example node identity"],
  "expected_nodes": 273,
  "expected_edges": 427
}
```

```json
{
  "bounds": [0.0, 0.0, 1.0, 1.0]
}
```

```json
{
  "root_id": "example node identity",
  "hop": 4
}
```

Figure 4 uses `draw_geneva_hop_search.py`. It selects the central 15 hop Geneva excerpt with the original rule, computes exact rooted equivalence classes and exports four separate panels. It also records the selected node identity and observed matching profile.

Figure 5 uses `draw_world_map.py`. City positions are versioned geographic metadata. Counts come from the Excel workbook and include Copenhagen in Denmark. Country outlines are required by this renderer and by the complete figure run. They are downloaded into ignored local data with the command below. Statistical figures do not require them. The downloader records the URL and file digest.

```sh
python figures/download_world_outline.py
python figures/run.py --figure 5
```

Figure 6 uses `draw_city_hop_heatmap.py`. It retains the current ranking and colors, including the lowest group of Geneva, Washington and Hong Kong Island and the highest group of Bangkok, Dubai and Melbourne.

Figure 7 uses `draw_bangkok_three_panel.py`. It verifies that the two displayed rooted neighborhoods match at 30 hops and differ at 31 hops. The graph pair and the plot cache are recomputed locally.

Figure 8 uses `draw_ranked_city_maps.py`. It retains the current six city map selection and excludes Bangkok from the high group because Bangkok has its own figure.

Figure 9 uses `draw_city_hop_separate.py`. The observed quantile markers and the smooth interpolation are kept separate in the code. The interpolation is a visual guide through observed integer hop values.

Figure 10 uses `draw_coverage_by_p99.py`. It reads complete city histograms from Excel, groups cities by the 99th percentile and checks all stored quantiles against the cumulative counts.

Figure 11 uses `draw_size_distributions.py`. All four groups are drawn natively with Matplotlib from the full finite hop histograms. The node thresholds are 10000, 50000 and 100000. City probabilities retain their full finite population denominator after the display cutoff. The dashed mean is the arithmetic mean across city distributions. No existing image is used as a template.

Figure 12 uses `draw_pooled_distributions.py`. Both bar charts are drawn natively from the pooled Excel counts. All finite nodes remain in the denominator when the hop display stops at seven. No existing image is read or patched.

Figure 13 uses `draw_partial_sketch.py` and `draw_city_match_projection.py`. The partial query has ten nodes, fifteen edges and four required open ends. The drawing has a regenerated layout. Every displayed city embedding is validated using the standalone matcher.

Figure 14 uses `draw_vertical_matches_with_road_thumbnails.py`. Thumbnail geometry is rendered directly from local graphs before the count chart is assembled. No preexisting thumbnail is bundled. Refreshed aggregate inputs are required by default.

Figure 15 uses `draw_global_patterns.py`. The fifteen diagrams are reconstructed from explicit graph structures with new Kamada Kawai layouts. Refreshed aggregate inputs are required by default.

Figure 16 uses `draw_simple_8_node_sketch.py` and `draw_mexico_unique_8_node_match.py`. The displayed Mexico City embedding is validated against the final eight node query.

Figure 17 uses `draw_road_sketch_13_nodes_unique.py` and `draw_beijing_unique_sketch_match.py`. The displayed Beijing embedding is validated against the final thirteen node query.

Figure 18 uses `export_layered_panels.py`. It renders the five observation stages from explicit query edges and representative node identities. Road geometry is generated from local graphs. Stage counts are stored separately from the geometry and must be refreshed when the study inputs change.

The historical aggregate illustration seeds are marked in `inputs/pattern_status.json`. They originally used the former Copenhagen village network. They are not the corrected 53 city result. Recompute all repeated pattern counts and progressive matching counts with the command below. It writes complete per city caches, refreshed illustration inputs and an Excel results workbook.

```sh
python figures/recompute_patterns.py
```

The repeated pattern analysis uses only centers with finite uniqueness hop, matching the original global pattern population. The partial and progressive sketch searches test every center in every city. Canonical forms retain loops, parallel edges and the distinguished root. Coordinates are used only for drawing.

The unique sketch command tests the final eight and thirteen node queries across all current city graphs. It writes an Excel workbook and explicit matched node identities. A center contributes once even if several embeddings exist at that center.

```sh
python figures/unique_sketches.py
```

The discovery function derives a rooted query and its open ends from an explicit seed. This makes candidate generation inspectable without repeating abandoned exploratory layouts.

```sh
python figures/unique_sketches.py --city mexico_city --discover-root 1395435615 --discover-hop 2
```

Refreshed aggregate inputs in `inputs/current` are selected automatically when that folder exists. The environment variable `ROAD_FINGERPRINT_PATTERN_INPUTS` can select another generated input folder. Historical artwork can be rendered deliberately by setting `ROAD_FINGERPRINT_ALLOW_HISTORICAL=1`. This option does not mark historical counts as corrected results.

Graph replay from Excel preserves exact topology and node coordinates. When original curved road geometry or historical boundary polygons are unavailable, the map helper uses straight segments and the node extent. Those maps preserve the topology but have regenerated geometry. Exact historical road curvature requires the original source data.

The corrected versioned overlay belongs to the released reference topology. Its flags are not a dataset digest check. Recompute and select new pattern inputs after changing road sources or graph boundaries.
