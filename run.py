"""Select a permitted relational view and project GH Archive records before feature synthesis."""
from pathlib import Path
import argparse,json
# Features required, AP and ROC AUC. Data from the published NestedRel ablation.
views={'events':(set(),.7766,.8766),'structure':({'children'},.7820,.8798),
       'nested':({'children','child_text'},.7873,.8828),
       'scalar':({'parent_text'},.7819,.8810),
       'all':({'children','child_text','parent_text'},.7843,.8816)}
def select(allowed,metric):
    return max((k for k,v in views.items() if v[0]<=allowed),key=lambda k:views[k][metric])

def project(row,view):
    flags=views[view][0]
    payload=row.get('payload') or {}
    result={k:row[k] for k in ['id','type','created_at']}
    result['repo_id']=row['repo']['id']
    result['actor_id']=row['actor']['id']
    if 'parent_text' in flags:
        result['title_length']=len((payload.get('issue') or {}).get('title') or '')
    if 'children' in flags:
        result['commits']=[dict(event_id=row['id'],ordinal=i,created_at=row['created_at'],
            **({'length':len(c.get('message') or '')} if 'child_text' in flags else {}))
            for i,c in enumerate(payload.get('commits') or [])]
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--allow',nargs='*',choices=['children','child_text','parent_text'],default=['children'])
    p.add_argument('--metric',choices=['ap','auc'],default='ap')
    p.add_argument('--input',type=Path,default=Path(__file__).with_name('event.jsonl'))
    p.add_argument('--nested',type=Path,help='TabPFN-Rel evaluation JSON for the reference task')
    a=p.parse_args()
    if a.nested:
        r,=[x for x in json.loads(a.nested.read_text()) if x['model'].startswith('tabpfn-rel-')]
        if r['test_rows']!=2223 or round(r['positive_rate'],4)!=.2479:
            p.error('Expected the 05:00 UTC reference split')
        views['nested']=(views['nested'][0],r['average_precision'],r['roc_auc'])
    view=select(set(a.allow),1 if a.metric=='ap' else 2)
    print(view,'reference AP and ROC AUC',views[view][1:])
    for row in a.input.open():print(json.dumps(project(json.loads(row),view)))
