#!/usr/bin/env python3
"""Export numeric research results to portable Excel workbooks.

The release contains workbooks rather than raw OSM, maps, or figure images.
This tool can rebuild the summary from the analysis JSON/CSV output directory,
or re-export an existing result workbook with the same values and table schema.
Use --payload for a JSON interchange consumed by an alternative Excel writer.
"""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
import math
from pathlib import Path
import shutil
import xml.etree.ElementTree as ET

DATASET_VERSION = "corrected53-copenhagen-dk-2026-12-03"
LEGACY_VERSION = "legacy53-before-copenhagen-dk-correction"
SUMMARY_NAME = "reproducibility_summary.xlsx"
SUPPLEMENT_NAME = "supplementary_numerical_results.xlsx"
NODE_COLUMNS = [
    ("osmid","OSM dugum ID"),("status","Durum"),("minimum_unique_hop","Minimum hop"),
    ("degree","Derece"),("distinct_neighbors","Farkli komsu"),("component_id","Bilesen ID"),
    ("component_nodes","Bilesen dugumleri"),("automorphism_orbit_size","Simetri grubu boyutu"),
    ("indistinguishable_witness_osmid","Ayirt edilemeyen dugum ID"),("previous_hop_witness_osmid","Onceki hop eslesmesi ID"),
    ("ego_nodes_at_unique_hop","Benzersiz altgraf dugumleri"),("ego_edges_at_unique_hop","Benzersiz altgraf kenarlari"),
    ("eccentricity_in_component","Bilesen eksantrikligi"),("mean_hops_to_component_nodes","Ortalama uzaklik (hop)"),
    ("local_clustering","Yerel kumelenme"),("core_number","Cekirdek sayisi"),("is_articulation","Kesme dugumu"),
    ("is_dead_end","Cikmaz sokak ucu"),("boundary_cut","Sinirda kesildi"),("hops_to_boundary_cut","Sinira uzaklik (hop)"),
    ("unique_ego_touches_boundary","Benzersiz altgraf sinira degiyor"),("longitude","Boylam"),("latitude","Enlem"),
]


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def digest(path):
    sha = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            sha.update(block)
    return sha.hexdigest()


def quantile(hist, percentile):
    rank = math.ceil(percentile * sum(hist.values()) / 100)
    cumulative = 0
    for value, count in sorted(hist.items()):
        cumulative += count
        if cumulative >= rank:
            return value
    raise ValueError("Empty hop population")


def add_table(tables, name, headers, rows):
    tables[name] = [headers] + rows


def manifest_path(source):
    source=Path(source)
    for relative in ("city_manifest.json","all_cities_drive/city_manifest.json"):
        path=source/relative
        if path.exists():
            return path
    raise FileNotFoundError(f"No city_manifest.json in {source} or its all_cities_drive directory")


def city_input_directory(source, slug, manifest=None):
    source=Path(source)
    manifest=manifest or {r["slug"]:r for r in read_json(manifest_path(source))}
    configured=manifest.get(slug,{}).get("analysis_directory")
    if configured:
        path=Path(configured)
        return path if path.is_absolute() else source/path
    return source/"all_cities_drive"/slug


