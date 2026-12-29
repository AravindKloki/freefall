"""Second-stage instruction adapter. No creative validation or acoustic training."""
import hashlib,json,random,time
from pathlib import Path
import torch
from transformers import AutoTokenizer,AutoModelForCausalLM
from peft import PeftModel
root=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
base=root/"model"
assert sha(base/"model.safetensors")=="5af571cbf074e6d21a03528d2330792e532ca608f24ac70a143f6b369968ab8c"
assert sha(root/"pilot/adapter/adapter_model.safetensors")=="bae092e185660de10e37024d4e07e90eb327bd7a858ce7d138f4b4963a63b900"
rows=[json.loads(x) for x in (root/"train-v2.jsonl").read_text().splitlines()]
assert len(rows)==72 and all(x["split"]=="train" and not x["production_eligible"] for x in rows)
assert len({x["id"] for x in rows})==72
torch.manual_seed(63);torch.set_num_threads(6);torch.set_num_interop_threads(1)
out=root/"stage2";out.mkdir(exist_ok=True)
state=out/"resume.pt";saved=torch.load(state,map_location="cpu",weights_only=True) if state.exists() else None
checkpoint=out/f"checkpoint-{saved['step']}" if saved else root/"pilot/adapter"
tok=AutoTokenizer.from_pretrained(base,local_files_only=True,trust_remote_code=False)
model=AutoModelForCausalLM.from_pretrained(base,local_files_only=True,trust_remote_code=False,dtype=torch.float32)
model.config.use_cache=False
model=PeftModel.from_pretrained(model,checkpoint,is_trainable=True)
# Keep PEFT save metadata lookup local, even for a portable prior adapter.
model.peft_config["default"].base_model_name_or_path=str(base)
def h():
 digest=hashlib.sha256()
 for n,p in model.named_parameters():
  if p.requires_grad:
   digest.update(n.encode());digest.update(p.detach().cpu().contiguous().numpy().tobytes())
 return digest.hexdigest()
initial="5f9169accf2cf9b9ca2a324ed93ee5bdcc55beabc9538800a1bdbf840491ba27"
assert h()==(saved["hash"] if saved else initial)
system="You are FRIDAY's experimental visual-first production planner. Read the original project brief. Respond with concise valid JSON only. Preserve the stated facts and narration. No invented measurements, unauthorized materials, or claims of human acceptance."
examples=[]
for r in rows:
 p=tok.apply_chat_template([{"role":"system","content":system},{"role":"user","content":json.dumps(r["input"],ensure_ascii=False,separators=(",",":"))}],tokenize=True,add_generation_prompt=True)
 a=tok.encode(json.dumps(r["output"],ensure_ascii=False,separators=(",",":")),add_special_tokens=False)+[tok.eos_token_id]
 assert len(p)+len(a)<=768,(r["id"],len(p)+len(a))
 examples.append((p+a,[-100]*len(p)+a))
pad=tok.pad_token_id if tok.pad_token_id is not None else tok.eos_token_id
def batch(items):
 width=max(len(x) for x,y in items)
 return {"input_ids":torch.tensor([x+[pad]*(width-len(x)) for x,y in items]),"labels":torch.tensor([y+[-100]*(width-len(x)) for x,y in items]),"attention_mask":torch.tensor([[1]*len(x)+[0]*(width-len(x)) for x,y in items])}
order=list(range(len(examples)));random.Random(63).shuffle(order)
optimizer=torch.optim.AdamW([p for p in model.parameters() if p.requires_grad],lr=1e-4,weight_decay=.01)
steps=0;history=[]
if saved:
 optimizer.load_state_dict(saved["optimizer"]);torch.set_rng_state(saved["rng"]);steps=saved["step"];history=saved["history"]
print(json.dumps({"loaded":True,"starting_step":steps,"target_steps":36,"trainable":sum(p.numel() for p in model.parameters() if p.requires_grad),"max_sequence":max(len(x) for x,y in examples),"restored_hash":h()}),flush=True)
model.train()
start=time.monotonic()
for i in range(steps*2,len(order),2):
 optimizer.zero_grad(set_to_none=True)
 loss=model(**batch([examples[j] for j in order[i:i+2]])).loss
 assert torch.isfinite(loss)
 loss.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),1.0);optimizer.step();steps+=1
 point={"step":steps,"loss":round(loss.item(),6),"mean":round((sum(x["loss"] for x in history)+loss.item())/steps,6),"elapsed_this_session":round(time.monotonic()-start,2)}
 history.append(point);print(json.dumps(point),flush=True)
 ck=out/f"checkpoint-{steps}";model.save_pretrained(ck,safe_serialization=True)
 tmp=out/"resume.tmp"
 torch.save({"step":steps,"hash":h(),"optimizer":optimizer.state_dict(),"rng":torch.get_rng_state(),"history":history},tmp);tmp.replace(state)
 (out/"progress.json").write_text(json.dumps({"step":steps,"history":history,"hash":h(),"file_sha256":sha(ck/"adapter_model.safetensors")},indent=2))
model.save_pretrained(out/"final",safe_serialization=True)
assert steps==36 and h()!=initial
report={"status":"second-stage experimental instruction fine-tuning complete; not evaluated or deployed","base":"HuggingFaceTB/SmolLM2-135M-Instruct","revision":"12fd25f77366fa6b3b4b768ec3050bf629380bac","prior_pilot_sha256":sha(root/"pilot/adapter/adapter_model.safetensors"),"train_sha256":sha(root/"train-v2.jsonl"),"before_hash":initial,"after_hash":h(),"final_sha256":sha(out/"final/adapter_model.safetensors"),"steps":steps,"examples":len(rows),"projects":12,"roles":sorted({r["role"] for r in rows}),"learning_rate":1e-4,"history":history,"evaluation_performed":False,"acoustic_training":False,"production_approved_examples":0}
(out/"training-report.json").write_text(json.dumps(report,indent=2))
print(json.dumps(report),flush=True)
