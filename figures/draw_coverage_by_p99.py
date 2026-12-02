"""Group all 53 cities by the exact 99th-percentile hop."""
import paths  # Initialize portable cache before Matplotlib
from pathlib import Path
import os, json, csv
from paths import OUTPUT as BASE, CACHE as WORK, INPUTS, CITIES

import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

OUT = BASE/'coverage_by_p99'
OUT.mkdir(exist_ok=True)
data = json.loads((INPUTS/'city_hop_percentiles.json').read_text(encoding='utf-8'))
lookup = {r['slug']:r for r in data['cities']}
# Persist city styling independently of changes in percentile group membership.
city_styles=json.loads((INPUTS/'city_styles.json').read_text(encoding='utf-8'))
assert set(city_styles)==set(lookup)
groups = [(str(q), None, ' '.join(sorted(r['slug'] for r in data['cities'] if r['hop_quantiles'][-1]==q)))
          for q in sorted({r['hop_quantiles'][-1] for r in data['cities']})]
assert [int(g[0]) for g in groups] == [4,5,6,7,11]

names = {'lasvegas':'Las Vegas','rodos':'Rhodes','chigago':'Chicago','juhansburg':'Johannesburg','newyork':'New York',
         'singapur':'Singapore','brusselscapital':'Brussels','sao_paulo':'São Paulo',
         'washington':'Washington, DC'}
plt.rcParams.update({'font.family':'Arial','font.size':34.56,'axes.labelsize':45.36,
                     'axes.linewidth':1,'xtick.labelsize':38.016,'ytick.labelsize':38.016})
def smooth(x,y):
    x=np.asarray(x,dtype=float); y=np.asarray(y,dtype=float)
    d=np.diff(y)/np.diff(x); m=np.zeros(len(x))
    for j in range(1,len(x)-1):
        if d[j-1]*d[j]>0: m[j]=2*d[j-1]*d[j]/(d[j-1]+d[j])
    for j,a,b in [(0,d[0],d[1]),(-1,d[-1],d[-2])]:
        v=(3*a-b)/2
        m[j]=0 if v*a<=0 else min(v,3*a)
    xx=np.unique(np.r_[np.linspace(x[0],x[-1],800),x])
    j=np.clip(np.searchsorted(x,xx,side='right')-1,0,len(x)-2)
    t=xx-x[j]
    yy=(2*t**3-3*t**2+1)*y[j]+(t**3-2*t**2+t)*m[j]+(-2*t**3+3*t**2)*y[j+1]+(t**3-t**2)*m[j+1]
    assert np.all(np.diff(yy)>=-1e-9) and np.allclose(yy[np.searchsorted(xx,x)],y)
    return xx, yy

audit = []
for group_id, cmap, slugs in groups:
    slugs = slugs.split()
    fig, ax = plt.subplots(figsize=(16,13.5))
    fig.subplots_adjust(left=.14,right=.985,bottom=.14,top=.98)
    maxhop = max(lookup[s]['hop_quantiles'][-1] for s in slugs)
    colors = [city_styles[slug]['color'] for slug in slugs]
    assert len(colors)==len(slugs)
    handles=[]
    for i,(slug,color) in enumerate(zip(slugs, colors)):
        r = lookup[slug]
        from paths import city_hop_counts
        counts = city_hop_counts(slug)
        n = sum(counts.values())
        assert n == r['nodes'], (slug,n,r['nodes'])
        k = np.arange(1,r['max_hop']+1)
        cumulative = np.cumsum([counts.get(int(h),0) for h in k])
        y = cumulative/n*100
        assert cumulative[-1]==n and np.all(np.diff(y)>=0)
        for p,q in zip(data['percentiles'],r['hop_quantiles']):
            assert int(k[np.searchsorted(cumulative,int(np.ceil(p*n/100)))])==q
        first = int(np.flatnonzero(cumulative*10>n*9)[0])
        stop = int(np.searchsorted(cumulative, (99*n+99)//100))
        assert int(k[stop]) == r['hop_quantiles'][-1]
        plot_k, plot_y = k[:stop+1], y[:stop+1]
        marker = city_styles[slug]['marker']
        sx,sy=smooth(plot_k,plot_y)
        ax.plot(sx,sy,c=color,lw=2.5,zorder=3)
        line, = ax.plot(plot_k,plot_y,c=color,lw=2.5,marker=marker,ms=10,
                       markerfacecolor=city_styles[slug]['facecolor'],markeredgecolor=color,markeredgewidth=1.2,ls='none',
                       label=names.get(slug,slug.replace('_',' ').title()),zorder=3)
        ax.scatter(k[first],y[first],s=330,marker='*',color=color,
                   edgecolors='white',linewidths=1,zorder=5)
        handles.append(Line2D([],[],label=line.get_label(),color=color,lw=2.5,marker=marker,ms=10,markerfacecolor=city_styles[slug]['facecolor']))
        audit.append({'group':group_id,'slug':slug,'finite_nodes':n,
                      'maximum_hop':int(k[-1]),'plotted_final_hop':int(plot_k[-1]),'first_hop_above_90':int(k[first]),
                      'hop':plot_k.tolist(),'cumulative_percent':plot_y.tolist()})
    ax.axhline(99,color='#9ca3af',lw=1.2,ls='-',zorder=1)
    ax.axhspan(90,99,facecolor='#ffbd75',alpha=.3,zorder=0)
    ax.axhline(90,color='#d66a16',lw=3,ls=':',zorder=2)
    handles.append(Line2D([],[],color='#d66a16',lw=3,ls=':',label='90% threshold'))
    ax.legend(handles=handles,loc='lower right',ncol=2 if len(slugs)>5 else 1,
              fontsize=29.7,frameon=True,facecolor='white',edgecolor='#dedede',
              framealpha=.96,handlelength=1.4,columnspacing=.65,labelspacing=.3,handletextpad=.4)
    ax.set(xlabel='Radius (hops)',ylabel='Nodes with a unique\nneighborhood (%)',
           xlim=(.7,maxhop+.65),ylim=(-2,102))
    ticks= list(range(1,maxhop+1)) if maxhop<=16 else [1,3,5,7,9,12,15,18,21,24,27,31]
    ax.set_xticks(ticks)
    ax.set_yticks([0,20,40,60,80,90,99])
    ax.grid(axis='y',color='#e5e7eb',lw=.7)
    ax.spines[['top','right']].set_visible(False)
    fig.savefig(OUT/f'coverage_p99_{int(group_id):02d}_hops.png',dpi=300,facecolor='white')
    plt.close(fig)
assert len(audit)==53 and {r['slug'] for r in audit}==set(lookup)
assert all(r['plotted_final_hop']==int(r['group']) for r in audit)
(OUT/'coverage_values.json').write_text(json.dumps(audit,indent=2),encoding='utf-8')
(OUT/'README.md').write_text('All 53 cities grouped by the nearest-rank 99th-percentile hop: 4 (2 cities), 5 (22), 6 (19), 7 (9), and 11 (1). Each city occurs exactly once. Curves end at the first integer hop reaching at least 99%; actual observed endpoint percentages are retained. Monotone cubic Hermite curves through observed integer-hop markers, with no overshoot; interpolation is a visual guide. Orange translucent band spans 90-99%. Distinct colors and large markers. Stars mark the first hop strictly above 90%. All source counts and stored quantiles validated. PNG only.\n',encoding='utf-8')
print(f'Generated five PNG figures; verified {len(audit)} city profiles and all stored quantiles.')




