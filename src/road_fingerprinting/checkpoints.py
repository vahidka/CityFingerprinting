"""Atomic, local-only checkpoints for trusted intermediate computation state."""
import os,pickle,json,hashlib
from pathlib import Path
import numpy as np
def atomic_pickle(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_suffix(path.suffix+'.tmp')
    with temp.open('wb') as f:pickle.dump(value,f,protocol=pickle.HIGHEST_PROTOCOL);f.flush();os.fsync(f.fileno())
    os.replace(temp,path)
def read_pickle(path,fingerprint):
    try:
        with Path(path).open('rb') as f:payload=pickle.load(f)
        if payload['fingerprint']==fingerprint:return payload['value']
    except (OSError,EOFError,pickle.UnpicklingError,KeyError,ValueError):pass
    return None
def graph_fingerprint(ids,graph,cut):
    try:encoded=np.asarray(ids,dtype=np.int64).tobytes()
    except (ValueError,TypeError):encoded=json.dumps([str(x) for x in ids],ensure_ascii=False).encode()
    h=hashlib.sha256(encoded)
    h.update(np.asarray(graph.get_edgelist(),dtype=np.int64).tobytes())
    h.update(np.asarray(cut,dtype=np.uint8).tobytes());return h.hexdigest()
def distance_store(folder,fingerprint,n):
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    meta=folder/'distance_header.json';path=folder/'distance_values.npy'
    try:
        header=json.loads(meta.read_text())
        if header=={'fingerprint':fingerprint,'nodes':n}:
            values=np.load(path,mmap_mode='r+')
            if values.shape==(n,2):return values
    except (OSError,ValueError,EOFError,json.JSONDecodeError):pass
    values=np.lib.format.open_memmap(path,mode='w+',dtype='float64',shape=(n,2));values[:]=np.nan;values.flush()
    temp=meta.with_suffix('.tmp');temp.write_text(json.dumps({'fingerprint':fingerprint,'nodes':n}));os.replace(temp,meta)
    return values
