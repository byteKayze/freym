import hashlib,pathlib,urllib.request
rev='02aa0982242107ff8241bf05e814ffea397663be'
expected={'test_case_0_v1.csv':'c44407ee31bf829f241a8e64d5e8f5e5209d042b312c46f2da0bd26e330a979f','test_case_1_v1.csv':'847c8ce11556d6308278aab665fd706fa730afe4e6d6fdd7fd4edfbe0b625e8b','test_case_0_v2.csv':'46a596f04065f76364f37eaf9b5edc064132a71daa8e7650c29cf2ef537041af','test_case_1_v2.csv':'744bb42853b8821f6c97ef6a7b5bd588617bf2fb1ab47ef955dba90c9c7a28d8'}
p=pathlib.Path('fixtures');p.mkdir(exist_ok=True)
for name,hash_ in expected.items():
 url=f'https://raw.githubusercontent.com/GameTechDev/PresentMon/{rev}/Tests/Gold/{name}'
 with urllib.request.urlopen(url,timeout=20) as f:data=f.read(4*1024*1024+1)
 assert len(data)<=4*1024*1024 and hashlib.sha256(data).hexdigest()==hash_,name
 target=p/name
 if target.exists(): assert target.read_bytes()==data,name
 else:
  with target.open('xb') as f:f.write(data)
 print(name,hash_)
