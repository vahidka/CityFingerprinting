"""Native Matplotlib Figure 11 from all four network size groups."""
import paths  # Initialize portable cache before Matplotlib
import json
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from interpolation import PchipInterpolator
from paths import INPUTS, OUTPUT, prepare_numeric_inputs

def main():
    prepare_numeric_inputs()
    cities = json.loads((INPUTS/'expected_h_city_features.json').read_text(encoding='utf-8'))['cities']
    thresholds = [(0,10000),(10000,50000),(50000,100000),(100000,float('inf'))]
    labels = ['Fewer than 10,000 nodes', '10,000 to 49,999 nodes', '50,000 to 99,999 nodes', 'At least 100,000 nodes']
    markers = ['o','s','^','D','v','P','X','<','>','p','h','d','*','8','H','+','x','1','2']
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':14,'axes.labelsize':20})
    groups = [sorted((r for r in cities if lo<=int(r['nodes'])<hi), key=lambda r:r['name'].casefold()) for lo,hi in thresholds]
    if len(cities)==53:
        assert list(map(len,groups)) == [12,19,7,15]
    audit=[]
    for i,(group,label) in enumerate(zip(groups,labels),1):
        cutoff=max(int(r['finite_hop_q99']) for r in group)
        full_hop=max(int(r['max_hop']) for r in group)
        full=np.arange(1,full_hop+1)
        probabilities=np.array([[100*int(r['finite_hop_counts'].get(str(k),0))/int(r['finite_hop_nodes']) for k in full] for r in group])
        assert np.allclose(probabilities.sum(axis=1),100)
        observed=np.arange(1,cutoff+1)
        smooth=np.linspace(1,cutoff,1200)
        fig,ax=plt.subplots(figsize=(10,5.2))
        fig.subplots_adjust(left=.10,right=.99,bottom=.14,top=.98)
        for j,(city,p) in enumerate(zip(group,probabilities)):
            color=matplotlib.colors.to_hex(matplotlib.colormaps['tab20'].colors[(j*7)%20])
            ax.plot(smooth,PchipInterpolator(observed,p[:cutoff])(smooth),color=color,lw=1.4,alpha=.82)
            ax.plot(observed,p[:cutoff],ls='none',marker=markers[j%len(markers)],ms=5,color=color,markeredgewidth=.3,label=city['name'])
        mean=probabilities.mean(axis=0)
        ax.plot(smooth,PchipInterpolator(observed,mean[:cutoff])(smooth),color='#20252b',lw=2.4,ls='--',label='Mean city distribution')
        ax.set(xlabel='Uniqueness radius (hops)',ylabel='Nodes (%)',xlim=(.8,cutoff+.2),ylim=(0,max(75,probabilities[:,:cutoff].max()*1.12)))
        ax.set_xticks(observed)
        ax.spines[['top','right']].set_visible(False)
        ax.grid(axis='y',color='#e7ecef',lw=.6)
        ax.legend(loc='upper right',fontsize=8.5,ncol=2,frameon=False)
        ax.text(.02,.97,label,transform=ax.transAxes,va='top',fontsize=11,color='#53616b')
        fig.savefig(OUTPUT/f'radius_size_group_{i}.png',dpi=240,facecolor='white')
        plt.close(fig)
        audit.append({'group':i,'slugs':[r['slug'] for r in group],'displayed_hops':observed.tolist(),'full_hops':full.tolist(),'pmf_percent':probabilities.tolist(),'mean_city_pmf_percent':mean.tolist()})
    (OUTPUT/'size_distribution_data.json').write_text(json.dumps(audit,indent=2),encoding='utf-8')

if __name__=='__main__':
    main()
