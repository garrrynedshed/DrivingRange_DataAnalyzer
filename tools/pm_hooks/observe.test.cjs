const {test}=require('node:test');
const assert=require('node:assert/strict');
const {observe}=require('./observe.cjs');
test('Viewer PM recheck needs fresh working then finished status, once per batch',()=>{
  const now=Date.now(), updated=new Date(now).toISOString();
  const person=(id,role)=>({id,role,parent:'pm',workspace:process.cwd(),time:updated,provider:'codex',active:true,state:'working'});
  const a=person('a','assistant-programmer'),b=person('b','video-programmer'),pm=person('pm','project-manager');
  const snap={updated,agents:[pm,a,b]};
  const check=observe('pm',['a','b']);
  assert.equal(check(snap,now),undefined);
  const done={active:false,state:'finished',completed:1};
  Object.assign(a,done);
  assert.equal(check(snap,now),undefined);
  Object.assign(b,done);
  assert.equal(check(snap,now+15000),undefined);
  for(const patch of [{parent:'other'},{workspace:'elsewhere'},{provider:'claude'},{request:true},{completed:0}]){
    assert.equal(check({...snap,agents:[pm,a,{...b,...patch}]},now),undefined);
  }
  assert.equal(check({...snap,agents:[pm,a,b,b]},now),undefined);
  assert.equal(check({...snap,agents:[{...pm,role:'Project lead'},a,b]},now),undefined);
  assert.equal(observe('pm',['a','b'])(snap,now),undefined);
  assert.equal(check(snap,now).contributors.length,2);
  assert.equal(check(snap,now),undefined);
});
