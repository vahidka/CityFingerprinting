"""Recompute city results from the released numeric node and edge workbooks."""
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
import argparse,json,os,subprocess,sys

ROOT=Path(__file__).resolve().parents[1]

def replay(task):
    slug,name,results,output,expected,distances=task
    command=[sys.executable,'-m','road_fingerprinting.cli','replay',
             '--nodes-workbook',str(Path(results)/'cities'/f'{slug}.xlsx'),
             '--edges-workbook',str(Path(results)/'topology'/f'{slug}_edges.xlsx'),
             '--slug',slug,'--name',name,'--output',str(Path(output)/slug)]
    if expected:command.append('--expected')
    if not distances:command.append('--no-distances')
    folder=Path(output)/slug
    folder.mkdir(parents=True,exist_ok=True)
    with (folder/'replay.log').open('w',encoding='utf-8') as log:
        result=subprocess.run(command,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,text=True)
    if result.returncode:
        raise RuntimeError(f'Replay failed for {slug}. See {folder / "replay.log"}')
    return {'slug':slug,'status':'complete','output':str(folder)}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest',type=Path,default=ROOT/'config/study_manifest.json')
    parser.add_argument('--results',type=Path,default=ROOT/'results')
    parser.add_argument('--output',type=Path,default=ROOT/'data/cities')
    parser.add_argument('--city',nargs='+')
    parser.add_argument('--jobs',type=int,default=1)
    parser.add_argument('--expected',action='store_true')
    parser.add_argument('--distances',action='store_true',help='Include descriptive graph distance calculations')
    args=parser.parse_args()
    if args.jobs<1:parser.error('--jobs must be positive')
    entries=json.loads(args.manifest.read_text(encoding='utf-8'))
    wanted=set(args.city or [])
    selected=[r for r in entries if not wanted or r['slug'] in wanted]
    if wanted-{r['slug'] for r in selected}:parser.error('A requested city is absent from the manifest')
    for key in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS']:
        os.environ.setdefault(key,'1')
    tasks=[(r['slug'],r['name'],args.results.resolve(),args.output.resolve(),args.expected,args.distances) for r in selected]
    args.output.mkdir(parents=True,exist_ok=True)
    completed=[]
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        for result in pool.map(replay,tasks):
            completed.append(result)
            (args.output/'replay_progress.json').write_text(json.dumps(completed,indent=2),encoding='utf-8')
            print(json.dumps(result),flush=True)

if __name__=='__main__':main()
