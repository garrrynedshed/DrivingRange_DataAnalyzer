'use strict';
// Codex-only prototype. Read records as data. Only the expiring dedup cache is writable.
const fs=require('node:fs'),path=require('node:path'),os=require('node:os'),crypto=require('node:crypto');
const {roles,slug,validId,active,decisions,validReview,plan,checkpoint,boundary}=require('./policy.cjs');
const apps=[
  {app:'AgentHub Viewer',root:'F:/AgentHub_ViewPlatform',project:'F:/SimulationDev_App/project'},
  {app:'SimulationDev App',root:'F:/SimulationDev_App',project:'F:/SimulationDev_App/project'},
  {app:'DrivingRange Data',root:'F:/DrivingRange_Data',project:'F:/DrivingRange_Data/project'}
];
const hash=x=>crypto.createHash('sha256').update(JSON.stringify(x)).digest('hex');
const key=p=>path.resolve(p).toLowerCase();
const same=(a,b)=>typeof a==='string'&&path.isAbsolute(a)&&key(a)===key(b);
const read=p=>fs.readFileSync(p,'utf8').replace(/^\uFEFF/,'');
const json=p=>JSON.parse(read(p));
function local(root,file){
  if(typeof file!=='string'||!file||path.isAbsolute(file)||file.includes(':')||file.split(/[\\/]/).includes('..'))throw Error('invalid path');
  const p=path.resolve(root,file);
  if(!key(p).startsWith(key(root)+path.sep)||!key(fs.realpathSync(p)).startsWith(key(fs.realpathSync(root))+path.sep)||!fs.statSync(p).isFile())throw Error('outside workspace');
  return p;
}
const lookup=(root,file)=>{try{return local(root,file)}catch{return null}};
function snapshot(file,now){
  try{
    const source=read(file).trim();
    if(!source.startsWith('window.officeSnapshot = '))throw Error('snapshot');
    const s=JSON.parse(source.slice('window.officeSnapshot = '.length).replace(/;$/,''));
    const age=now-Date.parse(s.updated);
    if(age>=0 && age<15000 && Array.isArray(s.agents))return s.agents;
  }catch{}
  return null;
}

function records(config,people,self,now){
  const {app,root,project}=config;
  const load=file=>json(local(root,file));
  const tasks=load('dashboard/tasks.json').tasks;
  const board=load('board/pm-record.json');
  const ledger=read(local(project,'requirements.md')),log=read(local(project,'log.md'));
  if(!read(local(root,'AGENTS.md')).trim()||!log.trim()||!ledger.trim()||!Array.isArray(tasks)||
    !Array.isArray(board.decisions)||!tasks.every(t=>validId(t.id)&&typeof t.status==='string'&&typeof t.owner==='string')||
    new Set(tasks.map(t=>t.id.toLowerCase())).size!==tasks.length)throw Error('records');
  const ideas=fs.readdirSync(path.join(root,'board/ideas')).filter(n=>n.endsWith('.json')).sort().map(n=>load('board/ideas/'+n));
  if(!ideas.every(i=>validId(i.id)&&typeof i.title==='string'&&i.poster&&same(i.poster.workspace,root)&&
    (!i.app||slug(i.app)===slug(path.basename(root))||slug(i.app)===slug(app)))||
    new Set(ideas.map(i=>i.id)).size!==ideas.length)throw Error('ideas');
  const reviews=fs.existsSync(path.join(root,'board/usability-reviews.json'))?load('board/usability-reviews.json'):[];
  if(!Array.isArray(reviews)||!reviews.every(r=>validReview(r)&&ideas.some(i=>i.id===r.idea)))throw Error('reviews');
  const profiles=new Set();
  const files=new Map();
  for(const r of roles){
    const profile=lookup(root,'.codex/agents/'+r+'.toml');
    if(!profile||!new RegExp('^name\\s*=\\s*"'+r+'"\\s*$','m').test(read(profile)))continue;
    profiles.add(r);
    files.set(r,[profile]);
  }
  const scopes=new Map();
  for(const task of tasks){
    const role=slug(task.owner);
    const list=task.handoff?.files;
    const paths=Array.isArray(list)&&list.length?list.map(f=>lookup(root,f)):[null];
    if(active(task))scopes.set(task.id,paths);
    if(profiles.has(role)&&(active(task)||task.handoff))files.get(role).push(...paths);
  }
  const overlap=(a,b)=>files.get(a).some(f=>f&&files.get(b).some(g=>g&&key(f)===key(g)));
  const quiet=role=>files.get(role).every(f=>f&&now-fs.statSync(f).mtimeMs>=3600000);
  const conflict=t=>[...scopes].some(([id,paths])=>id!==t.id&&
    paths.some(p=>!p ? t.handoff.exclusive!==true||tasks.find(x=>x.id===id).handoff!=null :
      scopes.get(t.id).some(q=>!q||key(p)===key(q))));
  const briefOK=h=>{
    const p=lookup(root,h.brief);
    if(!p||!p.endsWith('.md'))return false;
    const text=read(p);
    const owner=slug(h.owner);
    return roles.has(owner)&&new RegExp('\\b'+h.requirement+'\\b').test(text)&&
      new RegExp('\\b'+owner.replaceAll('-','[- ]')+'\\b'+(owner==='programmer'?'(?![- ]two\\b)':''),'i').test(text)&&
      !/^(?:status|gate)\s*:\s*(?:paused|declined|deferred|blocked|on hold|awaiting|closed)/im.test(text);
  };
  return {app,now,tasks,ideas,latest:decisions(board,ideas),profiles,quiet,overlap,conflict,briefOK,log,ledger,
    fresh:!!people,self,agents:(people||[]).filter(s=>same(s.workspace,root))};
}

