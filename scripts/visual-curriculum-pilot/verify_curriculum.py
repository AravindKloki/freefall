"""Verify assets, timing, provenance and designed defect coverage, not creative quality."""
import hashlib,json
from pathlib import Path
from PIL import Image
import numpy as np
root=Path(__file__).resolve().parent
records=[json.loads(x) for x in (root/'training_pairs.jsonl').read_text().splitlines()]
projects=sorted({x['project'] for x in records})
assert len(projects)==8 and len(records)==16 and all(not x['production_eligible'] for x in records)
assets=[];checks=[]
for project in projects:
 f=root/'assets'/project
 t=json.loads((f/'timeline.json').read_text());beat=t['beats'];assert len(beat)==3
 assert beat[0]['start_seconds']==0 and beat[-1]['end_seconds']==t['duration_seconds']
 assert all(a['end_seconds']==b['start_seconds'] for a,b in zip(beat,beat[1:]))
 assert all(a['end_seconds']>a['start_seconds'] for a in beat)
 im=[]
 for p in sorted(f.glob('*.png')):
  with Image.open(p) as x:
   assert x.size==(720,1280) and x.mode=='RGB'
   x.verify()
  assets.append({'file':str(p.relative_to(root)),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()})
 for a in beat:im.append(np.asarray(Image.open(root/a['preview'])))
 # test actual visual change in picture area (not simply different captions)
 motion=[float(np.mean(np.any(im[i][350:1000]!=im[i+1][350:1000],axis=2))) for i in range(2)]
 assert min(motion)>.002,(project,motion)
 pair=next(x for x in records if x['project']==project and x['role']=='reviewer')
 neg=np.asarray(Image.open(root/pair['negative']))
 delta=np.any(neg!=im[1],axis=2);x1,y1,x2,y2=pair['overlay_bounds']
 assert not delta[:y1].any() and not delta[y2+1:].any()
 assert not delta[:,:x1].any() and not delta[:,x2+1:].any()
 oc=float(delta.mean());assert oc>.12
 checks.append({'project':project,'duration_seconds':t['duration_seconds'],'motion_area_fraction_between_beats':motion,'defect_changed_frame_fraction':oc,'human_review':False})
assert len(assets)==32 and len({a['sha256'] for a in assets})==32
report={'status':'rendered original asset-backed example curriculum, not a trained model or approved creative benchmark','projects':8,'rendered_keyframes':24,'negative_pairs':8,'records':16,'width':720,'height':1280,'timeline_frame_rate_target':60,'video_rendered':False,'total_authored_seconds':sum(x['duration_seconds'] for x in checks),'checks':checks,'assets':assets,'approved_training_labels':0,'source_license':'Original code and geometry; no external media or music','quality_evaluation':'Not performed. Technical checks only.'}
(root/'verification.json').write_text(json.dumps(report,indent=2))
print(json.dumps({k:v for k,v in report.items() if k not in ('assets','checks')},indent=2))
