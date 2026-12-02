"""Three-panel Bangkok figure: roads, minimum-unique-hop map, exact example.

Never-unique vertices deliberately retain the h=1 color and size. No journal
print-size conversion is applied. All map vertices and edges are preserved.
"""
import paths  # Initialize portable cache before Matplotlib
from pathlib import Path
import os,sys,json,pickle,gc
from paths import OUTPUT as BASE, CACHE as WORK, INPUTS, CITIES

import numpy as np
import networkx as nx
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from matplotlib.colors import ListedColormap,BoundaryNorm,to_hex
from matplotlib.cm import ScalarMappable
from matplotlib.lines import Line2D
from pyproj import Transformer
from draw_bangkok_network import prepare
from draw_h31_subgraphs import read_topology,layered_positions
plt.rcParams.update({'font.family':'Arial','font.size':10,'svg.fonttype':'none','savefig.facecolor':'white'})
ROOT_A='5942211875';ROOT_B='6117202439'

def pair_data():
    path=WORK/'bangkok_exact_h31_pair.pkl'
    if path.exists():
        with path.open('rb') as f:return pickle.load(f)
    graph=read_topology(CITIES/'bangkok/drive_graph.graphml')
    ga=nx.ego_graph(graph,ROOT_A,radius=31);gb=nx.ego_graph(graph,ROOT_B,radius=31)
    del graph;gc.collect()
    da=nx.single_source_shortest_path_length(ga,ROOT_A);db=nx.single_source_shortest_path_length(gb,ROOT_B)
    a30=ga.subgraph([u for u in ga if da[u]<=30]).copy();b30=gb.subgraph([u for u in gb if db[u]<=30]).copy()
    for graph,root in [(ga,ROOT_A),(gb,ROOT_B),(a30,ROOT_A),(b30,ROOT_B)]:nx.set_node_attributes(graph,{u:u==root for u in graph},'root')
    rooted=lambda a,b:a['root']==b['root']
    assert nx.isomorphism.MultiGraphMatcher(a30,b30,node_match=rooted).is_isomorphic()
    assert not nx.isomorphism.MultiGraphMatcher(ga,gb,node_match=rooted).is_isomorphic()
    pa={v for u in ga if da[u]==31 for v in ga[u] if da[v]==30}
    pb={v for u in gb if db[u]==31 for v in gb[u] if db[v]==30}
    # Choose an exact 30-hop isomorphism that aligns the expanding endpoints.
    # The extra marker is a drawing constraint only, never an analysis feature.
    nx.set_node_attributes(a30,{u:u in pa for u in a30},'drawing_anchor')
    nx.set_node_attributes(b30,{u:u in pb for u in b30},'drawing_anchor')
    matcher=nx.isomorphism.MultiGraphMatcher(a30,b30,node_match=lambda a,b:rooted(a,b) and a['drawing_anchor']==b['drawing_anchor'])
    assert matcher.is_isomorphic();mapping=matcher.mapping
    posa=layered_positions(ga,da);posb={mapping[u]:posa[u] for u in a30}
    fresh=sorted(u for u in gb if db[u]==31)
    for i,u in enumerate(fresh):posb[u]=(31,[-.9,.9,0][i])
    assert (len(a30),len(b30),len(ga),len(gb))==(62,62,65,64)
    value=(ga,gb,da,db,posa,posb)
    with path.open('wb') as f:pickle.dump(value,f,protocol=pickle.HIGHEST_PROTOCOL)
    return value

