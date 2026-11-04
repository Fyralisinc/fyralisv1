from pathlib import Path
import json,re
root=Path.cwd();stage=root.parent/'fyralis-rook-demo-stage'
roots=[stage/'artifacts/evaluation/rook-downstream-v1/live-0dbec93b9e9c',stage/'artifacts/evaluation/rook-remaining-160-v1/run',root/'artifacts/evaluation/rook-main-resume167-v1/run',root/'artifacts/evaluation/rook-state-first-resume183-v1/run',root/'artifacts/evaluation/rook-grammar-resume188-v1/run',root/'artifacts/evaluation/rook-related-resume221-v1/run']
questions={x['question_id']:x for x in map(json.loads,Path('benchmarks/rook_company_two_month_v1/evaluator/questions.jsonl').read_text().splitlines())}
answers={}
for run in roots:
 for p in sorted(run.glob('operation-*.json')):
  d=json.loads(p.read_text());op=d['operation']
  if op['kind']=='question':
   qid=op['question']['question_id'];a=d['result']['answer'];answers[qid]=dict(question_id=qid,question=op['question'],answer=a,replay_call_free=d['result'].get('replay_call_free'),receipt=str(p),expectation=questions.get(qid))
out=Path('artifacts/evaluation/rook-full-semantic-review-v1')
(out/'answers.json').write_text(json.dumps(answers,indent=2))
lines=[]
for qid,d in sorted(answers.items()):
 e=d['expectation'] or {};a=d['answer'];body='\n'.join(x['text'] for x in a.get('segments',[])) or a.get('rendered_text','')
 lines.extend([qid+' '+d['question']['question'],'ANSWER: '+body,'EXPECT: '+ '; '.join(e.get('required_distinctions',[])),'AVOID: '+ '; '.join(e.get('forbidden_overclaims',[])),''])
(out/'answers.txt').write_text('\n'.join(lines))
print('available',len(answers),'expected',len(questions),'searches',sum(d['answer'].get('searches',0) for d in answers.values()),'replay_free',sum(bool(d['replay_call_free']) for d in answers.values()))
