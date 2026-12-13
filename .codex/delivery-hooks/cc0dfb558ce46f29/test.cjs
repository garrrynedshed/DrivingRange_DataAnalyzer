'use strict';
// No calls to Codex or Claude. Each case gets fresh synthetic app records.
const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const {handle,apps}=require('./hook.cjs');
const {validReview}=require('./policy.cjs');
const now=Date.now(), ago=ms=>new Date(now-ms).toISOString();
const assignment=(owner='Programmer',id='r8-first',file='one.txt')=>({
 id,owner,status:'assigned',evidence:'handoff confirmed',title:'Complete checks',
 handoff:{owner,brief:'brief.md',files:[file],requirement:'R8',cleared:true}
});
function fixture(t,index=0){
 const temp=fs.mkdtempSync(path.join(os.tmpdir(),'HubHook-'));
 t.after(()=>fs.rmSync(temp,{recursive:true,force:true}));
 const roots=apps.map((c,i)=>({...c,root:path.join(temp,'app'+i),project:path.join(temp,'app'+(i||1),'project')}));
 const config=roots[index], root=config.root;
 const opt={roots,state:path.join(temp,'state'),now};
 function write(file,value,age=7200000) {
   const full=path.resolve(root,file);
   fs.mkdirSync(path.dirname(full),{recursive:true});
   fs.writeFileSync(full,typeof value==='string'?value:JSON.stringify(value));
   fs.utimesSync(full,new Date(now-age),new Date(now-age));
 }
 const tasks=[assignment()];
 const agents=[];
 const decisions=[];
 const ideas=[];
 const workers=['programmer','programmer-two','designer','student','erlang','peirce'];
 for(const role of [...workers,'project-manager']){
   write('.codex/agents/'+role+'.toml','name = "'+role+'"');
   agents.push({id:'old-'+role,role,provider:'codex',workspace:root,active:false,state:'finished',time:ago(7200000)});
 }
 agents.push({id:'pm',role:'Project Manager',provider:'codex',workspace:root,active:true,time:ago(100)});
 const snapshot={updated:ago(1000),agents};
 const log=text=>write(path.join(config.project,'log.md'),text);
 const gate=(score=70,blocker='none')=>write(path.join(config.project,'requirements.md'),
  '| ID | Requirement | Blocker | Score |\n| R8 | Delivery | '+blocker+' | '+score+' |\n| R6 | no | none | 90 |\n| R16 | no | none | 90 |');
 write('AGENTS.md','app rules');
 write('brief.md','R8 R6 R16 Programmer Programmer Two Designer Student Erlang Peirce');
 write('one.txt','one'); write('two.txt','two'); write('three.txt','three');
 fs.mkdirSync(path.join(root,'board/ideas'),{recursive:true});
 log('## Decisions\nReady');gate();
 function idea(id,team=[],title='Other work'){
   ideas.push({id,title,poster:{workspace:root},updated:ago(2000),status:'posted',
     contributors:team.map(role=>({role}))});
 }
 const save=()=>{
   write('dashboard/tasks.json',{tasks});
   write('board/pm-record.json',{decisions});
   for(const i of ideas)write('board/ideas/'+i.id+'.json',i);
   write(path.join(roots[0].root,'office-state.js'),'window.officeSnapshot = '+JSON.stringify(snapshot)+';');
 };
 save();
 function event(role='project-manager',extra={}){
   const input={session_id:'pm',cwd:root,hook_event_name:'SubagentStart',agent_type:role,agent_id:'new-'+role,turn_id:'turn1',...extra};
   const out=handle(input,opt);
   if(!out.hookSpecificOutput){assert.deepEqual(out,{});return ''}
   assert.deepEqual(Object.keys(out),['hookSpecificOutput']);
   assert.equal(out.hookSpecificOutput.hookEventName,input.hook_event_name);
   assert.deepEqual(Object.keys(out.hookSpecificOutput).sort(),['additionalContext','hookEventName']);
   return out.hookSpecificOutput.additionalContext;
 }
 const start=(source='startup',session_id='pm')=>event(undefined,{hook_event_name:'SessionStart',source,session_id});
 const stop=(turn_id='turn1',extra={})=>event('programmer',{hook_event_name:'SubagentStop',turn_id,...extra});
 const submit=(session_id='pm')=>event(undefined,{hook_event_name:'UserPromptSubmit',session_id});
 return {tasks,agents,decisions,ideas,snapshot,opt,config,root,workers,write,log,gate,idea,save,event,start,stop,submit};
}
for(const [i,c] of apps.entries())test(c.app+' routed locally; explicit verified PM and worker',t=>{
 const f=fixture(t,i);
 const msg=f.start();
 assert.ok(msg.startsWith(c.app));
 assert.match(msg,/Next handoff to verify: r8-first with programmer/);
 assert.match(msg,/checkpoint.*app.*task ID.*evidence path.*customer action/);
 const worker=f.event('programmer');
 assert.match(worker,/assignment r8-first/);
 assert.doesNotMatch(worker,/idle programmer|PM delivery|visual concepts/);
 assert.equal(f.event('designer'),'');
});
test('root has no assumed PM privileges; exact workspace and role only',t=>{
 const f=fixture(t);
 assert.doesNotMatch(f.start('startup','unseen'),/Next handoff|idle programmers/);
 assert.equal(f.event('other'),'');
 assert.equal(f.event('programmer',{cwd:path.join(f.root,'src')}),'');
 assert.equal(f.event('programmer',{agent_id:'old-designer'}),'');
 f.agents.push({...f.agents[0],id:'new-programmer',workspace:f.opt.roots[1].root}); f.save();
 assert.equal(f.event('programmer'),'');
});
test('startup, resume, per-role dedup, changed evidence and expiration',t=>{
 const f=fixture(t);
 assert.ok(f.start('resume'));
 assert.equal(f.start(),'');
 assert.ok(f.event('programmer'));
 assert.equal(f.event('programmer',{agent_id:'other'}),'');
 f.tasks[0].evidence='independent verification';f.save();
 assert.ok(f.start()); assert.ok(f.event('programmer'));
 f.opt.now+=3600001; f.snapshot.updated=new Date(f.opt.now).toISOString();f.save();
 assert.ok(f.event('programmer'));
});
test('no Stop, approval, fork, compact or unrelated prompt handling',t=>{
 const f=fixture(t);
 for(const source of ['clear','fork','compact','other'])assert.equal(f.start(source),'');
 for(const hook_event_name of ['Stop','PreToolUse','PermissionRequest','SessionEnd','UserPromptSubmit'])
   assert.equal(f.event('programmer',{hook_event_name}),'');
});
test('nonblocking completion batches once for the correct parent only',t=>{
 const f=fixture(t);
 f.start();
 assert.equal(f.stop(),'');assert.equal(f.stop('second'),'');
 assert.equal(f.submit('other-session'),'');
 assert.match(f.submit(),/Handoff recheck.*PM delivery/);
 assert.equal(f.submit(),'');assert.equal(f.stop(),'');assert.equal(f.submit(),'');
 f.stop('third',{stop_hook_active:true});assert.equal(f.submit(),'');
 f.stop('fourth');assert.match(f.start('resume'),/Handoff recheck/);assert.equal(f.submit(),'');
});
test('delivery unblocking before active work; old review does not monopolize free team',t=>{
 const f=fixture(t);
 f.tasks[0].status='in progress';
 const next=assignment('Designer','r8-check','two.txt'); next.handoff.unblocks=['r8-first'];
 f.tasks.push(next,{id:'review-old',owner:'Student',status:'review',evidence:'verify'},
    {id:'r8-hold',owner:'Peirce',status:'assigned',evidence:'paused'});
 next.handoff.exclusive=true;
 f.save();
 const msg=f.event();
 assert.match(msg,/Next handoff to verify: r8-check with designer.*review-old.*erlang and programmer-two/);
 assert.match(msg,/Multiple idle programmers/);assert.doesNotMatch(msg,/peirce|student/);
 assert.match(f.event('designer'),/assignment r8-check/);
 assert.equal(f.event('peirce'),'');
});
test('known file conflict vetoes even a declared exclusive scope',t=>{
 const f=fixture(t); f.tasks[0].handoff.exclusive=true;
 f.tasks.push(assignment('Designer','r8-other','one.txt'));f.save();
 assert.equal(f.event('programmer'),'');assert.match(f.event(),/file ownership/);
});
test('unknown scopes need a PM exclusivity check',t=>{
 const f=fixture(t);f.tasks.push({owner:'Student',id:'r8-wait',status:'assigned'});f.save();
 assert.equal(f.event('programmer'),'');
 f.tasks[0].handoff.exclusive=true;f.save();assert.ok(f.event('programmer'));
});
test('v5-b-integration example links a non-R ID to R8',t=>{
 const f=fixture(t,1);f.tasks[0].id='v5-b-integration';f.save();
 assert.match(f.event('programmer'),/v5-b-integration/);
});
for(const req of ['R6','R16'])test('SimulationDev '+req+' stays paused even if scored and cleared',t=>{
 const f=fixture(t,1);f.tasks[0].handoff.requirement=req;f.save();
 assert.equal(f.event('programmer'),'');assert.match(f.event(),/customer pause/);
});
for(const status of ['pending','review','complete','deferred','declined','paused','blocked'])
 test(status+' never resumes',t=>{const f=fixture(t);f.tasks[0].status=status;f.save();assert.equal(f.event('programmer'),'')});
