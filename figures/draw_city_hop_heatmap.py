"""Publication heatmap annotated at the displayed 10th/99th percentiles."""
import paths  # Initialize portable cache before Matplotlib
from pathlib import Path
import os,json
from paths import OUTPUT as BASE, CACHE as WORK, INPUTS, CITIES

import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap,PowerNorm

payload=json.loads((INPUTS/'city_hop_percentiles.json').read_text(encoding='utf-8'))
# Rank numerically, keeping the three highlighted lowest cities together
# at the right edge when other cities have identical Q99 and maximum values.
lowest=sorted(payload['cities'],key=lambda r:(r['hop_quantiles'][-1],r['max_hop'],r['city'].casefold()))[:3]
lowest_slugs={r['slug'] for r in lowest}
rows=sorted(payload['cities'],key=lambda r:(-r['hop_quantiles'][-1],-r['max_hop'],r['slug'] in lowest_slugs,r['city'].casefold()))
assert len(rows)==53
ps=payload['percentiles'];values=np.array([r['hop_quantiles'] for r in rows]).T
assert values.shape==(19,53)
names={'singapur':'Singapore','Juhansburg':'Johannesburg','Chigago':'Chicago',
       'BrusselsCapital':'Brussels','Genevre':'Geneva','newyork':'New York',
       'lasvegas':'Las Vegas','rodos':'Rhodes','izmir':'Izmir','ankara':'Ankara',
       'london':'London','amsterdam':'Amsterdam','ottawa':'Ottawa','paris':'Paris','Sao Paulo':'São Paulo'}
# Derive highlighted cities from the current data so corrected values also
# update which cities receive the highest and lowest rank colours.
highlight={r['slug']:c for r,c in zip(rows[:3],['#8d1725','#c84444','#dc7772'])}
highlight.update({r['slug']:c for r,c in zip(lowest,['#176841','#399568','#5a9b73'])})

plt.rcParams.update({'font.family':'Arial','font.size':14,'axes.labelsize':18,
                     'svg.fonttype':'none','axes.linewidth':.6})
fig=plt.figure(figsize=(19,9.6),facecolor='white')
ax=fig.add_axes([.075,.28,.835,.67])
cax=fig.add_axes([.93,.33,.010,.57])

# A continuous, stronger-contrast sequence; the labelled colorbar gives the
# exact (nonlinear) transfer function, while the source values remain intact.
cmap=LinearSegmentedColormap.from_list('porcelain_teal_ink',
      ['#f2f6f7','#c9e0df','#89bdbf','#4a929f','#28657f','#203e64','#172840'],N=512)
norm=PowerNorm(gamma=.70,vmin=2,vmax=11)
im=ax.imshow(values,origin='lower',aspect='auto',interpolation='bilinear',
             interpolation_stage='data',extent=(-.5,52.5,-.5,18.5),cmap=cmap,norm=norm)

# Keep endpoint labels fixed; each other sampled hop is labelled at first occurrence.
annotation_records=[]
for i,r in enumerate(rows):
    positions=[0,18]
    seen={int(values[0,i]),int(values[-1,i])}
    for yy in range(1,18):
        value=int(values[yy,i])
        if value not in seen:
            positions.append(yy);seen.add(value)
    assert len(positions)==len(set(int(v) for v in values[:,i]))
    annotation_records.append({'city':r['city'],'labels':[{'percentile':ps[y],'hop':int(values[y,i])} for y in sorted(positions)]})
    for yy in positions:
        value=int(values[yy,i])
        color='white' if value>=5 else '#243e4a'
        ax.text(i,yy,str(value),ha='center',va='center',fontsize=16.8,
                color=color,fontweight='bold' if r['slug'] in highlight else 'normal',zorder=7)
assert [rows[i]['hop_quantiles'][-1] for i in range(3)]==[11,7,7]
ax.set_xlim(-.5,52.5);ax.set_ylim(-.5,18.5)
ax.set_yticks(range(19),[f'{p}%' for p in ps],fontsize=16.8)
ax.set_xticks(range(53),[names.get(r['city'],r['city']) for r in rows],rotation=90,ha='center',fontsize=16.32)
ax.set_ylabel('Nodes (%)',labelpad=14)
ax.set_xlabel('Cities',labelpad=13)
ax.tick_params(axis='y',length=0,pad=9)
ax.tick_params(axis='x',length=0,pad=9)
for label,r in zip(ax.get_xticklabels(),rows):
    label.set_color(highlight.get(r['slug'],'#53616b'))
    if r['slug'] in highlight:label.set_fontweight('bold')
for label in [ax.get_yticklabels()[0],ax.get_yticklabels()[-1]]:
    label.set_fontweight('bold');label.set_color('#344754')
for spine in ax.spines.values():spine.set_visible(False)

cb=fig.colorbar(im,cax=cax,ticks=range(2,12));cb.outline.set_visible(False)
cb.ax.tick_params(labelsize=19.5,length=0,pad=6)
cb.set_label('Uniqueness radius (hops)',fontsize=24,labelpad=12)

# Verify text boxes stay within the export, including the longest city labels.
fig.canvas.draw();renderer=fig.canvas.get_renderer()
for txt in ax.get_xticklabels()+ax.get_yticklabels()+[ax.xaxis.label,ax.yaxis.label,cb.ax.yaxis.label]:
    bounds=txt.get_window_extent(renderer)
    assert bounds.x0>=0 and bounds.y0>=0 and bounds.x1<=fig.bbox.width and bounds.y1<=fig.bbox.height,str(txt.get_text())
for extension in ['png']:
    fig.savefig(BASE/f'city_hop_heatmap.{extension}',dpi=320,facecolor='white')
plt.close(fig)
(BASE/'city_hop_heatmap_column_order.json').write_text(json.dumps([r['slug'] for r in rows],indent=2),encoding='utf-8')
(BASE/'city_hop_heatmap_annotations.json').write_text(json.dumps(annotation_records,ensure_ascii=False,indent=2),encoding='utf-8')
(BASE/'city_hop_heatmap_caption.md').write_text(
    'Hop-radius profiles for 53 cities, ordered by the 99th-percentile hop and then the actual maximum. '
    'Percentile rows span 10%, 15%, ..., 95%, and 99%. Numerals in the bottom and top cells show '
    'the 10th- and 99th-percentile hop values respectively. '
    'Each other distinct sampled hop is labelled once at its first occurrence among the displayed percentile rows. '
    'Hop values skipped by the percentile sampling are not invented or interpolated as numeric labels. '
    'Red labels emphasize Bangkok, Dubai, and Melbourne; green labels emphasize Geneva, Washington, and Hong Kong. '
    'The continuous color scale uses a labelled power normalization (gamma 0.70) to improve contrast. '
    'Bilinear display interpolation smooths transitions without altering the source values.\n',encoding='utf-8')
print('Heatmap corrected: 10th/99th percentile cell labels; highest three 99th-percentile values = 11, 7, 7.')
