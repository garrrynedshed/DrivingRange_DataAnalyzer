'use strict';
// Pure selection policy. Free text is evidence only, never prompt text.
const programmers = new Set(['programmer','programmer-two','peirce','meitner','erlang','codex','assistant-programmer','video-programmer']);
const roles = new Set([...programmers,'project-manager','project-lead','student','designer','visual-designer','github','executive-document-keeper']);
const slug = s => typeof s === 'string' ? s.trim().toLowerCase().replace(/ +/g,'-') : '';
const validId = s => typeof s === 'string' && /^[a-z0-9][a-z0-9._-]{0,89}$/i.test(s);
const active = t => ['assigned','in progress'].includes(t.status);
const hold = /\b(paus(?:e|ed)|declin(?:e|ed)|defer(?:red)?|block(?:ed|er|ing)?|on hold|stop(?:ped)?|do not (?:start|resume)|wait(?:ing|s)? (?:on|for)|awaiting|unresolved|pending approval|open question|needs? (?:customer|approval)|cancelled|canceled|rejected)\b/i;
const timestamp = s => typeof s === 'string' ? Date.parse(s) : NaN;

function decisions(board, ideas) {
  const latest = new Map();
  for (const d of board.decisions) {
    const time = timestamp(d.date);
    if (!ideas.some(i=>i.id===d.idea) || !Number.isFinite(time) || !d.status) throw Error('decision');
    if (!(latest.get(d.idea)?.time > time)) latest.set(d.idea,{...d,time});
  }
  return latest;
}

// A PM records this narrow visual-design judgment outside pm-record.json.
function validReview(r) {
  return r && Object.keys(r).every(k=>['idea','scope','rationale','usabilityCheck','date','reviewer','status'].includes(k))
    && validId(r.idea) && r.scope==='visual-ease-of-use' && r.status==='usability-approved'
    && r.reviewer==='project-manager' && Number.isFinite(timestamp(r.date))
    && [r.rationale,r.usabilityCheck].every(v=>typeof v==='string' && v.trim().length>0);
}

function gate(ledger, req) {
  const rows=ledger.split(/\r?\n/).filter(l=>l.startsWith('|')).map(l=>l.split('|').slice(1,-1).map(c=>c.trim()));
  const match=rows.filter(r=>r[0]===req);
  if (!rows.length || match.length!==1) return false;
  const header=rows.find(r=>r[0]==='ID' && r.includes('Score') && r.includes('Blocker'));
  if(!header || header.length!==match[0].length) return false;
  const score=match[0][header.indexOf('Score')];
  return /^\d{1,3}$/.test(score) && +score>=70 && +score<=100 &&
    /^none$/i.test(match[0][header.indexOf('Blocker')]);
}

