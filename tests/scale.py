#!/usr/bin/env python3
"""Synthetic scale check on Linux; no comparative claims. Uses disposable files."""
import csv,json,pathlib,random,resource,subprocess,sys,tempfile,time
binary=pathlib.Path(sys.argv[1] if len(sys.argv)>1 else 'target/release/freym').resolve()
with tempfile.TemporaryDirectory() as d:
 p=pathlib.Path(d);r=random.Random(137)
 for name in ['a','b']:
  t=0
  with (p/(name+'.csv')).open('w',newline='') as f:
   w=csv.writer(f);w.writerow(['Application','ProcessID','SwapChainAddress','MsBetweenPresents','TimeInMs','Dropped'])
   for _ in range(500000):
    x=r.choice([8.33,10.0,12.5,16.67,55.,100.]);t+=x;w.writerow(['Synthetic.exe',1,'0x1',x,f'{t:.3f}',0])
 t=time.perf_counter();subprocess.run([str(binary),'compare',str(p/'a.csv'),'1',str(p/'b.csv'),'1','presents',str(p/'out')],stdout=subprocess.DEVNULL,check=True);elapsed=time.perf_counter()-t
 report=json.load(open(p/'out/report.json'));assert report['baseline']['stats']['valid']==report['candidate']['stats']['valid']==500000
 print('Synthetic rows: 500000 + 500000');print('Input bytes:',sum(x.stat().st_size for x in [p/'a.csv',p/'b.csv']));print('elapsed_seconds=%.3f peak_child_rss_KiB=%d'%(elapsed,resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss));print('Note: one cloud Linux run; no hardware/game capture and no comparative performance claim.')
