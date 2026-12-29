import json,random,subprocess,concurrent.futures,hashlib
from pathlib import Path
path=Path(__file__).parent;out=path/"ta-speech";out.mkdir(exist_ok=True)
rng=random.Random(641);jobs=[]
for label,file in [("male","ta-rows.json"),("female","ta-female.json")]:
 rows=json.loads((path/file).read_text())["rows"];speakers=sorted({r["row"]["speaker_id"] for r in rows});rng.shuffle(speakers);test=set(speakers[:max(5,len(speakers)//4)])
 for split,limit in [("train",50),("test",17)]:
  pool=[r for r in rows if (r["row"]["speaker_id"] in test)==(split=="test")];rng.shuffle(pool)
  for r in pool[:limit]:
   url=r["row"]["audio"][0]["src"];assert url.startswith("https://datasets-server.huggingface.co/assets/ylacombe/google-tamil/")
   jobs.append(dict(gender=label,split=split,speaker=label+"-"+str(r["row"]["speaker_id"]),row=r["row_idx"],url=url))
def get(j):
 p=out/f"{j['gender']}-{j['row']}.wav"
 try:
  if not p.exists():subprocess.run(["curl","-fLsS","--retry","1","--max-time","35",j["url"],"-o",str(p)],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
  b=p.read_bytes();assert b[:4]==b"RIFF";return {k:v for k,v in j.items() if k!="url"}|dict(file=p.name,sha256=hashlib.sha256(b).hexdigest())
 except Exception:return None
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
 results=[]
 for i,r in enumerate(ex.map(get,jobs),1):
  if r:results.append(r)
  if i%10==0:print(i,len(results),flush=True)
(out/"manifest.json").write_text(json.dumps(results,indent=2))
print("Fetched",len(results),"of",len(jobs),flush=True)
