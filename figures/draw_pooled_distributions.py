"""Native Matplotlib Figure 12 from authoritative pooled Excel counts."""
import paths  # Initialize portable cache before Matplotlib
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from paths import OUTPUT, sheets

def main():
    data=sheets()
    cases=[('Pooled Hops','hop',7,'Uniqueness radius (hops)','uniqueness_radius_distribution',(3,5)),('Pooled Degrees','degree',12,'Node degree','degree_distribution',(3,4))]
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':17,'axes.labelsize':20})
    for table,field,limit,label,stem,highlight in cases:
        rows=data[table]
        counts={int(r[field]):int(r['node_count']) for r in rows}
        population=sum(counts.values())
        assert population==3222867 if len(data['City Results'])==53 else population>0
        x=np.arange(1,limit+1)
        y=np.array([100*counts.get(int(k),0)/population for k in x])
        fig,ax=plt.subplots(figsize=(9,4.8))
        fig.subplots_adjust(left=.12,right=.98,bottom=.18,top=.95)
        ax.bar(x,y,width=.72,color='#267c8b',edgecolor='none',zorder=3)
        for k,p in zip(x,y):
            ax.text(k,p+.7,f'{p:.1f}',ha='center',va='bottom',fontsize=13,color='#263f49')
        share=sum(counts.get(k,0) for k in range(highlight[0],highlight[1]+1))/population*100
        bracket_y=max(y)+8
        ax.plot([highlight[0],highlight[0],highlight[1],highlight[1]],[bracket_y-1.7,bracket_y,bracket_y,bracket_y-1.7],color='#526873',lw=1.1)
        ax.text(sum(highlight)/2,bracket_y+1,f'{share:.1f}%',ha='center',fontsize=17,color='#263f49')
        ax.set(xlabel=label,ylabel='Nodes (%)',xticks=x,xlim=(.25,limit+.75),ylim=(0,bracket_y+7))
        ax.spines[['top','right']].set_visible(False)
        ax.grid(axis='y',color='#e7ecef',lw=.6,zorder=0)
        fig.savefig(OUTPUT/f'{stem}.png',dpi=240,facecolor='white')
        plt.close(fig)

if __name__=='__main__':
    main()
