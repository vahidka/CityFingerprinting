# Data definitions

There are 53 study areas. Each has a node workbook in `results/cities` and an edge workbook in `results/topology`.

The node sheet `Dugumler` retains one record for every retained graph vertex. `osmid` is its stable identity. `degree` counts parallel edges separately and counts each loop twice. `minimum_unique_hop` records the analysis result. The workbook also retains the geographic coordinates and descriptive quantities from the original run.

Each `Edges` sheet contains `source`, `target` and `key`. These are identities rather than measurements. They are stored as text so spreadsheet software does not round them. A repeated endpoint pair with a different key is a distinct edge. A row whose source and target agree is a loop. The associated degree and metadata sheets provide independent reconstruction checks.

The 53 graphs contain 3,418,846 vertices and 4,863,758 edges. City level degree statistics describe this full graph population. The pooled uniqueness and degree distributions in Figure 12 use the same 3,222,867 observations. These two degree populations are named separately in the summary workbook.

City quantiles use the nearest rank rule. The distribution plot cutoff does not change the population denominator. A city group mean averages the city probability distributions, whereas a pooled plot sums node counts before dividing by its pooled population.

The `current_pattern_results.xlsx` workbook contains the corrected top three structures at each of hops one to five, five observation stages, per city partial sketch counts and the final eight and thirteen node query counts. Its dataset version matches `figures/inputs/current`. The selected pattern counts were independently checked across all 53 city archives after replacing the Copenhagen input.

Supplementary pattern and sketch records carry explicit dataset versions. Records based on the previous Copenhagen village input remain historical. Refreshed experiments have their own corrected source identities and counts. Historical records must not be used as the corrected 53 city totals.

The map drawing code uses coordinates and optional curved geometry for presentation. The exact matching code does not compare those quantities.
