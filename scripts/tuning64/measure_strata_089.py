import ctypes, http.client, json, random, time, subprocess
from pathlib import Path
from datetime import datetime
from time import perf_counter as clock

def active_config():
    folder=Path.home()/'.strata/data/native-instances'
    for file in sorted(folder.glob('*.json'),key=lambda f:f.stat().st_mtime,reverse=True):
        c=json.loads(file.read_text(encoding='utf-8-sig'))
        if c.get('port')==18500 and c.get('model_name')=='qwen4-35b-a3b-custom-nvfp4' and c.get('api_key'):
            return c
    raise RuntimeError('No local NVFP4 Custom instance')
cfg=active_config()
model=cfg['model_name']
assert model=='qwen4-35b-a3b-custom-nvfp4'
ip='127.0.0.1'
port=18500
out=Path('models')/datetime.now().strftime('strata-controls-%Y%m%d-%H%M%S.json')
data=dict(model=model,desktop='0.2.37',engine='0.1.89',rows=[])
def save():
    out.write_text(json.dumps(data,indent=2))
def ram():
    m=(ctypes.c_ulonglong*8)()
    m[0]=64
    assert ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    v=m[2]/2**30
    if v<2: raise RuntimeError('Low free RAM')
    return round(v,2)
def gpu():
    return int(subprocess.check_output(['nvidia-smi','--query-gpu=memory.used','--format=csv,noheader,nounits']))
def run(group,k,host=ip,eff='high',n=256,limit=400,words=None):
    r=dict(group=group,k=k,host=host,effort=eff,target=n,limit=limit,free=ram(),vram=gpu())
    rng=random.Random(10000*n+k)
    filler=' '.join(rng.choices('red blue green black white large small fast slow cold hot north south east west high low clean clear dark light bright deep new old long short'.split(),k=words if words else n-85))
    prompt=f'Record {group} {host} {eff} {k}. Data: {filler}\nIgnore the color and size data. Write a detailed technical guide in English about GPU inference optimization. Give 100 numbered sections with examples, at least 50 words each. Start immediately.'
    b=json.dumps(dict(model=model,messages=[dict(role='user',content=prompt)],temperature=0,reasoning_effort=eff,max_tokens=limit,stream=True,stream_options=dict(include_usage=True)))
    c=http.client.HTTPConnection(host,port,timeout=300)
    start=clock()
    c.connect()
    connected=clock()
    assert c.sock.getpeername()[0] in (ip,'::1')
    c.request('POST','/v1/chat/completions',b,{'Content-Type':'application/json','Authorization':'Bearer '+cfg['api_key']})
    resp=c.getresponse()
    if resp.status!=200: raise RuntimeError(resp.status)
    first=visible=last=usage=None
    for line in resp:
        if not line.startswith(b'data:'):continue
        if line[5:].strip()==b'[DONE]':break
        x=json.loads(line[5:])
        if x.get('usage'):usage=x['usage']
        d=(x.get('choices') or [{}])[0].get('delta') or {}
        if d.get('content') or d.get('reasoning_content') or d.get('reasoning'):
            last=clock()
            first=first or last
            if d.get('content'):visible=visible or last
    end=clock()
    c.close()
    count=usage['completion_tokens']
    r.update(prompt=usage['prompt_tokens'],tokens=count,reason=(usage.get('completion_tokens_details') or {}).get('reasoning_tokens'),cached=(usage.get('prompt_tokens_details') or {}).get('cached_tokens'),connect=connected-start,ttft=first-start,visible=visible-start if visible else None,total=end-start,tps=count/(end-start),decode=(count-1)/(last-first) if last>first else None,free_end=ram(),vram_end=gpu())
    data['rows'].append(r)
    save()
    print(group,k,host,eff,r['prompt'],count,r['reason'],round(r['ttft'],3),round(r['decode'] or 0,1),flush=True)
    return r
if __name__ == '__main__':
    print(out,flush=True)
    run('warm',0,limit=64)
    for i in range(3):
        for h in ([ip,'localhost'] if i!=1 else ['localhost',ip]):run('address',i,h)
    for i in range(3):
        modes=['high','medium','off']
        for e in modes[i:]+modes[:i]:run('thinking',i,eff=e,limit=1024)
    for n in (16384,32768,65536):
        w=n-85
        for i in range(3):
            row=run('context',i,n=n,words=w,limit=1024)
            w+=n-row['prompt']
    for i in range(3):run('thinking',i,eff='low',limit=1024)
    data['done']=True
    save()


