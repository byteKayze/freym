#!/usr/bin/env python3
"""Independent subprocess acceptance. Public upstream fixtures optional and never bundled."""
import csv, hashlib, json, math, os, pathlib, random, subprocess, sys, tempfile, xml.etree.ElementTree as ET
from upstream_fixtures import EXPECTED, LICENSE, verify_file
BIN=pathlib.Path(sys.argv[1] if len(sys.argv)>1 else 'target/release/freym').resolve()
FIX=pathlib.Path('fixtures').resolve()
REQUIRE_FIXTURES='--require-fixtures' in sys.argv[2:]
if REQUIRE_FIXTURES:
 for name in EXPECTED:
  verify_file(FIX,name)
count=0

def check(cond, name):
 global count
 assert cond,name
 count+=1; print(f'PASS {count:02d} {name}',flush=True)

def cli(*args,ok=True):
 p=subprocess.run([str(BIN),*map(str,args)],capture_output=True,encoding='utf-8',timeout=30)
 assert (p.returncode==0)==ok,(args,p.returncode,p.stdout,p.stderr)
 return p.stdout if ok else p.stderr

def make(p, values, app='Игра.exe', other=False, chrono=True, metric='MsBetweenPresents'):
 with p.open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.writer(f); w.writerow(['Application','ProcessID','SwapChainAddress',metric,'TimeInMs','Dropped']);t=0
  for i,v in enumerate(values):
   t+=float(v) if isinstance(v,(int,float)) and math.isfinite(v) else 0
   w.writerow([app,2,'0xCAFE',v,t if chrono else -i,0]);
   if other: w.writerow(['other.exe',9,'0xAB',999,t,1])

def oracle(xs):
 a=sorted(xs); n=len(a); k=math.ceil(n/100); run=best=0.; longest=frames=0
 for x in xs:
  if x>50: run+=x;frames+=1;best=max(best,run);longest=max(longest,frames)
  else: run=0.;frames=0
 return dict(avg_fps=1000*n/sum(a),p50_ms=a[math.ceil(n*.50)-1],p95_ms=a[math.ceil(n*.95)-1],p99_ms=a[math.ceil(n*.99)-1],slow1_mean_fps=1000*k/sum(a[-k:]),longest_slow_run_ms=best,longest_slow_run_frames=longest)

def close(act, exp): return all(math.isclose(act[k],v,rel_tol=1e-10,abs_tol=1e-10) for k,v in exp.items())

def compare(a,ai,b,bi,m,out):
 r=json.loads(cli('compare',a,ai,b,bi,m,out)); assert r==json.loads((out/'report.json').read_text(encoding='utf-8'));root=ET.parse(out/'card.svg').getroot();assert root.get('width')=='1080' and root.get('height')=='1920';return r

with tempfile.TemporaryDirectory() as td:
 p=pathlib.Path(td); a=p/'a.csv'; b=p/'b.csv'; x=[60]+[10]*9;x=x*100; y=[60]*100+[10]*900
 make(a,x,other=True);make(b,y,other=True)
 check('Игра.exe' in cli('list',a,'presents') and 'other.exe' in cli('list',a,'presents'),'UTF-8 BOM, Cyrillic and isolated processes')
 # BTree lex order other < Cyrillic
 r=compare(a,2,b,2,'presents',p/'output');check(close(r['baseline']['stats'],oracle(x)) and close(r['candidate']['stats'],oracle(y)),'independent exact metric oracle')
 check(r['baseline']['stats']['longest_slow_run_ms']==60 and r['candidate']['stats']['longest_slow_run_ms']==6000 and r['mean_change_pct']==0,'equal histogram, 100x contiguous slow burst')
 check(r['baseline']['sha256']==hashlib.sha256(a.read_bytes()).hexdigest() and r['candidate']['sha256']==hashlib.sha256(b.read_bytes()).hexdigest(),'input SHA-256 exact')
 check('new output folder required' in cli('compare',a,2,b,2,'presents',p/'output',ok=False),'never overwrite output directory')
 check('different applications' in cli('compare',a,1,b,2,'presents',p/'bad',ok=False),'cross-application comparison blocked')
 check('missing column' in cli('list',a,'frametime',ok=False),'no implicit metric substitution')
 check('group 3 missing' in cli('compare',a,3,b,2,'presents',p/'bad',ok=False),'out-of-range selection')
 make(a,[12,'NA',0,60]);make(b,[12,12,60]);r=compare(a,1,b,1,'presents',p/'excluded');check(r['baseline']['stats']['missing']==1 and r['baseline']['stats']['nonpositive']==1 and r['baseline']['stats']['longest_slow_run_ms'] is None,'exclusions explicit, burst invalidated')
 make(a,[10,60,60],chrono=False);r=compare(a,1,b,1,'presents',p/'unsorted');check(not r['baseline']['stats']['chronological_check'] and r['baseline']['stats']['longest_slow_run_ms'] is None,'nonmonotonic trace refuses burst claim')
 make(a,[12,1500,12]);r=compare(a,1,b,1,'presents',p/'spike');check(r['baseline']['stats']['over_1000ms']==1 and r['baseline']['stats']['max_ms']==1500,'outlier retained and warning')
 make(a,[12,'broken']);check('invalid metric number' in cli('list',a,'presents',ok=False),'malformed metric values refuse')
 make(a,[float('inf')]);check('non-finite' in cli('list',a,'presents',ok=False),'nonfinite rejected')
 a.write_text('Application,ProcessID,SwapChainAddress,MsBetweenPresents,msbetweenpresents\nfoo,1,0x1,12,13\n');check('duplicate CSV header' in cli('list',a,'presents',ok=False),'ambiguous headers rejected')
 a.write_text('Application,ProcessID,SwapChainAddress,MsBetweenPresents\nfoo,1,0x1\n');check('CSV error' in cli('list',a,'presents',ok=False),'truncated row rejected')
 rng=random.Random(137);x=[rng.choice([6.94,8.33,16.67,55,120]) for _ in range(1913)]; y=[rng.choice([8.33,16.67,45,99]) for _ in range(2003)];make(a,x);make(b,y);r=compare(a,1,b,1,'presents',p/'random');check(close(r['baseline']['stats'],oracle(x)) and close(r['candidate']['stats'],oracle(y)),'seeded random data independent oracle')
 for fmt,m,idx,metric in [('v1','presents',5,'msBetweenPresents'),('v2','frametime',3,'FrameTime')]:
  a,b=FIX/f'test_case_0_{fmt}.csv',FIX/f'test_case_1_{fmt}.csv'
  if not (a.exists() or b.exists()) and not REQUIRE_FIXTURES: continue
  for name in [LICENSE,a.name,b.name]: verify_file(FIX,name)
  r=compare(a,10,b,idx,m,p/f'upstream_{fmt}')
  for file,key in [(a,'baseline'),(b,'candidate')]:
   s=r[key];k=s['group'];rr=list(csv.DictReader(file.open(encoding='utf-8-sig')));xs=[float(row[metric]) for row in rr if row['Application']==k['application'] and int(row['ProcessID'])==k['pid'] and int(row['SwapChainAddress'],16)==int(k['swapchain'],16)]
   assert close(s['stats'],oracle(xs)),(file,s['stats'],oracle(xs))
  check(True,'official PresentMon golden trace '+fmt+' (actual upstream test dataset, not game run)')
print(f'PASS {count}/{count}')
