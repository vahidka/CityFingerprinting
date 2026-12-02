import paths  # Initialize portable cache before Matplotlib
from paths import OUTPUT as out
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from matplotlib.colors import to_rgba

xy=np.array([(0,3.05),(1.78,3.48),(3.66,3.17),(5.59,3.57),(.29,1.48),(2.02,1.78),(3.84,1.67),(6.04,1.95),(.75,.03),(2.42,.33),(4.38,.21),(6.37,.45),(1.78,-.60)])
edges=[(0,1),(1,2),(2,3),(4,5),(5,6),(6,7),(8,9),(9,10),(10,11),(0,4),(1,5),(2,6),(3,7),(4,8),(5,9),(7,11),(10,7),(8,12),(12,9)]
stubs=[(0,(-.88,3.32),-.10),(3,(6.20,4.32),.08),(8,(.14,-.79),-.08),(11,(7.29,.28),.10)]
rng=np.random.default_rng(45)
t=np.linspace(0,1,220)
def path(a,b,bend):
    delta=b-a
    normal=np.array([-delta[1],delta[0]])/np.linalg.norm(delta)
    drift=(bend+.018*np.sin(4*np.pi*t))*np.sin(np.pi*t)
    return a+t[:,None]*delta+drift[:,None]*normal
fig,ax=plt.subplots(figsize=(9,5.5),facecolor='white')
layers=[('#aa9a81',5.0),('#4b4a45',3.25),('#e6dcc8',1.8)]
for a,b in edges:
    coords=path(xy[a],xy[b],rng.uniform(-.23,.23))
    for color,width in layers:
        ax.plot(*coords.T,color=color,lw=width,solid_capstyle='round')
for a,b,bend in stubs:
    coords=path(xy[a],np.array(b),bend)
    segments=np.stack([coords[:-1],coords[1:]],axis=1)
    opacity=(1-np.clip((t[:-1]-.24)/.75,0,1))**1.5
    for j,(color,width) in enumerate(layers):
        rgba=np.tile(to_rgba(color),(len(segments),1))
        rgba[:,3]=opacity
        ax.add_collection(LineCollection(segments,colors=rgba,linewidths=width,capstyle='butt',zorder=2+j*.01))
ax.scatter(*xy.T,s=90,color='#273b40',zorder=5)
ax.scatter(*xy[5],s=1960,marker='*',color='#b64f34',edgecolor='white',linewidth=1,zorder=6)
ax.set(xlim=(-1.01,7.42),ylim=(-.91,4.46),aspect='equal')
ax.set_axis_off()
fig.subplots_adjust(.01,.01,.99,.99)
fig.savefig(out/'road_sketch_13_nodes_unique.png',dpi=260,facecolor='white')





