from fastapi import FastAPI
from pydantic import BaseModel, ConfigDict
from pathlib import Path
from datetime import datetime,date,timedelta,timezone
from zoneinfo import ZoneInfo
import json,re,os,tempfile,threading
ROOT=Path(__file__).resolve().parent.parent; DATA=ROOT/'data'; RUNTIME=ROOT/'runtime'; RUNTIME.mkdir(exist_ok=True)
TZ=ZoneInfo('Asia/Kolkata'); LOCK=threading.RLock(); NAMES=('students','parents','coaches','roadmaps','sessions','progress_logs','faqs','meta')
def read(p):return json.loads(p.read_text(encoding='utf8'))
original={n:read(DATA/f'{n}.json') for n in NAMES}
def norm(v):return str(v or '').strip().upper()
def dt(v):
 try:
  x=datetime.fromisoformat(str(v).replace('Z','+00:00'));return x.replace(tzinfo=TZ) if x.tzinfo is None else x
 except:return None
state={**original}; actions=RUNTIME/'actions_log.jsonl'; sp=RUNTIME/'state.json'
if sp.exists():
 try:state['sessions']=read(sp)['sessions']
 except:pass
app=FastAPI(title='Alcovia Tool API')
def fail(c,m):return {'ok':False,'error':{'code':c,'message':m}}
def ident(cid,role):
 k={'teen':('students','student_id'),'parent':('parents','parent_id'),'coach':('coaches','coach_id')}.get(role)
 if not k:return None
 hits=[x for x in state[k[0]] if norm(x.get(k[1]))==norm(cid)];return hits[0] if len(hits)==1 else None
def student(sid):
 h=[x for x in state['students'] if norm(x.get('student_id'))==norm(sid)];return h[0] if len(h)==1 else None
def allowed(a,r,s):
 sid=norm(s.get('student_id'))
 if r=='teen':return norm(a['student_id'])==sid
 if r=='parent':return sid in {norm(x) for x in a.get('student_ids',[])} and norm(a['parent_id']) in {norm(x) for x in s.get('parent_ids',[])}
 return sid in map(norm,a.get('student_ids',[])) and norm(a.get('coach_id'))==norm(s.get('coach_id'))
def save():
 RUNTIME.mkdir(exist_ok=True);fd,tmp=tempfile.mkstemp(dir=RUNTIME)
 with os.fdopen(fd,'w',encoding='utf8') as f:json.dump({'sessions':state['sessions']},f);f.flush();os.fsync(f.fileno())
 os.replace(tmp,sp)
def log(x):
 with actions.open('a',encoding='utf8') as f:f.write(json.dumps(x)+'\n');f.flush();os.fsync(f.fileno())
