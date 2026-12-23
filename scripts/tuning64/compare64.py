from pathlib import Path
from statistics import mean,median
import json,csv
root=Path('Workspace/Tuning64-20261223')
report=[]
for path in sorted(root.glob('*.json')):
    if not path.stem.startswith(('screen','long','desktop','check')):continue
    data=json.loads(path.read_text())
    if not data.get('done'):continue
    rows=data['rows'][1:]
    result={'trial':path.stem,**data['params']}
    for size in sorted(set(r['prompt'] for r in rows)):
        group=[r for r in rows if r['prompt']==size]
        result[f'{size}_decode']=round(mean(r['decode'] for r in group),2)
        result[f'{size}_ttft']=round(mean(r['ttft'] for r in group),3)
        result[f'{size}_overall']=round(mean(r['tps'] for r in group),2)
        result[f'{size}_median']=round(median(r['decode'] for r in group),2)
    result.update(min_free_GiB=min(r['free_end'] for r in rows),max_used_MiB=max(r['vram_end'] for r in rows),cache=sum(r['cached'] or 0 for r in rows),shortened=sum(r['tokens']!=r['limit'] for r in rows))
    report.append(result)
with (root/'comparison.csv').open('w',encoding='utf-8-sig',newline='') as out:
    w=csv.DictWriter(out,fieldnames=list(dict.fromkeys(k for r in report for k in r)))
    w.writeheader()
    w.writerows(report)
for r in report:print(' '.join(str(v) for k,v in r.items() if not k.endswith(('_overall','_median'))))