def main():
    d=prepare();s=d['summary'];max_hop=int(d['hops'].max());pair=pair_data()
    colors=[to_hex(plt.get_cmap('YlGnBu')(t)) for t in np.linspace(.20,.98,max_hop)]
    cmap=ListedColormap(colors);norm=BoundaryNorm(np.arange(.5,max_hop+1.5),max_hop)
    def diameter(h):
        t=(max(h,1)-1)/(max_hop-1)
        return 1.15+1.70*np.sqrt(t)+1.35*t**1.5
    assert len(set(colors))==max_hop
    def luminance(c):
        rgb=np.array([int(c[i:i+2],16)/255 for i in (1,3,5)])
        linear=np.where(rgb<=.04045,rgb/12.92,((rgb+.055)/1.055)**2.4)
        return float(linear@np.array([.2126,.7152,.0722]))
    assert np.all(np.diff([luminance(c) for c in colors])<0)
    allxy=np.concatenate([d['positions'],*d['roads']]);low=allxy.min(axis=0);high=allxy.max(axis=0);pad=max(high-low)*.012
    extent=(low[0]-pad,high[0]+pad,low[1]-pad,high[1]+pad);del allxy
    fig=plt.figure(figsize=(18,8.7))
    axa=fig.add_axes([.12,.43,.37,.55]);axb=fig.add_axes([.505,.43,.37,.55])
    def frame(ax):
        ax.set_xlim(*extent[:2]);ax.set_ylim(*extent[2:]);ax.set_aspect('equal');ax.axis('off')
        ax.add_collection(LineCollection(d['boundaries'],colors='#B1BAC6',linewidths=.45,linestyles=(0,(4,3)),zorder=0))
        x=extent[1]-.075*(extent[1]-extent[0]);y=extent[2]+.12*(extent[3]-extent[2])
        ax.annotate('N',xy=(x,y),xytext=(x,y+4500),ha='center',va='bottom',fontsize=9,
                    arrowprops={'arrowstyle':'<|-','color':'#475569','lw':.9},zorder=7)
    frame(axa);frame(axb)
    axa.add_collection(LineCollection(d['roads'],colors='#627080',linewidths=.17,zorder=1))
    axb.add_collection(LineCollection(d['straight'],colors='#6B7786',linewidths=.23,zorder=1))
    axb.add_collection(LineCollection(d['curves']+d['loops'],colors='#6B7786',linewidths=.27,zorder=1))
    for h in [-1,*range(1,max_hop+1)]:
        mask=d['hops']==h;p=d['positions'][mask]
        if len(p):axb.scatter(p[:,0],p[:,1],s=diameter(h)**2,c=colors[max(h,1)-1],edgecolors='none',zorder=2+max(h,0)*.01)
    project=Transformer.from_crs(4326,32647,always_xy=True)
    ga,gb,da,db,posa,posb=pair
    callouts=[]
    for letter,graph,root,offset in [('A',ga,ROOT_A,(-22,15)),('B',gb,ROOT_B,(20,-16))]:
        xy=project.transform(graph.nodes[root]['longitude'],graph.nodes[root]['latitude'])
        axb.scatter(*xy,s=55,facecolors='none',edgecolors='#20242A',linewidths=.9,zorder=8)
        callout=axb.annotate(letter,xy=xy,xytext=offset,textcoords='offset points',fontsize=10,fontweight='bold',color='#20242A',
                     bbox={'boxstyle':'round,pad=.18','fc':'white','ec':'#20242A','lw':.5},
                     arrowprops={'arrowstyle':'-','color':'#20242A','lw':.7},zorder=9)
        callouts.append(callout)
    axa.text(-.025,.98,'a',transform=axa.transAxes,fontsize=14,fontweight='bold',va='top')
    axb.text(-.025,.98,'b',transform=axb.transAxes,fontsize=14,fontweight='bold',va='top')
    colorbar=fig.colorbar(ScalarMappable(norm=norm,cmap=cmap),cax=fig.add_axes([.545,.365,.31,.020]),orientation='horizontal',ticks=[1,5,10,15,20,25,31])
    colorbar.outline.set_linewidth(.4);colorbar.ax.tick_params(labelsize=9,length=2)
    colorbar.set_label(r'Minimum unique hop, $k_{\min}$',fontsize=10,labelpad=4)
    fig.text(.065,.285,'c',fontsize=14,fontweight='bold')
    # Identical 30-hop cores use the same positions in both rows.
    new_color='#D94727';existing_color='#7B8794'
    for y,letter,graph,root,dist,pos in [(.175,'A',ga,ROOT_A,da,posa),(.065,'B',gb,ROOT_B,db,posb)]:
        ax=fig.add_axes([.08,y,.86,.095]);ax.set_xlim(-3,32);ax.set_ylim(-1.6,2.2)
        old_edges=[];new_edges=[]
        for u,v in graph.edges():
            (new_edges if max(dist[u],dist[v])==31 else old_edges).append([pos[u],pos[v]])
        ax.add_collection(LineCollection(old_edges,colors=existing_color,linewidths=.85,zorder=1))
        ax.add_collection(LineCollection(new_edges,colors=new_color,linewidths=1.3,zorder=2))
        for fresh,color in [(False,existing_color),(True,new_color)]:
            vertices=[u for u in graph if (dist[u]==31)==fresh and u!=root]
            xy=np.array([pos[u] for u in vertices]);ax.scatter(xy[:,0],xy[:,1],s=15 if not fresh else 25,c=color,edgecolors='white',linewidths=.25,zorder=3)
        ax.scatter(*pos[root],marker='*',s=65,c='#20242A',edgecolors='white',linewidths=.3,zorder=4)
        ax.axvspan(30.5,31.5,color='#F8DFD5',alpha=.7,zorder=0)
        ax.text(-2.7,.8,letter,fontsize=11,fontweight='bold')
        ax.text(-2.7,-.2,f'{len(graph)} nodes',fontsize=9,color='#475569')
        ax.text(31.0,1.55,f'+{sum(v==31 for v in dist.values())}',ha='center',fontsize=9,fontweight='bold',color=new_color)
        ax.set_yticks([])
        for side in ['top','right','left','bottom']:ax.spines[side].set_visible(False)
        if letter=='A':ax.set_xticks([])
        else:
            ax.set_xticks([0,5,10,15,20,25,30,31]);ax.tick_params(axis='x',length=0,labelsize=8)
            ax.set_xlabel('Hop distance from the selected root',fontsize=9,labelpad=8)
    legend=[Line2D([],[],marker='o',markersize=4,lw=.8,color=existing_color,label='Same rooted structure through 30 hops (62 nodes)'),
            Line2D([],[],marker='o',markersize=5,lw=.8,color=new_color,label='Added at hop 31'),
            Line2D([],[],marker='*',markersize=9,lw=0,color='#20242A',label='Root')]
    fig.legend(handles=legend,loc='center',bbox_to_anchor=(.54,.289),ncol=3,frameon=False,fontsize=9,columnspacing=2)
    fig.text(.025,.005,'OpenStreetMap contributors, ODbL. Snapshot: 23 Feb 2022. EPSG:32647.',fontsize=7.5,color='#64748B')
    # Apply the exact requested increases relative to the preceding figure.
    for text in fig.findobj(match=matplotlib.text.Text):text.set_fontsize(text.get_fontsize()*1.40)
    for callout in callouts:callout.set_fontsize(10*1.80)
    assert all(np.isclose(callout.get_fontsize(),18) for callout in callouts)
    stem='bangkok_drive_three_panel'
    formats=['png'] if '--preview-only' in sys.argv else ['svg'] if '--svg-only' in sys.argv else ['png','svg']
    for suffix in formats:
        fig.savefig(BASE/f'{stem}.{suffix}',dpi=300)
        print('Saved',stem+'.'+suffix,flush=True)
    plt.close(fig)
    caption='''**Bangkok driving network and topology-only localization.** **a**, Geometries of the selected driving streets. **b**, The corresponding undirected multigraph (188,934 nodes; 216,766 edges), colored by the minimum radius at which the rooted induced neighborhood is unique among all other centers in this city. A sequential light-green, turquoise, blue and dark-navy scale maps the integer values from 1 to 31; luminance decreases as hop increases. Marker diameters range from 1.15 to 4.20 points. Never-unique nodes share the color, shape and size of one-hop-unique nodes. A and B identify the examples in c. **c**, Exact rooted neighborhoods of centers 5942211875 (A) and 6117202439 (B), arranged by hop distance. Their 30-hop neighborhoods are isomorphic and each contains 62 nodes. At hop 31, A gains three nodes and B gains two, producing non-isomorphic neighborhoods of 65 and 64 nodes. The identical 30-hop cores are aligned using a verified isomorphism. Grey denotes the 30-hop core; orange-red denotes the newly included 31-hop layer. Coordinates, road lengths and colors are not used for matching. Source: OpenStreetMap contributors, ODbL; 23 February 2022 snapshot.\n'''
    (BASE/f'{stem}_caption.md').write_text(caption,encoding='utf-8')
    metadata={'colors':{str(h):colors[h-1] for h in range(1,max_hop+1)},'colormap':'YlGnBu sampled 0.20–0.98 across all hops 1–31',
        'strictly_decreasing_luminance':True,'never_unique_color':colors[0],'never_unique_shape':'same circle as h=1',
        'diameter_formula_points':'1.15 + 1.70*sqrt(t) + 1.35*t**1.5; t=(max(h,1)-1)/30','diameter_range_points':[1.15,4.20],
        'font_scale_other':1.40,'font_scale_map_AB':1.80,'map_AB_font_points':18,
        'max_hop':max_hop,'nodes':s['nodes'],'edges':s['edges'],'figure_size_inches':[18,8.7],
        'root_A':ROOT_A,'root_B':ROOT_B,'rooted_isomorphic_at_30':True,'rooted_isomorphic_at_31':False,
        'nodes_at_30':[62,62],'nodes_at_31':[65,64],'panels':['roads','minimum unique hop map','aligned 30/31-hop comparison']}
    (BASE/f'{stem}_details.json').write_text(json.dumps(metadata,indent=2),encoding='utf-8')
    (BASE/'hop_palette_green_blue_1_to_31.json').write_text(json.dumps({
        'colors':metadata['colors'],'range':[1,max_hop],'scale':'light green -> turquoise -> blue -> dark navy',
        'never_unique_color':colors[0],'strictly_decreasing_luminance':True
    },indent=2),encoding='utf-8')
if __name__=='__main__':main()