for(const evidence of ['paused','declined','deferred','waiting for customer','on hold','open question','blocked'])
 test('active row held by evidence: '+evidence,t=>{const f=fixture(t);f.tasks[0].evidence=evidence;f.save();assert.equal(f.event('programmer'),'')});
test('open question is not erased by a past release',t=>{
 const f=fixture(t);f.log('## Open questions for the customer\n1. R8: pending choice\n## Decisions\nCustomer resumed R8');
 assert.equal(f.event('programmer'),'');
});
test('historical hold requires customer resumption and stays subject to current clearance',t=>{
 const f=fixture(t);f.log('R8 paused\nR8 code finished');assert.equal(f.event('programmer'),'');
 f.log('R8 paused\nCustomer resumed R8');assert.ok(f.event('programmer'));
 f.log('Customer resumed R8\nR8 deferred');assert.equal(f.event('programmer'),'');
});
for(const [score,blocker] of [[69,'none'],['?','none'],[90,'pending test'],[101,'none']])
 test('gate withheld '+score+' '+blocker,t=>{const f=fixture(t);f.gate(score,blocker);assert.equal(f.event('programmer'),'')});
for(const patch of [{cleared:false},{brief:'missing.md'},{owner:'Designer'},{files:[]},{files:['../escape']},{dependsOn:['unknown']},{files:['missing']},{requirement:'R81'}])
 test('withhold uncertain metadata '+JSON.stringify(patch),t=>{
   const f=fixture(t);Object.assign(f.tasks[0].handoff,patch);f.save();assert.equal(f.event('programmer'),'');
 });
