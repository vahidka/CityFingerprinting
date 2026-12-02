"""Separate smooth curve and transposed heatmap figures; PNG/SVG only."""
import paths  # Initialize portable cache before Matplotlib
from pathlib import Path
import json,os,csv
from paths import OUTPUT as BASE, CACHE as WORK, INPUTS, CITIES

import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap,Normalize
from matplotlib.lines import Line2D

source=json.loads((INPUTS/'city_hop_percentiles.json').read_text(encoding='utf-8'))
data=source['cities'];ps=np.array(source['percentiles'],dtype=float)
assert len(data)==53 and ps.tolist()==list(range(10,100,5))+[99]
assert not any(r['slug']=='tehran' for r in data)
ranked=sorted(data,key=lambda r:(-r['hop_quantiles'][-1],-r['max_hop'],r['city'].casefold()))
top=ranked[:3]
bottom=sorted(data,key=lambda r:(r['hop_quantiles'][-1],r['max_hop'],r['city'].casefold()))[:3]
names={'singapur':'Singapore','Juhansburg':'Johannesburg','Chigago':'Chicago',
       'BrusselsCapital':'Brussels','Genevre':'Geneva','newyork':'New York',
       'lasvegas':'Las Vegas','rodos':'Rhodes','izmir':'Izmir','ankara':'Ankara',
       'london':'London','amsterdam':'Amsterdam','ottawa':'Ottawa','paris':'Paris',
       'Sao Paulo':'São Paulo','Hong Kong':'Hong Kong Island','Washington':'Washington, DC'}
def name(r):return names.get(r['city'],r['city'])
styles={}
for r,c,m in zip(top,['#73001f','#df242b','#f47e65'],['o','s','^']):styles[r['slug']]=(c,m)
for r,c,m in zip(bottom,['#004529','#238b45','#78b83b'],['D','v','P']):styles[r['slug']]=(c,m)
line_styles={r['slug']:pattern for group in [top,bottom] for r,pattern in zip(group,['-',(0,(6,3)),(0,(6,2,1.5,2))])}
plt.rcParams.update({'font.family':'Arial','font.size':15,'axes.labelsize':27,
                     'svg.fonttype':'none','axes.linewidth':.8})

def monotone_cubic(y,newx):
    """Shape-preserving cubic Hermite interpolation with harmonic-mean slopes."""
    y=np.asarray(y,dtype=float);h=np.diff(ps);d=np.diff(y)/h;m=np.zeros(len(y))
    for i in range(1,len(y)-1):
        if d[i-1]*d[i]>0:
            w1=2*h[i]+h[i-1];w2=h[i]+2*h[i-1]
            m[i]=(w1+w2)/(w1/d[i-1]+w2/d[i])
    for idx,h0,h1,d0,d1 in [(0,h[0],h[1],d[0],d[1]),(-1,h[-1],h[-2],d[-1],d[-2])]:
        v=((2*h0+h1)*d0-h0*d1)/(h0+h1)
        if np.sign(v)!=np.sign(d0):v=0
        elif np.sign(d0)!=np.sign(d1) and abs(v)>abs(3*d0):v=3*d0
        m[idx]=v
    j=np.clip(np.searchsorted(ps,newx,side='right')-1,0,len(y)-2)
    t=(newx-ps[j])/h[j]
    return (2*t**3-3*t**2+1)*y[j]+(t**3-2*t**2+t)*h[j]*m[j]+(-2*t**3+3*t**2)*y[j+1]+(t**3-t**2)*h[j]*m[j+1]

def export(fig,stem):
    for ext in ['png']:fig.savefig(BASE/f'{stem}.{ext}',dpi=320,facecolor='white')
    plt.close(fig)

