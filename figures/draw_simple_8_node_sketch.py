import paths  # Initialize portable cache before Matplotlib
import json
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from paths import OUTPUT as out, INPUTS, CITIES, CODE
r=json.loads((INPUTS/'road_sketch_8_nodes_unique.json').read_text(encoding='utf-8'))
xy=np.array([(-.12,2.34),(4.05,2.13),(2.25,1.48),(1.05,.82),(-.38,.47),(3.32,.13),(.43,-.64),(2.28,2.91)])
ends={0:(-.85,2.63),4:(-1.02,.23),6:(.42,-1.35),7:(2.42,3.64)}
assert set(ends)==set(r['open_nodes'])
fig,ax=plt.subplots(figsize=(7.1,5.3),facecolor='white',layout='constrained')
rng=np.random.default_rng(18)
t=np.linspace(0,1,120)
for a,b in r['pattern_edges']:
    ext=xy[b]-xy[a]
    normal=np.array([-ext[1],ext[0]])/np.linalg.norm(ext)
    path=xy[a]+t[:,None]*ext+rng.uniform(-.08,.08)*np.sin(np.pi*t)[:,None]*normal
    ax.plot(*path.T,color='#53616a',lw=2.3,solid_capstyle='round')
for i,end in ends.items():
    line=xy[i]+t[:,None]*(np.array(end)-xy[i])
    segments=np.stack((line[:-1],line[1:]),axis=1)
    color=np.tile([.326,.38,.416,1.],(len(segments),1))
    color[:,3]=(1-np.clip((t[:-1]-.21)/.78,0,1))**1.2
    ax.add_collection(LineCollection(segments,colors=color,linewidths=2.3))
root=r['root']
ax.scatter(*np.delete(xy,root,axis=0).T,s=56,color='#263942',zorder=5)
ax.scatter(*xy[root],marker='*',s=4*260,color='#b64f34',edgecolor='white',linewidth=.8,zorder=6)
ax.set(xlim=(-1.2,4.27),ylim=(-1.49,3.77),aspect='equal')
ax.set_axis_off()
fig.savefig(out/'road_sketch_8_nodes_simple.png',dpi=250,facecolor='white',bbox_inches='tight',pad_inches=.09)