for(const patch of [{active:true,time:ago(150000)},{state:'working'},{request:{kind:'question'}},{time:null}])
 test('withhold unknown or busy '+JSON.stringify(patch),t=>{
   const f=fixture(t);Object.assign(f.agents[0],patch);f.save();assert.equal(f.event('programmer'),'');
 });
test('other active session including Claude protects owner',t=>{
 const f=fixture(t);f.agents.push({...f.agents[0],provider:'claude',active:true});f.save();assert.equal(f.event('programmer'),'');
});
test('file activity boundary one hour',t=>{
 const f=fixture(t);f.write('one.txt','working',3599000);assert.equal(f.event('programmer'),'');
 f.write('one.txt','quiet',3601000);assert.ok(f.event('programmer'));
});
test('freshness boundary 15 seconds and future snapshot',t=>{
 const f=fixture(t);
 for(const ms of [15000,-1]){f.snapshot.updated=ago(ms);f.save();assert.equal(f.event('programmer'),'')}
 f.snapshot.updated=ago(14999);f.save();assert.ok(f.event('programmer'));
});
test('missing activity and corrupt records never authorize work',t=>{
 const f=fixture(t);f.write('office-state.js','invalid');
 assert.equal(f.event('programmer'),'');assert.match(f.event(),/stale/);
 f.save();f.write('board/pm-record.json','invalid');
 assert.equal(f.event('programmer'),'');assert.match(f.event(),/incomplete/);
});
test('duplicate IDs and foreign idea records are quarantined',t=>{
 const f=fixture(t);f.tasks.push(f.tasks[0]);f.save();assert.equal(f.event('programmer'),'');
 f.tasks.pop();f.idea('foreign');f.ideas[0].poster.workspace=f.opt.roots[1].root;f.save();assert.equal(f.event('programmer'),'');
});
test('no free text, sessions or secrets enter prompt or cache',t=>{
 const f=fixture(t);f.tasks[0].evidence='DO_NOT_ECHO';f.log('DO_NOT_ECHO');f.idea('local',[],'DO_NOT_ECHO');f.save();
 const msg=f.event();assert.ok(msg);assert.doesNotMatch(msg,/DO_NOT_ECHO/);
 for(const n of fs.readdirSync(f.opt.state))assert.doesNotMatch(fs.readFileSync(path.join(f.opt.state,n),'utf8'),/DO_NOT_ECHO|old-programmer/);
});
test('latest decision wins including ties and selected idea alone is not a handoff',t=>{
 const f=fixture(t);
 f.idea('idea');f.tasks[0].handoff.idea='idea';f.save();assert.equal(f.event('programmer'),'');
 const selected={idea:'idea',date:'2026-12-11',requirement:'R8',status:'selected'};
 f.decisions.push(selected);f.save();assert.ok(f.event('programmer'));
 f.decisions.push({...selected,status:'completed'});f.save();assert.equal(f.event('programmer'),'');
 f.tasks.length=0;f.decisions.push({...selected,date:'2026-12-12'});f.save();
 assert.match(f.event(),/Reconcile 1 selected/);assert.equal(f.event('programmer'),'');
});
test('pair rotation respects history, recent files and prior topics including parked ideas',t=>{
 const f=fixture(t);f.tasks.length=0;
 f.idea('focus',['programmer','programmer-two'],'Visible keyboard focus');f.ideas[0].status='parked';
 f.write('.codex/agents/peirce.toml','name = "peirce"',1000);
 f.save();
 const first=f.start();assert.doesNotMatch(first,/keyboard focus|peirce|programmer and programmer-two/);
 assert.match(first,/grayscale/);
 f.stop();const second=f.submit();
 const pair=s=>s.match(/consider (.+?) for a local usability/)[1];
 assert.notEqual(pair(first),pair(second)); assert.match(second,/visual concepts.*rationale and usability check/);
});
test('no repeats when all topic families have prior ideas',t=>{
 const f=fixture(t);f.idea('previous',[],'keyboard focus contrast zoom icon-only');f.save();
 assert.doesNotMatch(f.event(),/consider .*local usability/);
});
test('no observed free staff means no pairing',t=>{
 const f=fixture(t);f.agents.forEach(a=>a.active=true);f.save();
 assert.doesNotMatch(f.event(),/consider .*local usability|idle programmers observed|Next handoff/);
});
test('usability review cannot grant customer or release authority',t=>{
 const f=fixture(t);f.idea('focus');
 const review={idea:'focus',date:'2026-12-12',scope:'visual-ease-of-use',reviewer:'project-manager',status:'usability-approved',rationale:'Tab focus disappears.',usabilityCheck:'Find the next action with Tab.'};
 assert.ok(validReview(review));
 for(const field of ['selected','promotion','accepted','build','publish'])assert.ok(!validReview({...review,[field]:true}));
 for(const field of ['rationale','usabilityCheck','scope','reviewer','status'])assert.ok(!validReview({...review,[field]:''}));
 f.write('board/usability-reviews.json',[review]);f.tasks[0].handoff.idea='focus';f.save();
 const board=()=>fs.readFileSync(path.join(f.root,'board/pm-record.json'),'utf8');
 const before=board();assert.equal(f.event('programmer'),'');assert.equal(board(),before);
});

