"""Opt-in speech-only restoration for FRIDAY's experimental U64 model.

Not a TTS generator; only processes an approved local speech recording.
Weights are plain numerical arrays, never pickled or executed.
"""
import argparse,hashlib,json
from pathlib import Path
import numpy as np
from scipy import signal
from scipy.io import wavfile
SR=16000;FFT=512;HOP=160;BANDS=32
GROUPS=np.array_split(np.arange(FFT//2+1),BANDS)
def load_model(path):
 with np.load(path,allow_pickle=False) as f:
  required={"scaler_mean","scaler_scale","W0","W1","W2","b0","b1","b2"}
  if set(f.files)!=required:raise ValueError("Unexpected model keys")
  sizes={"scaler_mean":(256,),"scaler_scale":(256,),"W0":(256,96),"W1":(96,64),"W2":(64,32),"b0":(96,),"b1":(64,),"b2":(32,)}
  data={k:f[k] for k in required}
  if any(v.shape!=sizes[k] or not np.isfinite(v).all() for k,v in data.items()) or np.any(data["scaler_scale"]<=0):raise ValueError("Invalid model arrays")
  return data
def restore(y,model,strength=.7):
 if y.ndim!=1 or len(y)<FFT or len(y)>SR*120 or not np.isfinite(y).all() or np.max(np.abs(y))>1.01:raise ValueError("Expected bounded mono speech, 32 ms to 120 seconds")
 if not 0<=strength<=.7:raise ValueError("Strength must be within experimentally checked cap [0,0.7]")
 if strength==0:return y.copy()
 w=signal.stft(y,fs=SR,nperseg=FFT,noverlap=FFT-HOP,nfft=FFT,boundary="zeros",padded=True)[2]
 power=np.abs(w)**2;band=np.stack([np.sqrt(np.mean(power[g],axis=0)+1e-10) for g in GROUPS],axis=1)
 log=np.log(band+1e-5);norm=log-np.median(log,axis=0);idx=np.arange(len(log))
 a=np.concatenate([norm[np.clip(idx+d,0,len(log)-1)] for d in [-12,-6,-2,0,2,6,12]]+[log-np.mean(log,axis=1,keepdims=True)],axis=1).astype(np.float32)
 a=(a-model["scaler_mean"])/model["scaler_scale"]
 for i in range(3):
  a=a@model[f"W{i}"]+model[f"b{i}"]
  if i<2:a=np.maximum(a,0)
 mask=signal.medfilt(np.clip(a,-2.3,.45),kernel_size=(3,1))*strength
 gain=np.ones(w.shape,np.float32)
 for i,g in enumerate(GROUPS):gain[g]=np.exp(mask[:,i])
 out=signal.istft(w*gain,fs=SR,nperseg=FFT,noverlap=FFT-HOP,nfft=FFT,boundary=True)[1][:len(y)]
 peak=max(1,float(np.max(abs(out))));return (out/peak).astype(np.float32)
def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument("--model",required=True,type=Path);p.add_argument("--receipt",required=True,type=Path)
 p.add_argument("--input",required=True,type=Path);p.add_argument("--output",required=True,type=Path)
 p.add_argument("--strength",type=float,default=.7)
 p.add_argument("--confirm-speech-only",action="store_true",required=True)
 args=p.parse_args()
 if args.output.exists() or args.input.resolve()==args.output.resolve():raise ValueError("Choose a new output WAV; originals are preserved")
 if args.model.stat().st_size>2_000_000:raise ValueError("Model is too large")
 receipt=json.loads(args.receipt.read_text())
 if hashlib.sha256(args.model.read_bytes()).hexdigest()!=receipt["model_sha256"]:raise ValueError("Model hash mismatch")
 rate,y=wavfile.read(args.input)
 if rate!=SR or y.ndim!=1 or y.dtype!=np.int16:raise ValueError("Pilot expects mono 16 kHz PCM16 WAV; it does not silently downsample")
 out=restore(y.astype(np.float32)/32768,load_model(args.model),args.strength)
 wavfile.write(args.output,np.clip(np.round(out*32767),-32768,32767).astype(np.int16))
 print(json.dumps({"output":str(args.output),"sample_rate":rate,"samples":len(out),"experimental":True,"original_preserved":True}))
if __name__=="__main__":main()