const ttl=60*60*1000;
function cache(dir,namespace,now,run){
  fs.mkdirSync(dir,{recursive:true,mode:0o700});
  const file=path.join(dir,namespace+'.json'),lock=file+'.lock';
  // Fail silent under contention. Don't partially replace a duplicate marker.
  if(fs.existsSync(lock)&&now-fs.statSync(lock).mtimeMs>60000)fs.unlinkSync(lock);
  const fd=fs.openSync(lock,'wx',0o600);
  try{
    const data=fs.existsSync(file)?json(file):{};
    for(const [k,v] of Object.entries(data))if(v.until<=now)delete data[k];
    const result=run(data);
    const temp=file+'.'+crypto.randomUUID();
    fs.writeFileSync(temp,JSON.stringify(data),{flag:'wx',mode:0o600});
    fs.renameSync(temp,file);
    return result;
  }finally{fs.closeSync(fd);fs.unlinkSync(lock)}
}

function handle(e,{roots=apps,now=Date.now(),state=path.join(os.tmpdir(),'agenthub-dev-hooks-v1')}={}){
  const name=e.hook_event_name;
  if(!['SessionStart','SubagentStart','SubagentStop','UserPromptSubmit'].includes(name) ||
     !validId(e.session_id)||e.stop_hook_active||
     name==='SessionStart'&&!['startup','resume'].includes(e.source))return {};
  const config=roots.find(c=>same(e.cwd,c.root));
  if(!config)return {};
  const sub=name.startsWith('Subagent');
  if(sub&&(!validId(e.agent_id)||!roles.has(e.agent_type)))return {};
  const session=hash(['parent',e.session_id]);
  const stamp=hash([name,e.session_id,e.agent_id,e.turn_id]);
  return cache(state,hash(key(config.root)),now,memo=>{
    if(name==='SubagentStop'){
      // Never block, start a turn or inspect transcripts. Coalesce completions by parent.
      if(!e.turn_id||memo[stamp]||!lookup(config.root,'.codex/agents/'+e.agent_type+'.toml'))return {};
      memo[stamp]={until:now+ttl};
      memo[session]={until:now+ttl};
      return {};
    }
    const recheck=!sub&&!!memo[session];
    if(name==='UserPromptSubmit'&&!recheck)return {};
    const people=snapshot(path.join(roots[0].root,'office-state.js'),now);
    const self=sub?e.agent_id:e.session_id;
    const found=(people||[]).filter(a=>a.provider==='codex'&&a.id===self);
    if(found.length>1||found.some(a=>!same(a.workspace,config.root)||sub&&slug(a.role)!==e.agent_type))return {};
    // The watcher labels unassigned root sessions "Project lead". It is not proof of an appointment.
    const role=sub?e.agent_type:found[0]?.role==='Project lead'?'':slug(found[0]?.role);
    const pm=role==='project-manager';
    const response=text=>({hookSpecificOutput:{hookEventName:name,additionalContext:text}});
    let result;
    try{
      const d=records(config,people,self,now);
      if(d.profiles.has(role)){
        result=plan(d,role,memo.pair?.value);
      }else if(sub)return {};
    }catch{
      if(pm)result={text:config.app+'. Records incomplete. Resolve missing or ambiguous evidence before handoffs. '+checkpoint+' '+boundary,revision:['missing']};
    }
    // A root session has no profile field in SessionStart. Never infer a PM identity.
    if(!result&&!sub&&!pm)result={text:config.app+'. For assigned work, prioritize verified delivery. If appointed PM, recheck the board after each handoff and resolve dependencies first. '+checkpoint+' '+boundary,revision:['orientation']};
    if(!result)return {};
    const marker=hash([sub?role:e.session_id,result.revision]);
    if(!recheck&&memo[marker])return {};
    memo[marker]={until:now+ttl};
    if(result.pair)memo.pair={until:now+ttl,value:result.pair};
    if(recheck)delete memo[session];
    return response((recheck?'Handoff recheck. Confirm the result and remaining blockers with the lead. ':'')+result.text);
  });
}

if(require.main===module){
  try{console.log(JSON.stringify(handle(JSON.parse(fs.readFileSync(0,'utf8')))))}
  catch{console.log('{}')}
}
module.exports={handle,apps};
