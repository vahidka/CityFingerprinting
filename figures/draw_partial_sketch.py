"""Native drawing of the ten node partial query with four open ends."""
import paths  # Initialize portable cache before Matplotlib
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from pattern_matching import edges,open_labels,root_label
from paths import OUTPUT

xy=np.array([[-1,1],[0,1],[1,1],[2,1],[-1,0],[0,0],[1,0],[2,-1],[-1,-1],[1,-1]],dtype=float)
ends={0:(-1.8,1.3),3:(2.8,1.3),7:(2.7,-1.7),8:(-1.7,-1.7)}
assert set(ends)==open_labels
fig,ax=plt.subplots(figsize=(7.5,5),facecolor='white')
rng=np.random.default_rng(45)
t=np.linspace(0,1,120)
for a,b in edges:
    delta=xy[b]-xy[a]
    normal=np.array([-delta[1],delta[0]])/np.linalg.norm(delta)
    path=xy[a]+t[:,None]*delta+rng.uniform(-.06,.06)*np.sin(np.pi*t)[:,None]*normal
    ax.plot(*path.T,color='#53616a',lw=2.3,solid_capstyle='round')
for node,end in ends.items():
    path=xy[node]+t[:,None]*(np.array(end)-xy[node])
    segments=np.stack([path[:-1],path[1:]],axis=1)
    color=np.tile(matplotlib.colors.to_rgba('#53616a'),(len(segments),1))
    color[:,3]=(1-np.clip((t[:-1]-.21)/.78,0,1))**1.2
    ax.add_collection(LineCollection(segments,colors=color,linewidths=2.3))
ax.scatter(*np.delete(xy,root_label,axis=0).T,s=56,color='#263942',zorder=5)
ax.scatter(*xy[root_label],marker='*',s=760,color='#b64f34',edgecolor='white',linewidth=.8,zorder=6)
ax.set(aspect='equal')
ax.autoscale()
ax.margins(.07)
ax.set_axis_off()
fig.savefig(OUTPUT/'hand_drawn_road_graph_10_nodes_four_open_ends.png',dpi=260,facecolor='white',bbox_inches='tight',pad_inches=.09)
