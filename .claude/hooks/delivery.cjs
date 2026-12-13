'use strict';
// Runs the Codex delivery hook for Claude Code. The policy stays in .codex. When Codex moves to a new version folder, update this path.
const fs=require('node:fs'),path=require('node:path'),os=require('node:os');
const {handle}=require('../../.codex/delivery-hooks/cc0dfb558ce46f29/hook.cjs');

function toCodex(e,project){
  const out={...e,cwd:project||e.cwd}; // Claude's cwd follows `cd`; the policy needs the workspace root.
  if(e.prompt_id)out.turn_id=e.prompt_id;
  if(e.agent_id)out.agent_id='agent-'+e.agent_id; // The Viewer snapshot's name for Claude agents.
  return out;
}

if(require.main===module){
  // Own cache, so a reminder shown in Codex is not counted as shown here.
  const state=path.join(os.tmpdir(),'agenthub-dev-hooks-claude-v1');
  try{console.log(JSON.stringify(handle(toCodex(JSON.parse(fs.readFileSync(0,'utf8')),process.env.CLAUDE_PROJECT_DIR),{state})))}
  catch{console.log('{}')}
}
module.exports={toCodex};