function held(log, t, req) {
  const key = new RegExp('(?:^|[^a-z0-9])(?:'+req+'|'+t.id.replaceAll('.','\\.')+')(?![a-z0-9])','i');
  let questions=false, onHold=false;
  for(const line of log.split(/\r?\n/)){
    if(/^#{1,6} /.test(line)) questions=/open questions|unresolved decisions/i.test(line);
    if(!key.test(line))continue;
    if(questions)return true;
    if(hold.test(line)||line.includes('?'))onHold=true;
    else if(/\bcustomer (?:resumed|authorized resumption of|cleared the hold on)\b/i.test(line))onHold=false;
  }
  return onHold;
}

function availability(data,role) {
  if(!data.fresh || !data.profiles.has(role)) return false;
  const sessions=data.agents.filter(s=>slug(s.role)===role && s.id!==data.self);
  // No observation, an open session (even a silent one), or any request means unknown/busy.
  if(!sessions.length || !sessions.every(s=>s.id && ['codex','claude'].includes(s.provider) &&
     timestamp(s.time)<=data.now && s.active===false && s.state==='finished' && !s.request)) return false;
  return data.quiet(role);
}

function reason(data,t,ready) {
  const h=t.handoff, role=slug(t.owner);
  const req=h?.requirement || t.id.match(/^(r\d+)(?:-|$)/i)?.[1]?.toUpperCase();
  if(data.app==='SimulationDev App' && (/^r(?:6|16)(?:-|$)/i.test(t.id)||['R6','R16'].includes(req)))return 'customer pause';
  if(hold.test(t.evidence)||hold.test(t.title)||t.paused||t.blocker||t.deferred||t.declined||t.openQuestion||t.blocked||
     t.openQuestions?.length||t.awaitingCustomer||t.approvalRequired)return 'hold or question';
  const prefix=t.id.match(/^(r\d+)(?:-|$)/i)?.[1]?.toUpperCase();
  if(!/^R\d+$/.test(req)||(prefix&&prefix!==req)||!gate(data.ledger,req))return 'gate or blocker';
  if(held(data.log,t,req))return 'log hold or question';
  if(!h || h.cleared!==true || h.owner!==t.owner || !h.brief || !h.files?.length ||
     !data.briefOK(h) || !t.evidence?.trim())return 'brief or clearance';
  if(h.idea && (data.latest.get(h.idea)?.status!=='selected'||data.latest.get(h.idea)?.requirement!==req))return 'idea not selected';
  if([...data.latest.values()].some(d=>d.requirement===req && d.status!=='selected'))return 'decision';
  if(h.dependsOn && (!Array.isArray(h.dependsOn)||!h.dependsOn.every(id=>data.tasks.some(a=>a.id===id&&a.status==='complete'))))return 'dependency';
  if(!ready.has(role)) return 'activity or recent files';
  if(data.conflict(t))return 'file ownership';
  return '';
}

const topics=[
  ['focus',/\bfocus\b|tab (?:order|key|through)|keyboard (?:navigation|indicator)|highlight.*(?:tab|keyboard)/i,'make keyboard focus visible. Check whether a first-time user can find the next control with Tab'],
  ['contrast',/contrast|colou?r.only|colou?r.?blind|status (?:text|label)|without colou?r|gr[ae]yscale/i,'distinguish status without relying on colour. Check if two states remain clear in grayscale'],
  ['zoom',/zoom|scaling|200%|clipp(?:ing|ed)|large text/i,'keep action labels readable at 200% zoom. Check the smallest supported view for clipping'],
  ['labels',/ambiguous|icon.only|text labels|label.*icons?|icons?.*label/i,'clarify an unfamiliar icon with a short label. Test whether a new user can name the action before clicking']
];
function pairing(data,available,lastPair) {
  const history=new Map();
  const key=(a,b)=>[a,b].sort().join('+');
  for(const idea of data.ideas) {
    const team=(idea.contributors||[]).map(c=>roles.has(slug(c.persona))?slug(c.persona):slug(c.role));
    for(const a of team)for(const b of team)if(a!==b){
      const id=key(a,b);
      history.set(id,Math.max(history.get(id)||0,timestamp(idea.updated)||1));
    }
  }
  const pairs=[];
  for(const a of available)for(const b of available) if(a<b && !data.overlap(a,b)){
    const id=key(a,b);
    pairs.push({id,repeat:id===lastPair,when:history.get(id)||0,staff:Number(programmers.has(a))+Number(programmers.has(b))});
  }
  pairs.sort((a,b)=>a.repeat-b.repeat||a.when-b.when||b.staff-a.staff||a.id.localeCompare(b.id));
  const topic=topics.find(([id,pattern])=>!data.ideas.some(i=>i.topic===id||pattern.test([i.id,i.title,i.description,...(i.notes||[]).map(n=>n.text)].join(' ').replaceAll('-',' '))));
  if(!topic||!pairs.length)return null;
  return {pair:pairs[0].id,text:'If these two have no direct work or delivery checks, consider '+pairs[0].id.replace('+',' and ')+' for a local usability idea. Ask them to '+topic[2]+'. Verify the screen and obstacle, compare all board statuses for duplicates, and list both contributors. Skip repeats. Give returning delivery work priority.'};
}

const checkpoint='At each checkpoint report the app, task ID, result, verified evidence path and customer action needed (or “nothing”).';
const boundary='Advisory only. No automatic starts, edits, builds, spending, acceptance, promotion or publication. Follow the current customer request and local brief.';
const approval='The PM may approve only visual concepts that make the interface easier to use. Record the rationale and usability check separately in board/usability-reviews.json. This is not customer selection, build approval, promotion, acceptance or release.';
function plan(data,role,lastPair) {
  const open=data.tasks.filter(active);
  const available=new Set([...data.profiles].filter(r=>availability(data,r)));
  const pending=open.map(t=>({t,why:reason(data,t,available)}));
  const priority=t=>t.handoff?.unblocks?.length && Array.isArray(t.handoff.unblocks) &&
    t.handoff.unblocks.some(id=>open.some(x=>x.id===id&&id!==t.id)) ? 0 : t.status==='in progress'?1:2;
  const next=pending.filter(x=>!x.why && (role==='project-manager'||slug(x.t.owner)===role))
    .sort((a,b)=>priority(a.t)-priority(b.t))[0]?.t;
  const messages=[data.app+'.'];
  if(role!=='project-manager'){
    if(!next)return null;
    messages.push('Delivery first. Review your assignment '+next.id+' and its brief. Resume only within your verified scope after rechecking current holds and activity. Finish and verify the deliverable before starting more work. Report to your lead.',checkpoint,boundary);
    return {text:messages.join(' '),revision:[next.id,next.owner,next.evidence,next.handoff]};
  }
  messages.push('PM delivery check. Recheck after every handoff. Verify completed work, report checkpoints and remove dependencies before offering new work.');
  const review=data.tasks.find(t=>['review','awaiting customer review','awaiting customer acceptance'].includes(t.status)&&t.evidence&&!hold.test(t.evidence));
  if(next)messages.push('Next handoff to verify: '+next.id+' with '+slug(next.owner)+'. Check disjoint files and current clearance before any handoff.');
  if(review)messages.push('Check delivery evidence for '+review.id+' and identify the decision needed.');
  // A review or hold protects its own owner, not the entire app.
  const free=[...available].filter(r=>!['project-manager','project-lead','github'].includes(r)&&
    !data.tasks.some(t=>slug(t.owner)===r && t.status!=='complete'));
  const idle=free.filter(r=>programmers.has(r));
  if(idle.length>=2)messages.push('Multiple idle programmers observed ('+idle.join(', ')+'). Aim for at most one idle. If nothing is safe, report names and blockers.');
  const reasons=[...new Set(pending.map(x=>x.why).filter(Boolean))];
  if(reasons.length)messages.push('Withheld assignments. Check '+reasons.join(', ')+'.');
  const selected=[...data.latest.values()].filter(d=>d.status==='selected'&&!open.some(t=>t.handoff?.idea===d.idea||d.requirement&&t.handoff?.requirement===d.requirement));
  if(selected.length)messages.push('Reconcile '+selected.length+' selected idea(s) with briefs and owners. Selection alone does not clear the gate.');
  let pair=null;
  if(data.fresh){
    const offer=pairing(data,free,lastPair);
    if(offer){pair=offer.pair;messages.push(offer.text)}
    else messages.push('No verified pair and distinct topic available. Check coverage and blockers before proposing anything.');
  }
  if(!data.fresh)messages.push('Activity unavailable or stale. Do not infer availability.');
  messages.push(approval,checkpoint,boundary);
  return {text:messages.join(' '),pair,revision:[open.map(t=>[t.id,t.owner,t.status,t.evidence,t.handoff]),next?.id,review?.id,review?.evidence,free,reasons,selected,data.ideas.map(i=>[i.id,i.updated]),data.fresh]};
}
module.exports={roles,slug,validId,active,decisions,validReview,plan,checkpoint,boundary};
