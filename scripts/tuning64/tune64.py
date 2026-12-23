import json, time, secrets, subprocess, http.client, sys, os, statistics, re, copy
from pathlib import Path
import measure_strata_089 as b
app=Path(os.environ['LOCALAPPDATA'])/'Strata'
ctl=app/'components/control/0.1.89'
exe=app/'components/shapes/q4_lite/engine/0.1.89-windows-x86_64-cuda-cuda13/strata.exe'
root=Path('Workspace/Tuning64-20261223').resolve()
root.mkdir(exist_ok=True)
orig=copy.deepcopy(b.cfg)
assert orig['drafting']=='dflash2' and orig['effort']=='high'
install=app/'install'/('strata-'+b.model+'.json')
backup=root/'before.json'
if not backup.exists():
    saved=json.loads(install.read_text(encoding='utf-8-sig'))
    assert not saved.get('api_key') and not saved.get('mcp_servers')
    backup.write_bytes(install.read_bytes())
profiles={'A':('direct','auto',8192),'B':('ram','auto',8192),'C':('direct','16384',8192),'D':('ram','16384',8192),'E':('ram','auto',16384),'F':('ram','auto',32768),'G':('direct','auto',16384),'H':('direct','auto',32768)}
def control(port,key,action):
    c=http.client.HTTPConnection(b.ip,port,timeout=240)
    c.request('POST','/v1/'+action,'{}',{'Authorization':'Bearer '+key,'Content-Type':'application/json'})
    r=c.getresponse()
    if r.status!=200:raise RuntimeError((action,r.status))
    print(port,action,json.load(r).get('status'),flush=True)
    c.close()
def flags(name):
    return dict(zip(['--ple-io','--prefill','--kv-resident'],map(str,profiles[name])))
def test(name,stage,cfg):
    b.port=cfg['port'];b.cfg=cfg
    b.out=root/(stage+name+'.json')
    b.data=dict(model=b.model,profile=name,params=flags(name),stage=stage,rows=[])
    print('TEST',name,stage,flags(name),flush=True)
    def run(*a,**kw):
        if b.ram()<5:raise MemoryError('free RAM under 5 GiB')
        r=b.run(*a,**kw)
        if r['tokens']<1 or not r['decode']:raise RuntimeError('invalid generation')
    run('warm',0,limit=64)
    if stage in ('screen','desktop'):
        for i in range(3):run('address',i,limit=512)
        for i in range(2):run('context',i,n=6440,words=6360,limit=128)
        run('context',0,n=16384,words=16303,limit=768)
    else:
        for i in range(3):run('thinking',i,n=256,limit=1024)
        for n in (65536,129920):run('context',0,n=n,words=n-81,limit=1024)
    b.data['done']=True
    b.save()
def temporary(name,stage):
    cfg=copy.deepcopy(orig)
    args=cfg['args']
    for f,v in flags(name).items():args[args.index(f)+1]=v
    log=root/(stage+name+'.log')
    pos=log.stat().st_size if log.exists() else 0
    cfg.update(exe=str(exe),port=18600,log=str(log),api_key=secrets.token_hex(32),mcp=False,mcp_servers={})
    file=root/'temporary-server.json'
    assert not file.exists()
    for _ in range(30):
        if b.gpu()<3200:break
        time.sleep(1)
    else:raise RuntimeError('GPU still in use')
    assert b.ram()>=42
    p=None
    print('Starting',name,b.ram(),flush=True)
    try:
        file.write_text(json.dumps(cfg))
        with (root/(stage+name+'.txt')).open('wb') as out:
            p=subprocess.Popen([str(ctl/'python/python.exe'),'-m','serve.server','--engine','strata','--config',str(file),'--host',b.ip,'--port','18600'],cwd=ctl,stdout=out,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
            for _ in range(100):
                if p.poll()!=None:raise RuntimeError('server exited')
                time.sleep(2)
                if b.ram()<5:raise MemoryError('RAM pressure')
                try:
                    c=http.client.HTTPConnection(b.ip,18600,timeout=3)
                    c.request('GET','/health')
                    if c.getresponse().status==200:break
                except OSError:pass
                finally:c.close()
            else:raise RuntimeError('startup timeout')
            control(18600,cfg['api_key'],'load')
            lines=log.read_bytes()[pos:].decode(errors='replace')
            assert 'DFlash2 drafter on' in lines and 'no MTP layer is loaded' in lines
            cmd=next(x for x in lines.splitlines() if 'engine started:' in x)
            assert all(f+' '+v+' ' in cmd+' ' for f,v in flags(name).items()),'wrong settings'
            test(name,stage,cfg)
    finally:
        if p and p.poll()==None:
            try:control(18600,cfg['api_key'],'unload')
            except Exception:pass
            if p.poll()==None:subprocess.run(['taskkill.exe','/PID',str(p.pid),'/T','/F'],stdout=subprocess.DEVNULL)
        file.unlink(missing_ok=True)
        time.sleep(2)
if __name__=='__main__':
    stage,names=sys.argv[1:3]
    if stage=='desktop':test(names,stage,orig);sys.exit()
    if stage=='screen' and names.startswith('A'):
        test('A',stage,orig)
        names=names[1:]
    control(18500,orig['api_key'],'unload')
    try:
        for name in names:
            try: temporary(name,stage)
            except (AssertionError,RuntimeError) as e:
                print('FAILED',name,e,flush=True)
                if not (root/(stage+name+'.log')).exists():raise
    finally:control(18500,orig['api_key'],'load')
