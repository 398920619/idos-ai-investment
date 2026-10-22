import sys,json
from pathlib import Path
root=Path(__file__).resolve().parents[1];sys.path[:0]=[str(root),str(root/'backend')]
import company_research as research,local_store as store,ai_client
from unittest.mock import patch
previous=next(r['payload'] for r in store.records('report') if r['payload'].get('collection',{}).get('documents') and r['payload'].get('research_pack_id'))
original=ai_client.structured_chat
diagnostics=[]
def traced(system,user,validator):
    def check(text):
        result=validator(text)
        try:
            parsed=json.loads(text)
            diagnostics.append({'keys':list(parsed) if isinstance(parsed,dict) else type(parsed).__name__,'rows':[{k:v for k,v in row.items() if k in ('section','evidence_ids')} for row in parsed.get('claims',[]) if isinstance(row,dict)] if isinstance(parsed,dict) else [],'accepted':result is not None})
        except ValueError:diagnostics.append({'json':'invalid'})
        return result
    return original(system,user,check)
with patch.object(research,'collect',return_value=previous['collection']),patch.object(ai_client,'structured_chat',side_effect=traced):
    result=research.company_report({'pack_id':previous['research_pack_id'],'use_ai':True})
output={'ai':result['ai'],'claims':sum(len(s['evidence']) for s in result['sections']),'diagnostics':diagnostics,'report_id':result['record_id']}
(root/'upgrade/cache/report-acceptance.json').write_text(json.dumps(output,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(output,ensure_ascii=True))
