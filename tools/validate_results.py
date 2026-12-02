#!/usr/bin/env python3
"""Read-only numerical audit of a released Excel result collection.

No raw OSM or authoring runtime is required. Uses the included city, topology,
and summary workbooks to reconcile the degree and finite-hop populations.
"""
import argparse
import collections
import math
from pathlib import Path
import posixpath
import zipfile
import xml.etree.ElementTree as ET
from openpyxl import load_workbook


def rows(path,sheet):
    book=load_workbook(path,read_only=True,data_only=True)
    try:
        stream=book[sheet].iter_rows(values_only=True)
        headers=next(stream)
        for row in stream:
            yield dict(zip(headers,row))
    finally:
        book.close()


def node_hop_counts(path):
    """Read the small numeric histogram without loading millions of ID strings."""
    ns="{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    with zipfile.ZipFile(path) as archive:
        workbook=ET.fromstring(archive.read("xl/workbook.xml"))
        sheet=next(x for x in workbook.iter(ns+"sheet") if x.attrib["name"]=="Hop_Dagilimi")
        rid=next(value for key,value in sheet.attrib.items() if key.endswith("}id"))
        relationships=ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
        target=next(x.attrib["Target"] for x in relationships if x.attrib["Id"]==rid)
        target=target.lstrip("/") if target.startswith("/") else posixpath.normpath("xl/"+target)
        root=ET.fromstring(archive.read(target))
        histogram={}
        for row in root.iter(ns+"row"):
            if int(row.attrib.get("r",1))==1:
                continue
            values={}
            for cell in row:
                address=cell.attrib.get("r","")
                column="".join(c for c in address if c.isalpha())
                value=cell.find(ns+"v")
                if column in {"A","B"} and cell.attrib.get("t","n")=="n" and value is not None:
                    values[column]=int(float(value.text))
            if "A" in values and values.get("B",0)>0:
                histogram[values["A"]]=values["B"]
        return histogram


def audit(results,topology=True):
    results=Path(results)
    summary=results/"reproducibility_summary.xlsx"
    cities=list(rows(summary,"City Results"))
    assert len(cities)==53 and len({r["slug"] for r in cities})==53
    assert sum(c["nodes"] for c in cities)==3418846
    assert sum(c["edges"] for c in cities)==4863758
    assert sum(c["finite_hop_nodes"] for c in cities)==3222867
    assert sum(c["unresolved_nodes"] for c in cities)==195979
    source_hops=collections.defaultdict(dict)
    source_degrees=collections.defaultdict(dict)
    for row in rows(summary,"Hop Counts"):
        source_hops[row["slug"]][row["hop"]]=row["node_count"]
    for row in rows(summary,"Degree Counts"):
        source_degrees[row["slug"]][row["degree"]]=row["node_count"]
    for city in cities:
        slug=city["slug"]
        hops={h:n for h,n in source_hops[slug].items() if n}
        degrees={d:n for d,n in source_degrees[slug].items() if n}
        assert sum(hops.values())==city["finite_hop_nodes"],slug
        assert sum(degrees.values())==city["nodes"],slug
        assert sum(d*n for d,n in degrees.items())==2*city["edges"],slug
        assert math.isclose(sum(h*n for h,n in hops.items())/sum(hops.values()),city["finite_hop_mean"],abs_tol=1e-12),slug
        node_file=results/"cities"/(slug+".xlsx")
        actual_hops=node_hop_counts(node_file)
        assert actual_hops==hops,slug
        if topology:
            path=results/"topology"/(slug+"_edges.xlsx")
            metadata={r["key"]:r["value"] for r in rows(path,"Metadata")}
            assert metadata["nodes"]==city["nodes"] and metadata["edges"]==city["edges"],slug
            degree_by_node=collections.Counter()
            seen=set()
            for edge in rows(path,"Edges"):
                a,b,key=str(edge["source"]),str(edge["target"]),str(edge["key"])
                ident=(min(a,b),max(a,b),key)
                assert ident not in seen,(slug,ident)
                seen.add(ident)
                degree_by_node[a]+=1
                degree_by_node[b]+=1
            assert len(seen)==city["edges"],slug
            hist=collections.Counter(degree_by_node.values())
            if len(degree_by_node)<city["nodes"]:
                hist[0]=city["nodes"]-len(degree_by_node)
            assert hist==degrees,(slug,hist,degrees)
        print(f"PASS {slug}",flush=True)
    pooled_h=collections.Counter()
    for row in rows(summary,"Hop Counts"):
        pooled_h[row["hop"]]+=row["node_count"]
    pooled_d=collections.Counter()
    joint_h=collections.Counter()
    for row in rows(summary,"Degree Hop Joint"):
        joint_h[row["hop"]]+=row["node_count"]
        pooled_d[row["degree"]]+=row["node_count"]
    assert joint_h==pooled_h
    assert pooled_h=={r["hop"]:r["node_count"] for r in rows(summary,"Pooled Hops")}
    assert pooled_d=={r["degree"]:r["node_count"] for r in rows(summary,"Pooled Degrees")}
    files=list(results.rglob("*.xlsx"))
    for file in files:
        assert file.stat().st_size<100000000,file
        with zipfile.ZipFile(file) as archive:
            assert not any(p.startswith("xl/media/") for p in archive.namelist()),file
    print(f"PASS {len(cities)} cities; {len(files)} Excel files; {sum(f.stat().st_size for f in files)} bytes; finite-hop population 3222867",flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results-dir",type=Path,default=Path("results"))
    parser.add_argument("--skip-topology",action="store_true")
    args=parser.parse_args()
    audit(args.results_dir,topology=not args.skip_topology)
