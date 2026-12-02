"""Figure dispatcher matching manuscript figure numbers 1 through 18."""
from pathlib import Path
import argparse
import subprocess
import sys

CODE=Path(__file__).resolve().parent
GENERATORS={
    1:[('draw_illustration_maps.py','--kind','makkasan')],
    2:[('draw_equivalence.py',)],
    3:[('draw_illustration_maps.py','--kind','ottawa')],
    4:[('draw_geneva_hop_search.py',)],
    5:[('draw_world_map.py',)],
    6:[('draw_city_hop_heatmap.py',)],
    7:[('draw_bangkok_three_panel.py',)],
    8:[('draw_ranked_city_maps.py',)],
    9:[('draw_city_hop_separate.py',)],
    10:[('draw_coverage_by_p99.py',)],
    11:[('draw_size_distributions.py',)],
    12:[('draw_pooled_distributions.py',)],
    13:[('draw_partial_sketch.py',),('draw_city_match_projection.py',)],
    14:[('draw_vertical_matches_with_road_thumbnails.py',)],
    15:[('draw_global_patterns.py',)],
    16:[('draw_simple_8_node_sketch.py',),('draw_mexico_unique_8_node_match.py',)],
    17:[('draw_road_sketch_13_nodes_unique.py',),('draw_beijing_unique_sketch_match.py',)],
    18:[('export_layered_panels.py',)],
}

def render(numbers):
    for number in numbers:
        if number not in GENERATORS:
            raise ValueError(f'Unknown manuscript figure {number}.')
        print(f'Rendering figure {number}',flush=True)
        for script,*args in GENERATORS[number]:
            subprocess.run([sys.executable,str(CODE/script),*args],check=True)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--figure',type=int,action='append',choices=range(1,19))
    parser.add_argument('--numeric',action='store_true',help='Render 6, 9, 10, 11 and 12 from Excel only.')
    parser.add_argument('--all',action='store_true')
    args=parser.parse_args()
    if not args.figure and not args.numeric and not args.all:
        parser.error('Choose --figure, --numeric or --all.')
    numbers=list(GENERATORS) if args.all else ([6,9,10,11,12] if args.numeric else args.figure)
    render(numbers)

if __name__=='__main__':
    main()
