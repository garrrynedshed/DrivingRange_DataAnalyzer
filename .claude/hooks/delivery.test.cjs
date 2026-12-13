'use strict';
// Claude Code 2.1.346 payloads through the adapter. Run: node --test .claude/hooks/delivery.test.cjs
const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const {handle}=require('../../.codex/delivery-hooks/cc0dfb558ce46f29/hook.cjs');
const {toCodex}=require('./delivery.cjs');

test('agent finish gives one recheck on the next prompt, even after cd',t=>{
  const root=fs.mkdtempSync(path.join(os.tmpdir(),'ClaudeHook-'));
  t.after(()=>fs.rmSync(root,{recursive:true,force:true}));
  fs.mkdirSync(path.join(root,'.codex/agents'),{recursive:true});
  fs.writeFileSync(path.join(root,'.codex/agents/video-programmer.toml'),'name = "video-programmer"');
  const opt={roots:[{app:'Test App',root,project:root}],state:path.join(root,'state')};
  const send=e=>handle(toCodex({session_id:'s1',cwd:path.join(root,'sub'),prompt_id:'p1',...e},root),opt).hookSpecificOutput;
  const prompt={hook_event_name:'UserPromptSubmit',prompt:'hi'};
  const stop={hook_event_name:'SubagentStop',agent_id:'a1',agent_type:'video-programmer',stop_hook_active:false};

  assert.match(send({hook_event_name:'SessionStart',source:'startup'}).additionalContext,/^Test App/);
  assert.equal(send(prompt),undefined);
  assert.equal(send(stop),undefined);
  assert.equal(send({...prompt,session_id:'s2'}),undefined);
  const recheck=send(prompt);
  assert.equal(recheck.hookEventName,'UserPromptSubmit');
  assert.match(recheck.additionalContext,/^Handoff recheck/);
  assert.equal(send(prompt),undefined);
  send({...stop,agent_type:'Explore'});
  assert.equal(send(prompt),undefined);
});

test('a starting agent matches its own Viewer entry',()=>{
  assert.equal(toCodex({cwd:'x',agent_id:'a7b0'}).agent_id,'agent-a7b0');
});