def now():return dt(state['meta']['now'])
SC={'type':'object','properties':{'student_id':{'type':'string'}},'required':['student_id'],'additionalProperties':False}
TOOLS=[{'name':'list_students','description':'List only students linked to authenticated caller; optional name substring.','parameters':{'type':'object','properties':{'name':{'type':'string'}},'additionalProperties':False}}, {'name':'get_roadmap','description':'Get authorized student roadmap. forbidden means no access; not_found means no record.','parameters':SC}, {'name':'list_sessions','description':'List sessions; upcoming/past relative to meta.json. Returns family-safe summary only.','parameters':{**SC,'properties':{**SC['properties'],'status':{'type':'string','enum':['upcoming','past']} }}}, {'name':'get_progress','description':'Get authorized progress; from/to are inclusive YYYY-MM-DD.','parameters':{**SC,'properties':{**SC['properties'],'from':{'type':'string','format':'date'},'to':{'type':'string','format':'date'}}}}, {'name':'search_faqs','description':'Search supported FAQ answers; internal FAQs visible only to coaches.','parameters':{'type':'object','properties':{'query':{'type':'string'}},'required':['query']}}, {'name':'reschedule_session','description':'Move authorized session; enforce 24h notice and conservative limit 2/month due conflicting FAQs.','parameters':{'type':'object','properties':{'session_id':{'type':'string'},'new_datetime':{'type':'string','format':'date-time'}},'required':['session_id','new_datetime']}}, {'name':'escalate_to_coach','description':'Create internal task for authorized student assigned coach; no external notification.','parameters':{'type':'object','properties':{'student_id':{'type':'string'},'reason':{'type':'string'},'summary':{'type':'string'}},'required':['student_id','reason','summary']}}, {'name':'log_feedback','description':'Store feedback for authorized student; no external notification.','parameters':{'type':'object','properties':{'student_id':{'type':'string'},'text':{'type':'string'}},'required':['student_id','text']}}]
class Req(BaseModel):model_config=ConfigDict(extra='forbid');caller_id:str;role:str;args:dict
def run(t,q):
 g=q.args;a=ident(q.caller_id,q.role)
 if not a:return fail('forbidden','Caller identity or role is invalid.')
 if t=='search_faqs':
  text=str(g.get('query','')).strip().lower()
  if not text:return fail('invalid_request','query required')
  ws=set(re.findall(r'\w+',text)); hits=[]
  for f in state['faqs']:
   if f.get('audience')=='internal' and q.role!='coach':continue
   toks=set(re.findall(r'\w+',f['question']+' '+f['answer']));score=len(ws&toks)
   if score:hits.append((score,f))
  hits.sort(key=lambda x:-x[0]);return {'ok':True,'data':{'results':[{'faq_id':f['faq_id'],'question':f['question'],'answer':f['answer'],'updated_at':f.get('updated_at')} for _,f in hits[:5]]}}
 if t=='list_students':
  name=str(g.get('name','')).strip().casefold();return {'ok':True,'data':{'students':[{'student_id':s['student_id'],'name':' '.join(s['name'].split()),'grade':s.get('grade'),'coach_id':s.get('coach_id'),'status':s.get('status')} for s in state['students'] if allowed(a,q.role,s) and name in s['name'].strip().casefold()]}}
 if t=='reschedule_session':
  ss=next((x for x in state['sessions'] if norm(x['session_id'])==norm(g.get('session_id'))),None)
  if not ss:return fail('not_found','Session not found.')
  s=student(ss['student_id'])
 else:s=student(g.get('student_id'));ss=None
 if not s:return fail('not_found','Student not found.')
 if not allowed(a,q.role,s):return fail('forbidden','Access denied.')
 if t=='get_roadmap':
  r=next((x for x in state['roadmaps'] if norm(x['student_id'])==norm(s['student_id'])),None);return {'ok':True,'data':r} if r else fail('not_found','Roadmap unavailable.')
 if t=='list_sessions':
  st=g.get('status')
  if st not in (None,'upcoming','past'):return fail('invalid_request','Invalid status.')
  z=[]
  for x in state['sessions']:
   d=dt(x.get('start'))
   if norm(x['student_id'])!=norm(s['student_id']) or not d:continue
   up=d>=now()
   if st=='upcoming' and not up or st=='past' and up:continue
   z.append({'session_id':x['session_id'],'student_id':s['student_id'],'type':x.get('type'),'mentor_name':x.get('mentor_name'),'start':x['start'],'duration_min':x.get('duration_min'),'status':x.get('status'),'summary':x.get('summary_for_family') or None})
  z.sort(key=lambda x:dt(x['start']).astimezone(timezone.utc));return {'ok':True,'data':{'sessions':z}}
 if t=='get_progress':
  try:lo=date.fromisoformat(g['from']) if g.get('from') else None;hi=date.fromisoformat(g['to']) if g.get('to') else None
  except:return fail('invalid_request','Dates must be YYYY-MM-DD.')
  out=[]
  for x in state['progress_logs']:
   if norm(x['student_id'])!=norm(s['student_id']):continue
   try:d=date.fromisoformat(x['date']) if re.fullmatch(r'\d{4}-\d\d-\d\d',x['date']) else datetime.strptime(x['date'],'%d/%m/%Y').date()
   except:continue
   if lo and d<lo or hi and d>hi:continue
   out.append({'log_id':x['log_id'],'student_id':s['student_id'],'date':d.isoformat(),'text':x['text']})
  out.sort(key=lambda x:x['date']);return {'ok':True,'data':{'entries':out}}
 if t=='reschedule_session':
  nd=dt(g.get('new_datetime'));old=dt(ss.get('start'))
  if not nd:return fail('invalid_request','Invalid datetime.')
  if nd<=now() or old is None or old-now()<timedelta(hours=24):return fail('invalid_request','New time must be future and the original session must be at least 24 hours away.')
  if ss.get('status')!='scheduled':return fail('invalid_request','Only scheduled sessions can be rescheduled.')
  month=nd.strftime('%Y-%m'); count=0
  if actions.exists():
   for line in actions.read_text().splitlines():
    try:x=json.loads(line);count+=x.get('action')==t and norm(x.get('student_id'))==norm(s['student_id']) and x.get('new_datetime','').startswith(month)
    except:pass
  if count>=2:return fail('invalid_request','Monthly reschedule limit reached.')
  ss['start']=g['new_datetime'];save();log({'action':t,'student_id':s['student_id'],'session_id':ss['session_id'],'new_datetime':ss['start']})
  return {'ok':True,'data':{'session':{'session_id':ss['session_id'],'student_id':s['student_id'],'type':ss.get('type'),'mentor_name':ss.get('mentor_name'),'start':ss['start'],'duration_min':ss.get('duration_min'),'status':ss.get('status'),'summary':None}}}
 if t in ('escalate_to_coach','log_feedback'):
  field='summary' if t=='escalate_to_coach' else 'text';content=str(g.get(field,'')).strip()
  if not content:return fail('invalid_request','Content required.')
  if t=='escalate_to_coach':
   c=next((x for x in state['coaches'] if norm(x['coach_id'])==norm(s.get('coach_id'))),None)
   if not c:return fail('not_found','Coach unavailable.')
   identi='T-%04d'%(1+(sum(1 for l in actions.read_text().splitlines() if 'escalate_to_coach' in l) if actions.exists() else 0));data={'task':{'task_id':identi,'student_id':s['student_id'],'coach_id':c['coach_id'],'reason':g.get('reason')}}
  else:
   identi='FB-%04d'%(1+(sum(1 for l in actions.read_text().splitlines() if 'log_feedback' in l) if actions.exists() else 0));data={'feedback':{'feedback_id':identi,'student_id':s['student_id']}}
  log({'action':t,'caller_id':q.caller_id,'student_id':s['student_id'],'content':content});return {'ok':True,'data':data}
 return fail('not_found','Unknown tool.')
@app.get('/tools')
def get_tools():return TOOLS
@app.post('/tools/{tool}')
def call(tool:str,q:Req):return run(tool,q) if any(x['name']==tool for x in TOOLS) else fail('not_found','Unknown tool.')
@app.post('/reset')
def reset():
 global state
 with LOCK:
  state={k:json.loads(json.dumps(v)) for k,v in original.items()};sp.unlink(missing_ok=True);actions.write_text('',encoding='utf8')
 return {'ok':True,'data':{'reset':True}}