xx=np.unique(np.r_[np.linspace(10,99,1200),ps])
fig=plt.figure(figsize=(24,13));ax=fig.add_axes([.065,.12,.79,.82])
others=[r for r in ranked if r['slug'] not in styles]
markers=['o','s','^','v','D','p','h','*','P','X','<','>']
city_styles={}
for i,r in enumerate(others):
    # Each of the 47 background cities has a distinct shape/tone combination.
    shade=[.30,.43,.57,.70][i//len(markers)]
    city_styles[r['slug']]={'color':str(shade),'marker':markers[i%len(markers)],
                            'fill':'none' if i//len(markers)%2 else str(shade)}
legend_handles={}
for i,r in enumerate(others):
    q=np.asarray(r['hop_quantiles']);yy=monotone_cubic(q,xx)
    assert np.allclose(monotone_cubic(q,ps),q)
    assert np.all(np.diff(yy)>=-1e-10) and yy.min()>=q.min()-1e-10 and yy.max()<=q.max()+1e-10
    st=city_styles[r['slug']]
    ax.plot(xx,yy,c=st['color'],lw=.8,alpha=.42,zorder=1,solid_capstyle='round',solid_joinstyle='round')
    legend_handles[r['slug']]=Line2D([0],[0],color=st['color'],lw=1,
            marker=st['marker'],ms=9.2,markerfacecolor=st['fill'],markeredgewidth=1.25)
for r in top+bottom:
    c,m=styles[r['slug']];q=r['hop_quantiles']
    ax.plot(xx,monotone_cubic(q,xx),c=c,lw=2.8,linestyle=line_styles[r['slug']],zorder=4,solid_capstyle='round',solid_joinstyle='round')
    ax.plot(ps,q,linestyle='none',c=c,marker=m,ms=10.8,markeredgecolor='white',markeredgewidth=.8,zorder=5)
    legend_handles[r['slug']]=Line2D([0],[0],color=c,lw=2.35,marker=m,ms=10.2,markeredgecolor='white',markeredgewidth=.7)
ax.set(xlim=(8,101),ylim=(1.5,11.7),xlabel='Nodes (%)',ylabel='Uniqueness radius (hops)')
ax.set_xticks(ps,[f'{int(p)}%' for p in ps],rotation=0,ha='center',fontsize=25.2)
ax.set_yticks(range(2,12));ax.tick_params(axis='y',labelsize=31.5)
ax.tick_params(length=3,width=.7)
ax.spines[['top','right']].set_visible(False);ax.grid(axis='y',c='#e9edef',lw=.65,zorder=0)
ax.text(.02,.97,'53 cities',transform=ax.transAxes,color='#737c83',fontsize=22.5,va='top')
label_y={'bangkok':11,'dubai':7.55,'melbourne':6.55}
# Lower-rank labels follow the actual endpoint order, with the lowest below.
label_y.update({r['slug']:height for r,height in zip(bottom,[3.25,4.05,4.85])})
city_labels=[]
for r in top+bottom:
    color,_=styles[r['slug']]
    city_labels.append(ax.annotate(name(r),xy=(99,r['hop_quantiles'][-1]),
                xytext=(102,label_y[r['slug']]),ha='left',va='center',
                color=color,fontweight='bold',fontsize=27,annotation_clip=False,
                arrowprops={'arrowstyle':'-','color':color,'lw':1,'connectionstyle':'arc3,rad=.08'},zorder=8))
fig.canvas.draw();renderer=fig.canvas.get_renderer()
for txt in city_labels+ax.get_xticklabels()+ax.get_yticklabels()+[ax.xaxis.label,ax.yaxis.label]:
    box=txt.get_window_extent(renderer)
    assert box.y1<=fig.bbox.height and box.x0>=0 and box.x1<=fig.bbox.width,txt.get_text()
export(fig,'city_hop_curves_refined')

(BASE/'city_hop_curves_refined_caption.md').write_text(
    'Hop-radius quantile profiles for 53 cities. Red tones highlight Bangkok, Dubai, and Melbourne; '
    'green tones highlight Geneva, Washington, DC, and Hong Kong Island. Within each group, solid, dashed, and dash-dot lines supplement the dark, medium, and light colors. Other cities use thin gray lines without markers. The six highlighted cities are labelled directly at the right of their curves; no legend is shown. '
    'Colored markers show observed nearest-rank quantiles at 10%, 15%, ..., 95%, and 99%. '
    'Smooth lines use monotone shape-preserving cubic Hermite interpolation through the sampled quantiles; '
    'fractional heights between markers are visual interpolation rather than measured hop values.\n',encoding='utf-8')

print('Updated line figure: markers only for six highlighted cities; stronger colors and distinct line styles.')
