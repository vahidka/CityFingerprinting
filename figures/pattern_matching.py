"""Root preserving exact partial sketch matcher with four required open ends."""
edges=[(0,1),(0,4),(1,2),(1,4),(2,3),(2,5),(3,6),(4,5),(4,8),(5,6),(5,8),(6,7),(6,9),(7,9),(8,9)]
pattern=[set() for _ in range(10)]
for u,v in edges:
    pattern[u].add(v)
    pattern[v].add(u)
root_label=5
open_labels={0,3,7,8}
inner=(2,4,6,8)
outer=(0,1,3,7,9)
signatures={v:frozenset(pattern[v].intersection(inner)) for v in outer}

def partial_sketch_mapping(root,adj,neighbors):
    first=neighbors[root]
    if len(first)!=4 or len(adj[root])!=4 or root in first:
        return False
    links=[(u,v) for u in first for v in neighbors[u]&first if u<v]
    if len(links)!=1:
        return False
    u,v=links[0]
    if adj[u].count(v)!=1 or any(w in neighbors[w] for w in first):
        return False
    other=tuple(first-{u,v})
    buckets={}
    for w in set.union(*(neighbors[a] for a in first))-(first|{root}):
        if w in neighbors[w]:
            continue
        linked=neighbors[w]&first
        if any(adj[w].count(a)!=1 for a in linked):
            continue
        buckets.setdefault(frozenset(linked),[]).append(w)
    if len(buckets)<len(outer):
        return False
    for c,d in ((u,v),(v,u)):
        for a,b in (other,other[::-1]):
            mapping={5:root,2:a,4:c,6:b,8:d}
            choices={k:buckets.get(frozenset(mapping[l] for l in signatures[k]),[]) for k in outer}
            if not all(choices.values()):
                continue
            order=sorted(outer,key=lambda k:len(choices[k]))
            def extend(pos):
                if pos==len(order):
                    observed=set(mapping.values())
                    return all(neighbors[mapping[k]]-observed for k in open_labels)
                k=order[pos]
                for w in choices[k]:
                    if all(adj[w].count(z)==int(l in pattern[k]) for l,z in mapping.items() if l in outer):
                        mapping[k]=w
                        if extend(pos+1):
                            return True
                        del mapping[k]
                return False
            if extend(0):
                return mapping.copy()
    return False

