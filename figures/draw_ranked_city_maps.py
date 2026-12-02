"""Draw map pairs for the three lowest and highest city uniqueness quantiles."""
import paths  # Initialize portable cache before Matplotlib
import json
import sys

from draw_bangkok_network import BASE, prepare
from paths import INPUTS
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from matplotlib.colors import BoundaryNorm, ListedColormap
from matplotlib.cm import ScalarMappable
import numpy as np


def draw(city, out):
    slug = city['slug']
    data = prepare(slug)
    hops = data['hops']
    cutoff = int(hops.max())
    assert cutoff == city['max_hop']
    displayed = np.maximum(hops, 1)
    scale_max = 10
    colors = plt.get_cmap('YlGnBu')(np.linspace(.20, .98, scale_max))
    cmap = ListedColormap(colors)
    norm = BoundaryNorm(np.arange(.5, scale_max + 1.5), scale_max)
    boundaries = data['boundaries']
    lo_x, hi_x, lo_y, hi_y = data['extent']
    if slug == 'dubai' and boundaries:
        # Frame the main Dubai polygon and leave the detached Hatta area out.
        main = max(boundaries, key=lambda ring: np.prod(np.ptp(ring, axis=0)))
        boundaries = [main]
        lower, upper = main.min(axis=0), main.max(axis=0)
        pad = .035 * max(upper - lower)
        lo_x, lo_y = lower - pad
        hi_x, hi_y = upper + pad
    fig = plt.figure(figsize=(14, 7))
    axes = [fig.add_axes([.022, .15, .47, .82]), fig.add_axes([.508, .15, .47, .82])]
    for ax in axes:
        ax.set(xlim=(lo_x, hi_x), ylim=(lo_y, hi_y), aspect='equal')
        ax.set_axis_off()
        if slug != 'hong_kong':
            ax.add_collection(LineCollection(boundaries, colors='#B1BAC6',
                                             linewidths=.5, linestyles='dashed'))
        north_x, north_y = (.73, .29) if slug == 'hong_kong' else (.93, .17)
        ax.annotate('N', (north_x, north_y), xytext=(north_x, north_y + .08), xycoords='axes fraction',
                    ha='center', va='bottom', fontsize=10,
                    arrowprops={'arrowstyle': '<|-', 'color': '#475569'}, zorder=10)

    road_width = .24 * (1.10 if slug == 'geneva' else 1)
    road_color = tuple(.9 * np.array([98, 112, 128]) / 255) if slug == 'geneva' else '#627080'
    axes[0].add_collection(LineCollection(data['roads'], colors=[road_color], linewidths=road_width))
    axes[1].add_collection(LineCollection(data['straight'], colors='#6B7786', linewidths=.22))
    axes[1].add_collection(LineCollection(data['curves'] + data['loops'],
                                          colors='#6B7786', linewidths=.25))
    for hop in range(1, cutoff + 1):
        color = colors[min(hop, scale_max) - 1]
        points = data['positions'][displayed == hop]
        if not len(points):
            continue
        t = (hop - 1) / (cutoff - 1)
        diameter = 1.15 + 1.70 * np.sqrt(t) + 1.35 * t**1.5
        axes[1].scatter(*points.T, s=diameter**2, color=[color],
                        linewidths=0, zorder=2 + hop / 100)
    left, right = axes
    gap = right.get_position().x0 - left.get_position().x1
    shift = 3 * gap / 8
    if slug == 'hong_kong':
        road_right = max(road[:, 0].max() for road in data['roads'])
        graph_left = data['positions'][:, 0].min()
        padding = (hi_x - road_right + graph_left - lo_x) / (hi_x - lo_x)
        visible_gap = gap / 2 + padding * left.get_position().width
        shift = gap / 4 + 3 * visible_gap / 8
    for ax, offset in ((left, shift), (right, -shift)):
        box = ax.get_position(original=True)
        ax.set_position([box.x0 + offset, box.y0, box.width, box.height])
    assert np.isclose(right.get_position().x0 - left.get_position().x1, gap - 2 * shift)
    ticks = [1, 5, 10]
    bar = fig.colorbar(ScalarMappable(norm=norm, cmap=cmap),
                       cax=fig.add_axes([.56 - shift, .115, .37, .023]),
                       orientation='horizontal', ticks=ticks)
    bar.set_label('Minimum uniqueness radius (hops)', fontsize=24)
    bar.ax.set_xticklabels(['1', '5', '10+'])
    bar.ax.tick_params(labelsize=20)
    fig.savefig(out / f'{slug}_road_and_uniqueness_maps.png', dpi=300, facecolor='white')
    plt.close(fig)
    print(slug, cutoff, len(hops), flush=True)


def main():
    data = json.loads((INPUTS / 'city_hop_percentiles.json').read_text(encoding='utf-8'))
    cities = data['cities']
    low = sorted(cities, key=lambda c: (c['hop_quantiles'][-1], c['max_hop'], c['city'].casefold()))[:3]
    # Bangkok already has its own three-panel figure in the manuscript.
    high = sorted((c for c in cities if c['slug'] != 'bangkok'),
                  key=lambda c: (-c['hop_quantiles'][-1], -c['max_hop'], c['city'].casefold()))[:3]
    out = BASE / 'ranked_city_maps'
    out.mkdir(exist_ok=True)
    selected = low + high
    requested = set(sys.argv[1:])
    if requested - {city['slug'] for city in selected}:
        raise SystemExit('Requested city is outside the ranked selection.')
    for city in selected:
        if requested and city['slug'] not in requested:
            continue
        draw(city, out)


if __name__ == '__main__':
    main()