def summary_tables(source):
    source = Path(source)
    features = read_json(source / "expected_h_city_features.json")
    theory = read_json(source / "previous_expected_h_all_cities_comparison.json")
    quantiles = read_json(source / "city_hop_percentiles.json")
    pooled = read_json(source / "pooled_distribution_data.json")
    source_manifest=manifest_path(source)
    manifest = {x["slug"]: x for x in read_json(source_manifest)}
    cities = features["cities"]
    models = {x["slug"]: x for x in theory["cities"]}
    qs = {x["slug"]: x for x in quantiles["cities"]}
    if len(cities) != 53 or len({x["slug"] for x in cities}) != 53:
        raise ValueError("Expected 53 unique cities")
    co = next(x for x in cities if x["slug"] == "copenhagen")
    if (co["nodes"], co["edges"], co["finite_hop_nodes"]) != (7137, 10411, 6789):
        raise ValueError("Copenhagen correction is absent; refuse obsolete village dataset")

    result, degrees, hops, percentiles, mixed, scenarios, curves, laws, horizons = [], [], [], [], [], [], [], [], []
    hop_total, degree_total = collections.Counter(), collections.Counter()
    max_hop = max(int(h) for x in cities for h in x["finite_hop_counts"])
    max_degree = max(int(k) for x in cities for k in x["degree_counts"])
    for city in cities:
        slug, name = city["slug"], city["name"]
        model, q = models[slug], qs[slug]
        hc = {int(k): int(v) for k, v in city["finite_hop_counts"].items()}
        dc = {int(k): int(v) for k, v in city["degree_counts"].items()}
        assert model["nodes"] == city["nodes"] and model["edges"] == city["edges"], slug
        assert sum(dc.values()) == city["nodes"], slug
        assert sum(k*v for k, v in dc.items()) == 2*city["edges"], slug
        assert sum(hc.values()) == city["finite_hop_nodes"] == q["nodes"], slug
        assert math.isclose(sum(k*v for k, v in hc.items()) / sum(hc.values()), city["finite_hop_mean"], abs_tol=1e-12), slug
        assert math.isclose(model["experimental_mean_h"], city["finite_hop_mean"], abs_tol=1e-12), slug
        hop_total.update(hc)
        degree_total.update(dc)
        result.append([slug, name, city["nodes"], city["edges"], city["finite_hop_nodes"], city["nodes"]-city["finite_hop_nodes"], city["mean_degree"], city["degree_second_moment"], city["degree_variance"], city["degree_entropy_nats"], city["excess_degree_mean"], city["mean_local_clustering_all_nodes"], city["finite_hop_mean"], city["finite_hop_q99"], max(hc), model["previous_model_expected_h_approx"], model["difference"]])
        for degree in range(1, max_degree+1):
            count = dc.get(degree, 0)
            degrees.append([slug, name, degree, count, city["nodes"], count/city["nodes"]])
        cumulative = 0
        for hop in range(1, max_hop+1):
            count = hc.get(hop, 0)
            cumulative += count
            hops.append([slug, name, hop, count, city["finite_hop_nodes"], count/city["finite_hop_nodes"], cumulative/city["finite_hop_nodes"]])
        for p, observed in zip(quantiles["percentiles"], q["hop_quantiles"]):
            assert quantile(hc, p) == observed, (slug, p)
            percentiles.append([slug, name, city["finite_hop_nodes"], p, observed])
        for h, value in enumerate(model["prior_mixed_cdf"], 1):
            mixed.append([slug, name, h, value])
        for horizon, mean in model["expected_mean_by_horizon"].items():
            horizons.append([slug, name, "C prior mixture", None, int(horizon), mean])
        for scenario in model["C_scenarios"]:
            c, parameters = scenario["assumed_clustering"], scenario["parameters"]
            closure = scenario["homogeneous_community_closure"]
            scenarios.append([slug, name, scenario["n"], c, scenario["seed"], scenario["finite_horizon_conditional_mean"], scenario["cdf_last_two_hop_gain"], scenario["conditional_mean_last_two_hop_change"], parameters["triangle_assignment_probability"], parameters["clustering_capacity"], parameters["recovered_mean_clustering"], parameters["mean_single_stubs"], parameters["mean_triangle_corners"], parameters["mean_degree"], closure["assumed_planted_modularity"], closure["blocks"], closure["intercommunity_edge_fraction"], closure["cross_fraction_of_single_edges"]])
            for row in scenario["curves"]:
                curves.append([slug, name, c, row["h"], row["raw_F_h"], row["sample_F_h"], row["conditional_root_mc_standard_error"], row["isotonic_F_h"]])
            for row in scenario["root_motif_law"]:
                laws.append([slug, name, c, row["s"], row["t"], row["probability"]])
            for horizon, mean in scenario["conditional_mean_by_horizon"].items():
                horizons.append([slug, name, "C scenario", c, int(horizon), mean])

    assert hop_total == {int(k): v for k, v in pooled["hop_counts"].items()}
    assert sum(hop_total.values()) == 3222867
    joint_input = list(csv.DictReader((source / "degree_hop_counts.csv").open(encoding="utf-8-sig")))
    joint = {(int(r["degree"]), int(r["minimum_unique_hop"])): int(r["node_count"]) for r in joint_input}
    joint_h, joint_d = collections.Counter(), collections.Counter()
    for (degree, hop), count in joint.items():
        joint_h[hop] += count
        joint_d[degree] += count
    assert joint_h == hop_total
    assert joint_d == {int(k): v for k, v in pooled["degree_counts"].items()}
    population = pooled["population"]
    ph, pd, cumulative = [], [], 0
    for hop in range(1, max_hop+1):
        count = hop_total.get(hop, 0)
        cumulative += count
        ph.append([hop, count, population, count/population, cumulative/population])
    for degree in range(1, max_degree+1):
        count = joint_d.get(degree, 0)
        pd.append([degree, count, population, count/population])

    tables = {}
    add_table(tables, "City Results", ["slug","city","nodes","edges","finite_hop_nodes","unresolved_nodes","mean_degree","degree_second_moment","degree_variance","degree_entropy_nats","excess_degree_mean","mean_local_clustering_all_nodes","finite_hop_mean","finite_hop_q99","max_hop","theory_expected_h","theory_minus_observed"], result)
    add_table(tables, "Hop Counts", ["slug","city","hop","node_count","population","probability","cumulative_probability"], hops)
    add_table(tables, "Degree Counts", ["slug","city","degree","node_count","population","probability"], degrees)
    add_table(tables, "Quantiles", ["slug","city","finite_hop_nodes","percentile","hop"], percentiles)
    add_table(tables, "Pooled Hops", ["hop","node_count","population","probability","cumulative_probability"], ph)
    add_table(tables, "Pooled Degrees", ["degree","node_count","population","probability"], pd)
    add_table(tables, "Degree Hop Joint", ["degree","hop","node_count","population","probability"], [[d,h,joint.get((d,h),0),population,joint.get((d,h),0)/population] for d in range(1,max_degree+1) for h in range(1,max_hop+1)])
    add_table(tables, "Theory Curves", ["slug","city","hop","prior_mixed_cdf"], mixed)
    add_table(tables, "Theory Scenarios", ["slug","city","nodes","assumed_clustering","seed","finite_horizon_conditional_mean","cdf_last_two_hop_gain","conditional_mean_last_two_hop_change","triangle_assignment_probability","clustering_capacity","recovered_mean_clustering","mean_single_stubs","mean_triangle_corners","mean_degree","assumed_planted_modularity","blocks","intercommunity_edge_fraction","cross_fraction_of_single_edges"], scenarios)
    add_table(tables, "Scenario Curves", ["slug","city","assumed_clustering","hop","raw_F_h","sample_F_h","conditional_root_mc_standard_error","isotonic_F_h"], curves)
    add_table(tables, "Root Motif Laws", ["slug","city","assumed_clustering","single_stubs","triangle_corners","probability"], laws)
    add_table(tables, "Theory Horizons", ["slug","city","model_case","assumed_clustering","horizon","conditional_mean_h"], horizons)
    source_files = ["expected_h_city_features.json", "previous_expected_h_all_cities_comparison.json", "city_hop_percentiles.json", "pooled_distribution_data.json", "degree_hop_counts.csv", source_manifest.relative_to(source).as_posix()]
    add_table(tables, "Sources", ["source_file","sha256","bytes","dataset_version"], [[f,digest(source/f),(source/f).stat().st_size,DATASET_VERSION] for f in source_files])
    metadata = [
        ["dataset_version", DATASET_VERSION], ["cities", len(cities)],
        ["total_graph_nodes", sum(c["nodes"] for c in cities)], ["total_graph_edges",sum(c["edges"] for c in cities)],
        ["finite_hop_nodes", population], ["unresolved_nodes",sum(c["nodes"] for c in cities)-population],
        ["graph_model", "Undirected driving multigraph. Self-loops and parallel edges retained for degree."],
        ["hop_population", "Finite minimum uniqueness hop vertices only. Unresolved vertices are excluded from hop means and quantiles."],
        ["degree_counts_population", "All retained graph vertices per city. Weighted degree count equals twice edge count."],
        ["pooled_degrees_population", "Only finite-hop vertices, same 3,222,867 vertices as Pooled Hops and Degree Hop Joint."],
        ["quantile_method", quantiles["quantile_method"]],
        ["clustering_definition", features["clustering_definition"]],
        ["theory_model", theory["model"]], ["theory_C_prior",theory["assumed_C_prior"]],
        ["theory_Q",theory["assumed_Q"]], ["theory_Q_scope",theory["Q_scope"]],
        ["theory_branches",theory["branches"]], ["theory_roots",theory["roots"]], ["theory_horizon",theory["horizon"]], ["theory_repeat",theory["repeat"]],
        ["theory_target",theory["numerical_target"]], ["theory_fit_to_measured_hops",theory["hops_used_to_fit_model"]],
        ["theory_MAE",theory["mean_absolute_error"]], ["theory_RMSE",theory["root_mean_squared_error"]], ["theory_mean_signed_error",theory["mean_signed_error"]],
        ["theory_max_horizon_difference",theory["maximum_numerical_horizon_difference"]],
        ["pooled_Q99",pooled["pooled_q99"]], ["pooled_hop_3_to_5_percent",pooled["hop_3_to_5_percent"]], ["pooled_degree_3_to_4_percent",pooled["degree_3_to_4_percent"]],
        ["pooled_cumulative_percent_at_hop7",pooled["cumulative_percent_at_hop7"]],
        ["Copenhagen_boundary_relation",2192363], ["Copenhagen_boundary_name",manifest["copenhagen"]["boundary_name"]],
        ["Copenhagen_snapshot",manifest["copenhagen"].get("download_snapshot", "")],
        ["supplementary_status","Historical sketch counts and alternative model experiments retain their original inputs. They are not represented as recomputed on corrected Copenhagen."],
    ]
    add_table(tables, "Metadata", ["key","value"], metadata)
    return tables, cities


