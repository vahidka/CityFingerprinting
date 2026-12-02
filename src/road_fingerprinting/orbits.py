"""Exact multigraph automorphism orbits without a full-city generator matrix.

Stable topology-only color refinement fixes every singleton color vertex.
Deleting those fixed vertices splits the remaining ambiguity into regions.
Each region is canonized with its fixed boundary anchors and invariant colors.
Local automorphisms plus mappings between equal canonical regions generate
exactly the global vertex orbits. No approximate matching is used.
"""
import collections
import igraph as ig

def exact_orbits(graph, progress=False):
    n=graph.vcount();adj=graph.get_adjlist();parent=list(range(n))
    def find(a):
        while parent[a]!=a:parent[a]=parent[parent[a]];a=parent[a]
        return a
    def union(a,b):
        a,b=find(a),find(b)
        if a!=b:parent[b]=a
    table={};colors=[]
    for u,neighbors in enumerate(adj):
        key=(len(neighbors),neighbors.count(u));colors.append(table.setdefault(key,len(table)))
    previous=len(table);iteration=0
    while True:
        table={};new=[]
        for u,neighbors in enumerate(adj):
            key=(colors[u],tuple(sorted(colors[v] for v in neighbors)))
            new.append(table.setdefault(key,len(table)))
        colors=new;iteration+=1
        if progress and iteration%10==0:print(f'orbit refinement iteration={iteration} colors={len(table)}/{n}',flush=True)
        if len(table)==previous:break
        previous=len(table)
    counts=collections.Counter(colors)
    ambiguous={u for u in range(n) if counts[colors[u]]>1}
    if progress:print(f'orbit refinement stable: {len(ambiguous)}/{n} vertices in ambiguous colors',flush=True)
    # Original topology-only colors are invariant under every automorphism.
    edge_colors=len(table)+1
    edge_list=graph.get_edgelist();incident=[[] for _ in range(n)]
    for eid,(u,v) in enumerate(edge_list):
        incident[u].append(eid)
        if u!=v:incident[v].append(eid)
    regions=[];remaining=set(ambiguous)
    while remaining:
        root=remaining.pop();region=[root];stack=[root]
        while stack:
            u=stack.pop()
            for v in adj[u]:
                if v in remaining:remaining.remove(v);region.append(v);stack.append(v)
        regions.append(region)
    if progress:print(f'orbit regions={len(regions)} maximum_size={max(map(len,regions),default=0)}',flush=True)
    forms={};verified=0
    for count,region in enumerate(regions):
        region_set=set(region)
        eids={eid for u in region for eid in incident[u]}
        anchors={v for eid in eids for v in edge_list[eid] if v not in region_set}
        local_ids=sorted(region_set|anchors);index={u:i for i,u in enumerate(local_ids)}
        edges=[];local_colors=[colors[u] for u in local_ids]
        for eid in sorted(eids):
            u,v=edge_list[eid];e=len(local_colors)
            local_colors.append(edge_colors+(u==v));edges.append((index[u],e))
            if u!=v:edges.append((index[v],e))
        incidence=ig.Graph(n=len(local_colors),edges=edges,directed=False)
        incidence.vs['invariant_color']=local_colors
        incidence.vs['original_local_index']=list(range(len(local_colors)))
        permutation=incidence.canonical_permutation(color=local_colors)
        canonical=incidence.permute_vertices(permutation)
        canonical_colors=canonical.vs['invariant_color']
        key=(tuple(canonical_colors),tuple(sorted((min(u,v),max(u,v)) for u,v in canonical.get_edgelist())))
        current={position:local_ids[old] for position,old in enumerate(canonical.vs['original_local_index'])
                 if old<len(local_ids) and local_ids[old] in region_set}
        if key in forms:
            representative=forms[key]
            assert set(current)==set(representative)
            for position,u in current.items():union(u,representative[position])
        else:
            forms[key]=current
            edge_set={(min(u,v),max(u,v)) for u,v in edges}
            for generator in incidence.automorphism_group(color=local_colors):
                assert all(local_colors[u]==local_colors[generator[u]] for u in range(len(local_colors)))
                assert {(min(generator[u],generator[v]),max(generator[u],generator[v])) for u,v in edges}==edge_set
                verified+=1
                for u in region:
                    mapped=generator[index[u]]
                    assert mapped<len(local_ids) and local_ids[mapped] in region_set
                    union(u,local_ids[mapped])
        if progress and count and count%10000==0:print(f'orbit regions processed={count}/{len(regions)}',flush=True)
    groups=collections.defaultdict(list)
    for u in range(n):groups[find(u)].append(u)
    return list(groups.values()),verified
