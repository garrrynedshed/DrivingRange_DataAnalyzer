'use strict';
// One-shot PM fallback. Reads only Viewer status, never emits or simulates Codex events.
const fs = require('node:fs');
const path = require('node:path');
const {createHash} = require('node:crypto');
const root = path.resolve(__dirname,'../..');
const here = value => typeof value === 'string' && path.resolve(value).toLowerCase() === root.toLowerCase();
const valid = id => typeof id === 'string' && /^[a-z0-9_-]{1,90}$/i.test(id);
const fingerprint = value => createHash('sha256').update(value).digest('hex').slice(0,12);

function observe(parent, ids) {
  if (!valid(parent) || !ids.length || ids.length>5 || !ids.every(valid) ||
      new Set(ids).size!==ids.length || !here(process.cwd())) throw Error('Invalid PM or review scope');
  const seen = new Set();
  return (snapshot, now) => {
    const age = now-Date.parse(snapshot.updated);
    if (!(age>=0 && age<15000) || !Array.isArray(snapshot.agents)) return;
    const single = id => {
      const found = snapshot.agents.filter(a=>a?.provider==='codex' && a.id===id);
      return found.length===1 && here(found[0].workspace) ? found[0] : null;
    };
    if (single(parent)?.role!=='project-manager') return;
    const rows = ids.map(single);
    if (rows.some(a=>!a || a.parent!==parent || !['worker','video-programmer','assistant-programmer'].includes(a.role))) return;
    rows.forEach(a=>{ if(a.active===true && a.state==='working') seen.add(a.id); });
    if (!rows.every(a=>seen.has(a.id) && a.active===false && a.state==='finished' &&
        a.completed>0 && !a.request && Date.parse(a.time)<=now)) return;
    seen.clear();
    return {at:snapshot.updated,app:'DrivingRange Data',event:'Viewer completion check',
      contributors:ids.map(fingerprint),action:'PM review the delivery evidence and blockers before assigning more work.'};
  };
}

if (require.main===module) {
  const check=observe(process.env.CODEX_THREAD_ID,process.argv.slice(2));
  const expiry=Date.now()+600000;
  const timer=setInterval(()=>{
    if(Date.now()>=expiry) {clearInterval(timer);process.exitCode=1;console.error('No verified completion in ten minutes');return;}
    try {
      const raw=fs.readFileSync('F:/AgentHub_ViewPlatform/office-state.js','utf8').trim();
      const prefix='window.officeSnapshot = ';
      if(!raw.startsWith(prefix))return;
      const event=check(JSON.parse(raw.slice(prefix.length).replace(/;$/,'')),Date.now());
      if(event) {console.log(JSON.stringify(event));clearInterval(timer);}
    } catch { /* Missing or mid-refresh snapshot. Wait for fresh evidence. */ }
  },1000);
}
module.exports={observe};
