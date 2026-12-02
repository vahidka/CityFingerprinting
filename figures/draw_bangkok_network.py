"""Bangkok road geometry and exact multigraph, with the fixed 15-color palette.

Requested compounded marker diameter, with a visible minimum diameter added
at the user's request. One global normalization puts the largest at 22 points.
Hops >=15 share the h=15 color; never-unique nodes use h=1 color/diameter.
"""
import paths  # Initialize portable cache before Matplotlib
from pathlib import Path
import os,sys,json,pickle,collections,xml.etree.ElementTree as ET
from paths import OUTPUT as BASE, CACHE as WORK, INPUTS, CITIES

import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from matplotlib.colors import ListedColormap,BoundaryNorm
from matplotlib.cm import ScalarMappable
from matplotlib.lines import Line2D
from pyproj import Transformer
plt.rcParams.update({'font.family':'Arial','font.size':10,'svg.fonttype':'none','savefig.facecolor':'white'})

def prepare(city='bangkok'):
    folder=CITIES/city;graph=folder/'drive_graph.graphml'
    cache=WORK/f'{city}_plot_cache.pkl';signature=(graph.stat().st_size,graph.stat().st_mtime_ns)
    if cache.exists():
        with cache.open('rb') as f:data=pickle.load(f)
        if data['signature']==signature:return data
    ns='{http://graphml.graphdrawing.org/xmlns}';keys={};nodes=[];edges=[];geometries=[]
    for _,el in ET.iterparse(graph,events=['end']):
        tag=el.tag.rsplit('}',1)[-1]
        if tag=='key':keys[el.attrib['id']]=el.attrib.get('attr.name');el.clear()
        elif tag=='node':
            a={keys.get(x.attrib['key']):x.text for x in el.findall(ns+'data')}
            nodes.append((el.attrib['id'],float(a['longitude']),float(a['latitude']),int(a['minimum_unique_hop'])))
            el.clear()
        elif tag=='edge':
            a={keys.get(x.attrib['key']):x.text for x in el.findall(ns+'data')}
            edges.append((el.attrib['source'],el.attrib['target']))
            geometries.append(np.asarray(json.loads(a['geometry_lonlat']),dtype=float) if a.get('geometry_lonlat') else None);el.clear()
    ids={r[0]:i for i,r in enumerate(nodes)};lonlat=np.array([[r[1],r[2]] for r in nodes]);hops=np.array([r[3] for r in nodes])
    if city == 'bangkok':
        epsg = 32647
    else:
        longitude, latitude = np.median(lonlat, axis=0)
        zone = min(60, int((longitude + 180) // 6) + 1)
        epsg = (32600 if latitude >= 0 else 32700) + zone
    for i,geometry in enumerate(geometries):
        if geometry is None:
            u,v=edges[i]
            geometries[i]=lonlat[[ids[u],ids[v]]]
    project=Transformer.from_crs(4326,epsg,always_xy=True)
    def xy(points):
        x,y=project.transform(points[:,0],points[:,1]);return np.column_stack((x,y))
    positions=xy(lonlat);lengths=np.array([len(g) for g in geometries]);ends=np.cumsum(lengths)
    flat=xy(np.concatenate(geometries));roads=np.split(flat,ends[:-1])
    grouped=collections.Counter(tuple(sorted((ids[u],ids[v]))) for u,v in edges)
    straight=[];curves=[];loops=[]
    for (u,v),count in grouped.items():
        if u==v:loops.extend([positions[u]]*count)
        elif count==1:straight.append([positions[u],positions[v]])
        else:
            a,b=positions[u],positions[v];delta=b-a;normal=np.array([-delta[1],delta[0]])
            t=np.linspace(0,1,12)[:,None]
            for rad in np.linspace(-.17,.17,count):curves.append(a+t*delta+4*t*(1-t)*rad*normal)
    # Each loop remains a separate visible geometric mark in the model.
    theta=np.linspace(0,2*np.pi,18)
    loop_lines=[p+np.column_stack((18+23*np.cos(theta),18+23*np.sin(theta))) for p in loops]
    assert len(straight)+len(curves)+len(loop_lines)==len(edges)
    boundary_path=folder/'drive_boundary.json'
    if boundary_path.exists():
        geo=json.loads(boundary_path.read_text(encoding='utf-8'))[0]['geojson']
        polys=[geo['coordinates']] if geo['type']=='Polygon' else geo['coordinates']
        boundaries=[xy(np.array(ring)) for poly in polys for ring in poly]
    else:
        # A topology replay contains coordinates but no historical polygon.
        boundaries=[]
    allxy=np.concatenate(boundaries+[positions]);low=allxy.min(axis=0);high=allxy.max(axis=0);pad=max(high-low)*.035
    result_path=folder/'drive_results.json'
    if result_path.exists():
        with result_path.open(encoding='utf-8') as f:head=f.read(1000000)
        start=head.index('{',head.index('"summary"'));summary,_=json.JSONDecoder().raw_decode(head[start:])
    else:
        summary={'nodes':len(nodes),'edges':len(edges),'never_unique_nodes':int((hops<0).sum())}
    assert len(nodes)==summary['nodes'] and len(edges)==summary['edges']
    assert int((hops<0).sum())==summary['never_unique_nodes']
    data={'signature':signature,'positions':positions,'hops':hops,'roads':roads,'straight':straight,'curves':curves,'loops':loop_lines,
          'boundaries':boundaries,'extent':(low[0]-pad,high[0]+pad,low[1]-pad,high[1]+pad),'summary':summary}
    with cache.open('wb') as f:pickle.dump(data,f,protocol=pickle.HIGHEST_PROTOCOL)
    print('Prepared',len(nodes),'nodes and',len(edges),'edges',flush=True)
    return data

def main():
    d=prepare();s=d['summary'];hops=d['hops'];palette=json.loads((INPUTS/'hop_palette_1_to_15.json').read_text())['colors']
    # Fit the view to every modeled road/node, rather than empty boundary extensions.
    allxy=np.concatenate([d['positions'],*d['roads']]);low=allxy.min(axis=0);high=allxy.max(axis=0)
    old_pad=max(high-low)*.04;pad=old_pad*.30
    d['extent']=(low[0]-pad,high[0]+pad,low[1]-pad,high[1]+pad)
    cmap=ListedColormap([palette[str(h)] for h in range(1,16)]);norm=BoundaryNorm(np.arange(.5,16,1),15)
    max_hop=int(hops.max());base_diameter=22/1.30**(max_hop-1)
    minimum_diameter=1.30
    def raw_diameter(h):return base_diameter*1.30**(max(h,1)-1)
    def diameter(h):return max(minimum_diameter,raw_diameter(h))
    def frame(ax):
        extent=d['extent'];ax.set_xlim(*extent[:2]);ax.set_ylim(*extent[2:]);ax.set_aspect('equal');ax.axis('off')
        ax.add_collection(LineCollection(d['boundaries'],colors='#A4AFBC',linewidths=.5,linestyles=(0,(4,3)),zorder=0))
        x=extent[1]-.075*(extent[1]-extent[0]);y=extent[2]+.12*(extent[3]-extent[2])
        ax.annotate('N',xy=(x,y),xytext=(x,y+4500),ha='center',va='bottom',fontsize=10,
                    arrowprops={'arrowstyle':'<|-','color':'#273444','lw':1.1},zorder=7)
    def draw(ax,graph,label):
        frame(ax)
        if graph:
            ax.add_collection(LineCollection(d['straight'],colors='#44546A',linewidths=.34,zorder=1))
            ax.add_collection(LineCollection(d['curves']+d['loops'],colors='#44546A',linewidths=.38,zorder=1))
            # The visibility floor overrides compounded sizing for small markers.
            for h in [-1,*range(1,max_hop+1)]:
                mask=hops==h;p=d['positions'][mask]
                if len(p):ax.scatter(p[:,0],p[:,1],s=diameter(h)**2,c=palette[str(min(max(h,1),15))],edgecolors='none',zorder=2+max(h,0)*.01)
        else:
            ax.add_collection(LineCollection(d['roads'],colors='#334155',linewidths=.17,zorder=1))
    def key(fig,rect):
        bar=fig.colorbar(ScalarMappable(norm=norm,cmap=cmap),cax=fig.add_axes(rect),orientation='horizontal',ticks=range(1,16))
        bar.ax.set_xticklabels([str(h) for h in range(1,15)]+['15+']);bar.ax.tick_params(labelsize=8,length=2);bar.outline.set_linewidth(.4)
    def footer(fig):
        fig.text(.025,.012,'OpenStreetMap contributors, ODbL. Snapshot: 23 Feb 2022. EPSG:32647.',fontsize=8,color='#596579')
    outputs=[]
    modes=[('both','bangkok_drive_network_and_graph_30pct'),('graph','bangkok_drive_graph_hops_30pct'),('streets','bangkok_drive_street_network')]
    if '--combined-only' in sys.argv:modes=modes[:1]
    for mode,stem in modes:
        if mode=='both':
            # Same figure width and outer horizontal margins as before.
            # Reduce the visible space between the two road extents by 70%,
            # including the blank padding within each panel.
            span=.98-.025;old_gap=span*.07/(2+.07)
            old_margin=old_pad/(high[0]-low[0]+2*old_pad)
            new_margin=pad/(high[0]-low[0]+2*pad)
            target_visible_gap=.30*(old_gap+(span-old_gap)*old_margin)
            new_gap=(target_visible_gap-span*new_margin)/(1-new_margin)
            width=(span-new_gap)/2
            assert np.isclose(new_gap+(span-new_gap)*new_margin,target_visible_gap)
            fig=plt.figure(figsize=(18,8.7))
            axes=[fig.add_axes([.025,.14,width,.83]),fig.add_axes([.025+width+new_gap,.14,width,.83])]
            draw(axes[0],False,'');draw(axes[1],True,'');key(fig,[.565,.075,.37,.025])
        else:
            fig,ax=plt.subplots(figsize=(10,9));draw(ax,mode=='graph','');fig.subplots_adjust(left=.045,right=.96,top=.98,bottom=.14)
            if mode=='graph':key(fig,[.20,.075,.65,.025])
        footer(fig)
        for ext in ['png','svg']:
            path=BASE/f'{stem}.{ext}';fig.savefig(path,dpi=300);outputs.append(str(path))
        plt.close(fig)
        print('Saved',stem,flush=True)
    metadata={'nodes':s['nodes'],'edges':s['edges'],'maximum_unique_hop':max_hop,'never_unique_nodes':s['never_unique_nodes'],
        'diameter_formula':'display_d(h)=max(1.30 pt, d(1)*1.30**(h-1))','minimum_visible_diameter_points':minimum_diameter,
        'base_diameter_points':base_diameter,'max_diameter_points':22,
        'panel_gap_reduction_fraction':.70,'graph_edge_color':'#44546A','graph_edge_width_points':.34,
        'titles':False,'scale_bars':False,'diameter_explanation':False,
        'color_policy':'Original fixed 1-15 palette; h>=15 uses color 15; never unique uses color 1.',
        'diameter_points':{str(h):diameter(h) for h in range(1,max_hop+1)},'outputs':outputs}
    assert np.allclose([raw_diameter(h+1)/raw_diameter(h) for h in range(1,max_hop)],1.30)
    assert all(diameter(h)>=minimum_diameter for h in [-1,*range(1,max_hop+1)])
    (BASE/'bangkok_drive_30pct_figure_details.json').write_text(json.dumps(metadata,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in metadata.items() if k not in ['outputs','diameter_points']}),flush=True)
if __name__=='__main__':main()
