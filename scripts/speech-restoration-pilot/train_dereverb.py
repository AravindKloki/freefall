"""FRIDAY experimental speech restoration; no voice cloning or TTS synthesis."""
import hashlib,io,json,random,subprocess,tarfile,zipfile,time
from pathlib import Path
import numpy as np
from scipy import signal
from sklearn.neural_network import MLPRegressor
from sklearn.preprocessing import StandardScaler
R=Path(__file__).parent
SR=16000; FFT=512; HOP=160; BANDS=32
def sha(b):return hashlib.sha256(b).hexdigest()
def decode(data):
 out=subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-i","pipe:0","-ac","1","-ar",str(SR),"-f","f32le","pipe:1"],input=data,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True,timeout=15)
 y=np.frombuffer(out.stdout,dtype="<f4").copy()
 if len(y)<SR or len(y)>SR*25:return None
 if not np.isfinite(y).all() or np.max(abs(y))<.01:return None
 y=y[:SR*5];y=y/(np.sqrt(np.mean(y*y))+1e-8)*.08
 if np.max(abs(y))>1:return None
 return y.astype(np.float32)
def pairs():
 rng=random.Random(64); samples=[]
 with tarfile.open(R/"english.tar.gz","r:gz") as t:
  members=[m for m in t.getmembers() if m.isfile() and m.name.endswith(".flac")]
  groups={}
  for m in members:groups.setdefault(m.name.split("/")[-1].split("-")[0],[]).append(m)
  ids=sorted(groups);rng.shuffle(ids);test=set(ids[:max(2,len(ids)//5)])
  for split,limit in [("train",84),("test",24)]:
   pool=[m for g,ms in groups.items() if (g in test)==(split=="test") for m in ms];rng.shuffle(pool);pool=sorted(pool[:limit*2],key=lambda m:m.offset)
   found=0
   for m in pool:
    b=t.extractfile(m).read();y=decode(b)
    if y is None:continue
    samples.append(("en",split,m.name,sha(b),y));found+=1
    if found>=limit:break
 entries=json.loads((R/"ta-speech/manifest.json").read_text())
 assert not ({x["speaker"] for x in entries if x["split"]=="train"} & {x["speaker"] for x in entries if x["split"]=="test"})
 for gender in ["male","female"]:
  for split,limit in [("train",42),("test",12)]:
   pool=[x for x in entries if x["gender"]==gender and x["split"]==split];rng.shuffle(pool);found=0
   for x in pool:
    b=(R/"ta-speech"/x["file"]).read_bytes();assert sha(b)==x["sha256"];y=decode(b)
    if y is None:continue
    samples.append(("ta",split,x["file"],sha(b),y));found+=1
    if found>=limit:break
   assert found>= (25 if split=="train" else 8),(gender,split,found)
 assert len({x[3] for x in samples})==len(samples)
 for lang in ["en","ta"]:
  assert sum(x[0]==lang and x[1]=="train" for x in samples)>=50
  assert sum(x[0]==lang and x[1]=="test" for x in samples)>=16
 return samples
def stft(y):
 return signal.stft(y,fs=SR,nperseg=FFT,noverlap=FFT-HOP,nfft=FFT,boundary="zeros",padded=True)[2]
# Frequency bins grouped into compact linear bands; full resolution phase retained.
groups=np.array_split(np.arange(FFT//2+1),BANDS)
def bands(z):
 power=np.abs(z)**2
 return np.stack([np.sqrt(np.mean(power[g],axis=0)+1e-10) for g in groups],axis=1)
def features(w):
 log=np.log(bands(w)+1e-5); ref=np.median(log,axis=0)
 norm=log-ref
 indices=np.arange(len(log))
 return np.concatenate([norm[np.clip(indices+d,0,len(log)-1)] for d in [-12,-6,-2,0,2,6,12]]+[log-np.mean(log,axis=1,keepdims=True)],axis=1).astype(np.float32)
def simulate(y,seed):
 rng=np.random.default_rng(seed);rt60=float(rng.uniform(.15,.65));length=int(SR*rt60);t=np.arange(length)/SR
 h=rng.standard_normal(length)*np.exp(-6.91*t/rt60);h[:int(.008*SR)]=0
 h*=float(rng.uniform(.3,.9))/(np.linalg.norm(h)+1e-8)
 h[0]=1
 for ms in [12,31,61]:h[int(SR*ms/1000)]+=rng.uniform(-.2,.2)
 return signal.fftconvolve(y,h,mode="full")[:len(y)].astype(np.float32)
def target(c,w):
 return np.clip(np.log((bands(c)+1e-5)/(bands(w)+1e-5)),-2.3,.45).astype(np.float32)
def infer(y,scaler,model,strength=1):
 w=stft(y); t=model.predict(scaler.transform(features(w)));t=np.clip(t,-2.3,.45)
 t=signal.medfilt(t,kernel_size=(3,1))*strength
 gain=np.ones(w.shape,np.float32)
 for i,g in enumerate(groups):gain[g]=np.exp(t[:,i])
 v=signal.istft(w*gain,fs=SR,nperseg=FFT,noverlap=FFT-HOP,nfft=FFT,boundary=True)[1][:len(y)]
 return v.astype(np.float32)
def sisdr(y,ref):
 y=y-y.mean();ref=ref-ref.mean();a=np.dot(y,ref)/(np.dot(ref,ref)+1e-10);tar=a*ref
 return float(10*np.log10((np.sum(tar*tar)+1e-10)/(np.sum((y-tar)**2)+1e-10)))
def main():
 t=time.time();samples=pairs();print("SPEECH",len(samples),flush=True)
 xs=[];ys=[];man=[]
 for i,(lang,split,name,digest,y) in enumerate(samples):
  man.append(dict(language=lang,split=split,source_id=name,sha256=digest,seconds=round(len(y)/SR,3)))
  if split!="train":continue
  c=stft(y)
  for s in [64000+i,65000+i]:
   w=stft(simulate(y,s));xs.append(features(w)[::2]);ys.append(target(c,w)[::2])
  # Identity examples penalize altering speech already free of added reverberation.
  xs.append(features(c)[::4]);ys.append(np.zeros((len(features(c)[::4]),BANDS),np.float32))
 X=np.concatenate(xs);Y=np.concatenate(ys);scaler=StandardScaler().fit(X);X=scaler.transform(X)
 model=MLPRegressor(hidden_layer_sizes=(96,64),activation="relu",solver="adam",learning_rate_init=.001,alpha=.0003,batch_size=128,max_iter=1,random_state=64)
 rng=np.random.default_rng(64);history=[]
 for e in range(14):
  idx=rng.permutation(len(X));model.partial_fit(X[idx],Y[idx]);history.append(float(model.loss_));print("epoch",e+1,"loss",model.loss_,flush=True)
 # Held-out source files and new synthetic RIR seeds. No creative video test or identity generation.
 evals=[]
 for i,(lang,split,name,digest,y) in enumerate(samples):
  if split!="test":continue
  w=simulate(y,99000+i);v=infer(w,scaler,model,.7);clean=infer(y,scaler,model,.7)
  evals.append(dict(language=lang,source_id=name,input_sisdr=sisdr(w,y),output_sisdr=sisdr(v,y),clean_identity_sisdr=sisdr(clean,y)))
 stats={}
 for lang in ["en","ta"]:
  a=[x for x in evals if x["language"]==lang]
  stats[lang]=dict(n=len(a),mean_improvement_db=float(np.mean([x["output_sisdr"]-x["input_sisdr"] for x in a])),mean_clean_identity_sisdr=float(np.mean([x["clean_identity_sisdr"] for x in a])),median_improvement_db=float(np.median([x["output_sisdr"]-x["input_sisdr"] for x in a])))
 # Keep model portable non-executable NPZ (no pickle), including attribution.
 out=R/"dereverb_model.npz";np.savez_compressed(out,scaler_mean=scaler.mean_,scaler_scale=scaler.scale_,**{f"W{i}":a for i,a in enumerate(model.coefs_)},**{f"b{i}":a for i,a in enumerate(model.intercepts_)})
 report=dict(status="experimental speech restoration, not TTS or voice cloning",sources={"en":"https://www.openslr.org/31/ CC BY 4.0; Mini LibriSpeech SLR31","ta":"https://openslr.org/65/ CC BY-SA 4.0; Google volunteers, He et al. 2020; mirror https://huggingface.co/datasets/ylacombe/google-tamil; pinned dataset server revision ebc2d745a2a2331b2c1458cce00dd0482eb82bbf"},archive_sha256={"english.tar.gz":sha((R/"english.tar.gz").read_bytes()),"tamil_manifest":sha((R/"ta-speech/manifest.json").read_bytes())},model_sha256=sha(out.read_bytes()),sample_rate=SR,training_frames=len(X),training_utterances=sum(x[1]=="train" for x in samples),test_utterances=sum(x[1]=="test" for x in samples),epochs=len(history),training_loss=history,metrics=stats,heldout=evals,identity_and_real_room_listening_verified=False,tamil_split="speaker-disjoint within male/female mirror configurations",english_split="speaker-disjoint",tanglish_verified=False,trained_acoustic_processing=True,trained_speech_synthesis=False,seconds=round(time.time()-t,2))
 (R/"report.json").write_text(json.dumps(report,indent=2));(R/"data-manifest.json").write_text(json.dumps(man,indent=2))
 print(json.dumps({k:v for k,v in report.items() if k!="heldout"}),flush=True)
if __name__=="__main__":main()