def flatten(value, prefix=""):
    if isinstance(value, dict):
        for key, child in value.items():
            yield from flatten(child, f"{prefix}.{key}" if prefix else str(key))
    elif isinstance(value, list):
        for i, child in enumerate(value):
            yield from flatten(child, f"{prefix}[{i}]")
    elif value is not None:
        yield prefix, value


def supplement_tables(source, cities):
    source = Path(source)
    current = {x["slug"]: x for x in cities}
    tables, matches, roots, stages, totals = {}, [], [], [], []
    sketch_files = sorted(source.glob("road_sketch*_city_matches.json"))
    for file in sketch_files:
        for row in read_json(file):
            slug = row["slug"]
            stale = row["roots_tested"] != current[slug]["nodes"]
            status = "obsolete Copenhagen village input; not recomputed" if stale else "city node count unchanged; global 53-city study not recomputed"
            modes = ["internal", "open_ended"] if "internal_matches" in row else ["pattern"]
            for mode in modes:
                count = row.get(mode+"_matches", row.get("matches"))
                ids = row.get(mode+"_root_ids", row.get("root_ids",[]))
                assert count == len(ids)
                matches.append([file.name,slug,row["city"],mode,row["roots_tested"],count,current[slug]["nodes"],LEGACY_VERSION,status])
                for node in ids:
                    roots.append([file.name,slug,mode,str(node),LEGACY_VERSION,status])
    for name in ["road_sketch_three_stages.json","road_sketch_four_stages.json","road_sketch_five_stages.json"]:
        x = read_json(source/name)
        for i, stage in enumerate(x["stages"], 1):
            assert sum(stage["by_city"].values()) == stage["locations"]
            totals.append([name,i,stage["locations"],stage["cities"],x["roots_tested"],x["networks"],LEGACY_VERSION,"global totals not recomputed after Copenhagen correction"])
            for slug in current:
                stages.append([name,i,slug,stage["by_city"].get(slug,0),LEGACY_VERSION,"historical pattern counts; Copenhagen replacement not evaluated"])
    add_table(tables,"Sketch Matches",["source_file","slug","city","match_mode","roots_tested","matches","current_city_nodes","dataset_version","provenance_status"],matches)
    add_table(tables,"Match Root IDs",["source_file","slug","match_mode","root_osm_id","dataset_version","provenance_status"],roots)
    add_table(tables,"Stage Totals",["source_file","stage","locations","cities_with_matches","roots_tested","networks","dataset_version","provenance_status"],totals)
    add_table(tables,"Stage City Counts",["source_file","stage","slug","locations","dataset_version","provenance_status"],stages)
    extra_names = [f.name for f in source.glob("expected_h_*.json") if f.name not in {"expected_h_city_features.json"}]
    extra_names += ["four_small_road_sketch_matches.json","road_sketch_8_nodes_unique.json","road_sketch_13_nodes_unique_variant.json","sketch_matches_by_city_data.json","layered_match_samples.json"]
    # Preserve every scalar from the remaining analytical experiments, including
    # stochastic seeds and assumptions. Synthetic counterexamples have no city vintage.
    numbers, text, sources = [], [], []
    for name in sorted(set(extra_names)):
        file = source/name
        if not file.exists():
            continue
        version = "synthetic_graph_experiment" if "counterexample" in name or name == "expected_h_connected_hops.json" else LEGACY_VERSION
        status = "synthetic experiment; Copenhagen correction not applicable" if version.startswith("synthetic") else "retained original experiment; not a corrected53 rerun"
        sources.append([name,digest(file),file.stat().st_size,version,status])
        for key,value in flatten(read_json(file)):
            if isinstance(value,(int,float)) and not isinstance(value,bool):
                if not math.isfinite(value):
                    value = str(value)
                    text.append([name,key,value,version,status])
                else:
                    numbers.append([name,key,value,version,status])
            else:
                text.append([name,key,str(value),version,status])
    for file in sketch_files + [source/n for n in ["road_sketch_three_stages.json","road_sketch_four_stages.json","road_sketch_five_stages.json"]]:
        sources.append([file.name,digest(file),file.stat().st_size,LEGACY_VERSION,"not recomputed after Copenhagen geographic correction"])
    add_table(tables,"Numerical Experiments",["source_file","json_path","numeric_value","dataset_version","provenance_status"],numbers)
    add_table(tables,"Experiment Context",["source_file","json_path","value","dataset_version","provenance_status"],text)
    add_table(tables,"Sources",["source_file","sha256","bytes","dataset_version","provenance_status"],sources)
    add_table(tables,"Metadata",["key","value"],[
        ["scope","Archived numerical sketch matching, stage counts, alternative models and synthetic counterexamples. No maps or embedded images."],
        ["current_main_dataset",DATASET_VERSION], ["historical_city_dataset",LEGACY_VERSION],
        ["historical_graph_nodes",3411742],["current_graph_nodes",3418846],
        ["historical_Copenhagen_nodes",33],["current_Copenhagen_nodes",7137],
        ["global_uniqueness_claim_status","Historical global match counts and unique-location claims were not recomputed with the Denmark graph."],
        ["numeric_path_convention","JSON object keys separated by dots; arrays use zero-based [index]. All scalar numerical values are retained."],
    ])
    return tables


