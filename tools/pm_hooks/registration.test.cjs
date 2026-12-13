'use strict';
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const {spawnSync} = require('node:child_process');
const {createHash} = require('node:crypto');
const cwd = path.resolve(__dirname,'../..');
const hooks = JSON.parse(fs.readFileSync(path.join(cwd,'.codex/hooks.json'),'utf8')).hooks;
const pkg = path.join(cwd,'.codex/delivery-hooks/cc0dfb558ce46f29');
const script = path.join(pkg,'hook.cjs');

test('Local registration uses only the four reviewed handlers and exact verified package', () => {
  for (const [file,digest] of Object.entries({
    'hook.cjs':'cc0dfb55fa9c87e85ec7dd20186fe1f979004c00995d63af76df8484c4efb5a3',
    'policy.cjs':'8ce46f29498ab1a727f53a6767b6f89e3118f708275e720f2941dc8dec713e22',
    'test.cjs':'c02cebed9cc622e59195230a70b685fba8afccbb77aff6818f64d296a3de7c8b'
  })) {
    assert.equal(createHash('sha256').update(fs.readFileSync(path.join(pkg,file))).digest('hex'),digest);
  }
  const command = 'node '+script.replaceAll('\\','/');
  for (const name of ['SessionStart','SubagentStart','SubagentStop','UserPromptSubmit']) {
    assert.deepEqual(hooks[name].filter(group=>group.hooks.some(h=>h.command===command)),
                     [{hooks:[{command,type:'command',timeout:5}]}]);
  }
  assert.equal(Object.values(hooks).flatMap(groups=>groups.flatMap(group=>group.hooks))
    .filter(h=>h.command===command).length,4);
});

test('Local command handles invalid stdin and a parent recheck without forcing a turn', t => {
  const temp = fs.mkdtempSync(path.join(os.tmpdir(),'pm-wire-'));
  t.after(()=>fs.rmSync(temp,{recursive:true,force:true}));
  function run(input) {
    const result = spawnSync('node',[script],{cwd,input,encoding:'utf8',timeout:5000,
      env:{...process.env,TEMP:temp,TMP:temp,TMPDIR:temp}});
    assert.equal(result.status,0);
    assert.equal(result.stderr,'');
    return JSON.parse(result.stdout);
  }
  const send=(name,fields={})=>run(JSON.stringify({cwd,session_id:'synthetic-parent',
    hook_event_name:name,turn_id:'turn-1',...fields}));
  assert.deepEqual(run('invalid'),{});
  assert.deepEqual(send('SessionStart',{source:'startup',cwd:path.join(cwd,'tools')}),{});
  const start=send('SessionStart',{source:'startup'});
  assert.match(start.hookSpecificOutput.additionalContext,/DrivingRange Data/);
  assert.doesNotMatch(start.hookSpecificOutput.additionalContext,/PM delivery check/);
  const worker={agent_id:'synthetic-agent',agent_type:'video-programmer'};
  assert.deepEqual(send('SubagentStart',worker),{});
  assert.deepEqual(send('SubagentStop',worker),{});
  const recheck=send('UserPromptSubmit',{prompt:'synthetic'});
  assert.equal(recheck.hookSpecificOutput.hookEventName,'UserPromptSubmit');
  assert.match(recheck.hookSpecificOutput.additionalContext,/Handoff recheck/);
  assert.deepEqual(send('UserPromptSubmit'),{});
});
