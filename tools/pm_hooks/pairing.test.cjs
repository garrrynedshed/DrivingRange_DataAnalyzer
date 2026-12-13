'use strict';
// Exercise the shared engine with this app's actual profile names and synthetic activity.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');
const {handle, apps} = require(path.join(process.env.PM_PACKAGE, 'hook.cjs'));
const repo = path.resolve(__dirname, '../..');
const staff = ['assistant-programmer', 'video-programmer', 'visual-designer'];

function setup(t) {
  const base = fs.mkdtempSync(path.join(os.tmpdir(), 'drivingrange-pair-'));
  t.after(() => fs.rmSync(base, {recursive:true, force:true}));
  const now = Date.now();
  const roots = apps.map(app => {
    const root = path.join(base, path.basename(app.root));
    return {...app,root,project:path.join(root,'project')};
  });
  const {root} = roots.find(a => a.app === 'DrivingRange Data');
  function save(name,value) {
    const file = path.resolve(root,name);
    fs.mkdirSync(path.dirname(file),{recursive:true});
    fs.writeFileSync(file,typeof value === 'string' ? value : JSON.stringify(value));
    fs.utimesSync(file,new Date(now-7200000),new Date(now-7200000));
  }
  const profiles = ['project-manager', ...staff];
  for (const role of profiles) {
    const file = '.codex/agents/'+role+'.toml';
    save(file,fs.readFileSync(path.join(repo,file),'utf8'));
  }
  for (const file of ['AGENTS.md','project/log.md','project/requirements.md']) {
    save(file,fs.readFileSync(path.join(repo,file),'utf8'));
  }
  // Keep tests repeatable when real assignments and decisions change.
  save('dashboard/tasks.json',{schemaVersion:1,tasks:[]});
  save('board/pm-record.json',{schema:1,decisions:[]});
  fs.mkdirSync(path.join(root,'board/ideas'));
  const agents = profiles.map((role,i) => ({
    role, id:'session-'+i, provider:'codex', workspace:root, active:i===0,
    state:i===0?'working':'finished', time:new Date(now-7200000).toISOString()
  }));
  function refresh() {
    save(path.join(roots[0].root,'office-state.js'),'window.officeSnapshot = '+
      JSON.stringify({updated:new Date(now-500).toISOString(),agents})+';');
  }
  refresh();
  function event(name,fields={}) {
    const e = {hook_event_name:name,cwd:root,session_id:'session-0',source:'startup',
      turn_id:'turn-one', ...fields};
    const result = handle(e,{roots,now,state:path.join(base,'isolated')});
    if (!Object.keys(result).length) return '';
    assert.deepEqual(Object.keys(result),['hookSpecificOutput']);
    assert.equal(result.hookSpecificOutput.hookEventName,name);
    return result.hookSpecificOutput.additionalContext;
  }
  const stop = i => event('SubagentStop',{agent_id:'session-'+i,agent_type:staff[i-1]});
  return {save,agents,event,refresh,stop,root};
}

test('Three local partners rotate after a recorded suggestion and skip its topic', t => {
  const f = setup(t);
  const first = f.event('SessionStart');
  assert.match(first,/keyboard focus/i);
  const team = staff.filter(role => first.includes(role));
  assert.equal(team.length,2);
  f.save('board/ideas/20261212-tab.json',{
    id:'20261212-tab',app:'DrivingRange_Data',title:'Keyboard focus on replay',status:'parked',
    poster:{workspace:f.root},contributors:team.map(role=>({role})),updated:new Date().toISOString()
  });
  assert.equal(f.stop(1),'');
  const next = f.event('UserPromptSubmit');
  assert.doesNotMatch(next,/keyboard focus/i);
  assert.match(next,/grayscale/i);
  assert.ok(next.includes(staff.find(r=>!team.includes(r))));
});

test('Busy assistant leaves the other two free, returning work reserves its owner', t => {
  const f = setup(t);
  f.agents[1].active = true;
  f.refresh();
  const text = f.event('SessionStart');
  assert.match(text,/video-programmer/);
  assert.match(text,/visual-designer/);
  assert.doesNotMatch(text,/assistant-programmer/);
  f.save('dashboard/tasks.json',{tasks:[{id:'r3-check',owner:'Video-Programmer',
    status:'assigned',evidence:'pending approval'}]});
  f.stop(2);
  assert.doesNotMatch(f.event('UserPromptSubmit'),/consider .*local usability/i);
});

test('Three completions yield one recheck for the originating parent only', t => {
  const f = setup(t);
  f.event('SessionStart');
  for (const i of [1,2,3,1]) assert.equal(f.stop(i),'');
  assert.equal(f.event('UserPromptSubmit',{session_id:'unrelated'}),'');
  assert.match(f.event('UserPromptSubmit'),/recheck/i);
  assert.equal(f.event('UserPromptSubmit'),'');
  for (const i of [1,2,3]) assert.equal(f.stop(i),'');
  assert.equal(f.event('UserPromptSubmit'),'');
});

test('Unverified lead receives no PM pairing and other workspaces are ignored', t => {
  const f = setup(t);
  f.agents[0].role = 'Project lead';
  f.refresh();
  assert.doesNotMatch(f.event('SessionStart'),/consider .*local usability|PM delivery check/i);
  assert.equal(f.event('SessionStart',{cwd:path.join(f.root,'prototypes')}),'');
  assert.equal(f.event('Stop'),'');
});