def write_xlsx(tables, destination):
    """Portable writer for future users; requires openpyxl, never the Codex runtime."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    wb = Workbook()
    wb.remove(wb.active)
    for name, matrix in tables.items():
        ws = wb.create_sheet(name)
        ws.sheet_view.showGridLines = False
        for row in matrix:
            ws.append(row)
        ws.freeze_panes = "C2" if matrix[0][:2] == ["slug","city"] else "A2"
        ws.auto_filter.ref = ws.dimensions
        for cell in ws[1]:
            cell.font = Font(name="Arial",size=10,bold=True,color="FFFFFF")
            cell.fill = PatternFill("solid",fgColor="334155")
            cell.alignment = Alignment(horizontal="center",vertical="center",wrap_text=True)
        ws.row_dimensions[1].height = 42
        for i, header in enumerate(matrix[0],1):
            width = min(44,max(14,len(str(header))*0.9+2))
            width={"Metric":48,"Value":112,"Konu":44,"Aciklama":112,"property":48,"key":44}.get(header,width)
            if header in {"source_file","json_path","provenance_status","value"}:
                width = {"source_file":49,"json_path":70,"provenance_status":66,"value":100}[header]
            ws.column_dimensions[get_column_letter(i)].width = width
            for column in ws.iter_cols(min_col=i,max_col=i,min_row=2):
                for cell in column:
                    cell.font = Font(name="Arial",size=10)
                    cell.alignment = Alignment(vertical="center")
                    if isinstance(cell.value,float):
                        cell.number_format = "General" if header == "numeric_value" else ("0.0000000000E+00" if 0 < abs(cell.value) < 1e-8 else "0.0000000000")
                    elif isinstance(cell.value,int):
                        cell.number_format = "#,##0"
        ws.sheet_properties.pageSetUpPr.fitToPage = True
    Path(destination).parent.mkdir(parents=True,exist_ok=True)
    wb.save(destination)


def city_tables(source, city, manifest=None):
    """Regenerate the canonical numeric city workbook from replayed CSV data."""
    source=Path(source)
    directory=city_input_directory(source,city["slug"],manifest)
    node_path=directory/"drive_nodes.csv"
    hop_path=directory/"drive_hop_distribution.csv"
    ids={"osmid","indistinguishable_witness_osmid","previous_hop_witness_osmid"}
    booleans={"is_articulation","is_dead_end","boundary_cut","unique_ego_touches_boundary"}
    decimals={"mean_hops_to_component_nodes","local_clustering","longitude","latitude"}
    records=[]
    with node_path.open(encoding="utf-8-sig",newline="") as stream:
        reader=csv.DictReader(stream)
        missing={key for key,label in NODE_COLUMNS}-set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"Node CSV missing canonical fields: {sorted(missing)}")
        for row in reader:
            values=[]
            for key,label in NODE_COLUMNS:
                raw=row[key]
                if raw=="":
                    value=None
                elif key in ids:
                    value=raw
                elif key=="status":
                    value={"unique":"Benzersiz","never_unique":"Simetrik"}.get(raw,raw)
                elif key in booleans:
                    if raw.lower() not in {"true","false","1","0"}:
                        raise ValueError(f"Invalid Boolean {key}: {raw}")
                    value=int(raw.lower() in {"true","1"})
                elif key in decimals:
                    value=float(raw)
                else:
                    value=int(raw)
                values.append(value)
            records.append(values)
    assert len(records)==city["nodes"],city["slug"]
    assert collections.Counter(r[3] for r in records)=={int(k):v for k,v in city["degree_counts"].items()},city["slug"]
    assert collections.Counter(r[2] for r in records if r[2] is not None)=={int(k):v for k,v in city["finite_hop_counts"].items()},city["slug"]
    hist=[]
    with hop_path.open(encoding="utf-8-sig",newline="") as stream:
        for row in csv.DictReader(stream):
            hist.append([int(row["hop"]),int(row["new_unique_nodes"]),int(row["cumulative_unique_nodes"]),float(row["unique_fraction"]),int(row["remaining_nonunique_nodes"]),float(row["iteration_seconds"])])
    tables={}
    add_table(tables,"Ozet",["Metric","Value"],[[k,v] for k,v in city.items() if isinstance(v,(int,float))]+[["dataset_version",DATASET_VERSION],["city",city["name"]]])
    add_table(tables,"Dugumler",[label for key,label in NODE_COLUMNS],records)
    add_table(tables,"Hop_Dagilimi",["Hop (k)","Ilk kez benzersiz","Toplam benzersiz","Tum dugumlerde oran","Hala belirsiz","Hesap suresi (s)"],hist)
    add_table(tables,"Yontem",["Konu","Aciklama"],[
        ["Dataset version",DATASET_VERSION],["Population","All retained graph vertices; unresolved minimum hops are blank."],
        ["Node source",node_path.name],["Node source SHA256",digest(node_path)],
        ["Hop source",hop_path.name],["Hop source SHA256",digest(hop_path)],
        ["Graph model","Undirected multigraph; loops and parallel edges retained."],
        ["Companion topology",f"../topology/{city['slug']}_edges.xlsx"],
    ])
    return tables


def reexport(source, destination):
    from openpyxl import load_workbook
    book = load_workbook(source,read_only=True,data_only=True)
    tables = {sheet.title: [list(row) for row in sheet.iter_rows(values_only=True)] for sheet in book}
    book.close()
    write_xlsx(tables,destination)


def iter_topology_tables(source, cities):
    """Convert canonical GraphML topology into temporary tables, retaining keys.

    The temporary JSON is an authoring interchange only. It is not part of the
    release, which distributes the exact numeric topology in Excel.
    """
    source=Path(source)
    manifest={r["slug"]:r for r in read_json(manifest_path(source))}
    for city in cities:
        path = city_input_directory(source,city["slug"],manifest)/"drive_graph.graphml"
        edges, nodes, degrees, pairs = [], set(), collections.Counter(), collections.Counter()
        loops = 0
        for event, elem in ET.iterparse(path,events=("end",)):
            tag = elem.tag.rsplit("}",1)[-1]
            if tag == "node":
                nodes.add(elem.attrib["id"])
                elem.clear()
            elif tag == "edge":
                a,b = elem.attrib["source"],elem.attrib["target"]
                key = elem.attrib.get("id","0")
                edges.append([a,b,key])
                degrees[a]+=1
                degrees[b]+=1
                pairs[tuple(sorted((a,b)))]+=1
                loops += int(a==b)
                elem.clear()
        assert len(nodes)==city["nodes"] and len(edges)==city["edges"],city["slug"]
        assert all(a in nodes and b in nodes for a,b,key in edges),city["slug"]
        hist=collections.Counter(degrees.get(node,0) for node in nodes)
        assert hist=={int(k):v for k,v in city["degree_counts"].items()},city["slug"]
        assert len({(min(a,b),max(a,b),key) for a,b,key in edges})==len(edges),city["slug"]
        tables={}
        add_table(tables,"Edges",["source","target","key"],edges)
        add_table(tables,"Degree Counts",["degree","node_count"],[[degree,hist[degree]] for degree in sorted(hist)])
        add_table(tables,"Metadata",["key","value"],[
            ["dataset_version",DATASET_VERSION],["slug",city["slug"]],["city",city["name"]],
            ["nodes",len(nodes)],["edges",len(edges)],["degree_sum",sum(degrees.values())],
            ["self_loop_edges",loops],["parallel_edges_beyond_first",sum(n-1 for n in pairs.values())],
            ["directed",False],["multigraph",True],
            ["source_file",path.relative_to(source).as_posix() if path.is_relative_to(source) else path.name],["source_sha256",digest(path)],
            ["node_results_workbook",f"../cities/{city['slug']}.xlsx"],
            ["edge_key_definition","Original GraphML edge id. Keys are local to each unordered endpoint pair, as in NetworkX MultiGraph."],
            ["node_id_definition","OSM node identifiers stored as text. Isolated nodes, if present, are retained by the companion node workbook."],
        ])
        yield city,tables


def topology_payloads(source, cities, destination):
    destination = Path(destination)
    destination.mkdir(parents=True,exist_ok=True)
    for city,tables in iter_topology_tables(source,cities):
        output=destination/(city["slug"]+"_edges.json")
        output.write_text(json.dumps(tables,ensure_ascii=False,allow_nan=False),encoding="utf-8")
        print(f"TOPOLOGY_PAYLOAD {city['slug']} {city['nodes']} {city['edges']}",flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root",type=Path,help="Analysis output directory containing corrected feature/theory JSONs and CSVs")
    parser.add_argument("--output-dir",type=Path,default=Path("results"))
    parser.add_argument("--payload",type=Path,help="Write interchange JSON for an external workbook author; do not author new Excel files")
    parser.add_argument("--copy-cities",action="store_true",help="Copy the 53 existing canonical per-node workbooks unchanged")
    parser.add_argument("--reexport",type=Path,help="Re-export all values of an existing workbook, preserving table schema")
    parser.add_argument("--destination",type=Path)
    parser.add_argument("--topology-payload-dir",type=Path,help="Write temporary per-city exact edge tables for the external workbook author")
    parser.add_argument("--export-topology",action="store_true",help="Export exact numeric topology workbooks with the portable openpyxl writer")
    parser.add_argument("--summary-only",action="store_true",help="Build the current summary without requiring historical supplementary experiment files")
    parser.add_argument("--export-cities",action="store_true",help="Regenerate canonical per-city Excel tables from replayed node/hop CSVs")
    parser.add_argument("--city",help="Restrict per-city copying/topology/city exports to one slug; the aggregate summary remains all53")
    args = parser.parse_args()
    if args.reexport:
        if not args.destination:
            parser.error("--reexport requires --destination")
        reexport(args.reexport,args.destination)
        return
    if not args.source_root:
        parser.error("--source-root is required unless --reexport is used")
    tables,cities = summary_tables(args.source_root)
    selected=[c for c in cities if args.city is None or c["slug"]==args.city]
    if not selected:
        parser.error(f"City slug is absent from the53-city dataset: {args.city}")
    supplement = {} if args.summary_only else supplement_tables(args.source_root,cities)
    payload = {SUMMARY_NAME:tables}
    if not args.summary_only:
        payload[SUPPLEMENT_NAME]=supplement
    if args.payload:
        args.payload.parent.mkdir(parents=True,exist_ok=True)
        args.payload.write_text(json.dumps(payload,ensure_ascii=False,allow_nan=False),encoding="utf-8")
    else:
        for name,tables in payload.items():
            write_xlsx(tables,args.output_dir/name)
    if args.copy_cities:
        dest = args.output_dir/"cities"
        dest.mkdir(parents=True,exist_ok=True)
        manifest={r["slug"]:r for r in read_json(manifest_path(args.source_root))}
        for city in selected:
            file = city_input_directory(args.source_root,city["slug"],manifest)/"drive_hop_results.xlsx"
            target = dest/(city["slug"]+".xlsx")
            if not file.exists():
                raise FileNotFoundError(f"Canonical city workbook absent: {file}. Use --export-cities to regenerate it from replayed CSVs.")
            shutil.copy2(file,target)
            assert digest(file)==digest(target)
            if target.stat().st_size >= 100_000_000:
                raise ValueError(f"File exceeds conservative 100 MB limit: {target}")
    if args.topology_payload_dir:
        topology_payloads(args.source_root,selected,args.topology_payload_dir)
    if args.export_topology:
        for city,tables in iter_topology_tables(args.source_root,selected):
            write_xlsx(tables,args.output_dir/"topology"/(city["slug"]+"_edges.xlsx"))
    if args.export_cities:
        manifest={r["slug"]:r for r in read_json(manifest_path(args.source_root))}
        for city in selected:
            write_xlsx(city_tables(args.source_root,city,manifest),args.output_dir/"cities"/(city["slug"]+".xlsx"))
    print(json.dumps({"dataset_version":DATASET_VERSION,"cities":len(cities),"main_sheets":len(payload[SUMMARY_NAME]),"supplementary_sheets":len(supplement),"output_dir":str(args.output_dir)},indent=2))


if __name__ == "__main__":
    main()
