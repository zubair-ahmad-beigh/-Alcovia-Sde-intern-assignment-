import json,hashlib
from pathlib import Path
from fastapi.testclient import TestClient
from app.main import app, reset
c=TestClient(app)
def req(t,caller='ST001',role='teen',args=None):return c.post('/tools/'+t,json={'caller_id':caller,'role':role,'args':args or {}}).json()
def setup_function():c.post('/reset')
def test_list_roadmap_sessions_progress():
 assert req('list_students')['data']['students'][0]['student_id']=='ST001'
 assert req('get_roadmap',args={'student_id':'ST001'})['ok']
 x=req('list_sessions',args={'student_id':'ST001','status':'upcoming'});assert x['ok'] and all('internal_note' not in str(i) for i in x['data']['sessions'])
 assert req('get_progress',caller='P012',role='parent',args={'student_id':'ST012'})['ok']
def test_faq_action_tools():
 assert req('search_faqs',args={'query':'mentor session length'})['data']['results'][0]['faq_id']=='F004'
 assert req('escalate_to_coach','P009','parent',{'student_id':'ST009','reason':'help','summary':'Need help'})['ok']
 assert req('log_feedback',args={'student_id':'ST001','text':'feedback'})['ok']
def test_authorization_and_errors():
 assert req('get_roadmap',args={'student_id':'ST002'})['error']['code']=='forbidden'
 assert req('get_roadmap','NOPE','teen',{'student_id':'ST001'})['error']['code']=='forbidden'
 assert req('get_roadmap',args={'student_id':'NOPE'})['error']['code']=='not_found'
 assert req('list_sessions',args={'student_id':'ST001','status':'wrong'})['error']['code']=='invalid_request'
def test_reschedule_persistence_and_reset():
 r=req('reschedule_session','P014','parent',{'session_id':'S067','new_datetime':'2027-01-04T18:00:00+05:30'});assert r['ok']
 assert '2027-01-04' in str(req('list_sessions','ST014','teen',{'student_id':'ST014'}))
 assert Path('runtime/actions_log.jsonl').exists();c.post('/reset');assert '2026-12-26' in str(req('list_sessions','ST014','teen',{'student_id':'ST014'}))
def test_tools_reset_and_fixtures():
 assert len(c.get('/tools').json())==8
 hashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in Path('data').glob('*.json')};c.post('/reset');assert hashes=={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in Path('data').glob('*.json')}
import json, importlib, hashlib, shutil
from pathlib import Path
from fastapi.testclient import TestClient
import app.main as service
BASE=Path(__file__).resolve().parents[1]

def test_all_sample_calls_match_contract():
 c=TestClient(service.app)
 samples=json.loads((BASE/'data/sample_calls.json').read_text(encoding='utf8'))
 assert len(samples)==8
 for sample in samples:
  c.post('/reset')
  got=c.post('/tools/'+sample['tool'],json=sample['request']).json()
  expected=sample['response']
  assert got.get('ok')==expected.get('ok'),sample['tool']
  if sample['tool']=='search_faqs':
   assert got['data']['results'][0]['faq_id']==expected['data']['results'][0]['faq_id']
  elif sample['tool']=='reschedule_session':
   assert got['data']['session']==expected['data']['session']
  elif sample['tool'] in ('escalate_to_coach','log_feedback'):
   for k,v in expected['data'].items():
    assert {a:b for a,b in got['data'][k].items() if a!='task_id' and a!='feedback_id'}=={a:b for a,b in v.items() if a!='task_id' and a!='feedback_id'}
  else: assert got==expected,sample['tool']
 c.post('/reset')

def test_role_boundaries_and_private_notes():
 c=TestClient(service.app);c.post('/reset')
 cases=[('ST001','teen','ST002'),('P001','parent','ST002'),('C01','coach','ST003')]
 for who,role,sid in cases:
  assert c.post('/tools/get_roadmap',json={'caller_id':who,'role':role,'args':{'student_id':sid}}).json()['error']['code']=='forbidden'
 for who,role in [('P001','teen'),('ST001','parent'),('ST001','coach'),('unknown','teen')]:
  assert c.post('/tools/list_students',json={'caller_id':who,'role':role,'args':{}}).json()['ok'] is False
 resp=c.post('/tools/list_sessions',json={'caller_id':'P001','role':'parent','args':{'student_id':'ST001'}}).json()
 assert 'internal_note' not in json.dumps(resp)
 assert c.post('/tools/log_feedback',json={'caller_id':'P001','role':'parent','args':{'student_id':'ST002','text':'hack'}}).json()['error']['code']=='forbidden'

def test_reschedule_notice_month_limit_failures_and_log():
 c=TestClient(service.app);c.post('/reset');call=lambda d:c.post('/tools/reschedule_session',json={'caller_id':'P014','role':'parent','args':{'session_id':'S067','new_datetime':d}}).json()
 assert call('2027-01-04T18:00:00+05:30')['ok']
 assert call('2027-01-05T18:00:00+05:30')['ok']
 n=sum(1 for x in Path('runtime/actions_log.jsonl').read_text().splitlines() if 'reschedule_session' in x)
 assert call('2027-01-06T18:00:00+05:30')['error']['code']=='invalid_request'
 assert call('nonsense')['error']['code']=='invalid_request'
 assert call('2020-01-01T00:00:00+00:00')['error']['code']=='invalid_request'
 next(x for x in service.state['sessions'] if x['session_id']=='S067')['start']='2026-12-21T20:00:00+05:30'
 assert call('2026-12-21T21:00:00+05:30')['error']['code']=='invalid_request'
 assert c.post('/tools/reschedule_session',json={'caller_id':'P001','role':'parent','args':{'session_id':'S067','new_datetime':'2027-01-07T18:00:00+05:30'}}).json()['error']['code']=='forbidden'
 assert sum(1 for x in Path('runtime/actions_log.jsonl').read_text().splitlines() if 'reschedule_session' in x)==n==2

def test_persistence_reload_reset_repeatable():
 c=TestClient(service.app);c.post('/reset')
 r=c.post('/tools/reschedule_session',json={'caller_id':'P014','role':'parent','args':{'session_id':'S067','new_datetime':'2027-01-04T18:00:00+05:30'}}).json();assert r['ok']
 log=json.loads(Path('runtime/actions_log.jsonl').read_text().splitlines()[0]);assert log['session_id']=='S067'
 importlib.reload(service)
 c2=TestClient(service.app)
 out=c2.post('/tools/list_sessions',json={'caller_id':'ST014','role':'teen','args':{'student_id':'ST014'}}).json()
 assert '2027-01-04' in json.dumps(out)
 for _ in range(2):assert c2.post('/reset').json()['ok']
 orig=service.original
 restored=c2.post('/tools/list_sessions',json={'caller_id':'ST014','role':'teen','args':{'student_id':'ST014'}}).json()['data']['sessions']
 assert next(x for x in restored if x['session_id']=='S067')['start']=='2026-12-26T18:00:00+05:30'
 assert Path('runtime/actions_log.jsonl').read_text()==''




