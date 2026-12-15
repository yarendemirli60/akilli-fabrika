// Run from the repository root: node testler/test_web_panel.cjs
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const scenarioSelect = { disabled: false };
const element = () => ({ innerHTML: '', textContent: '', insertAdjacentHTML() {} });
const elements = new Map();
const context = {
  console, URLSearchParams, AbortController, setTimeout, clearTimeout,
  setInterval() {},
  localStorage: { getItem() { return null; } },
  fetch: () => new Promise(() => {}),
  document: {
    querySelector(selector) {
      if (selector === 'select[aria-label=Senaryo]') return scenarioSelect;
      if (selector === '#scenario' || selector === '#power') return null;
      if (!elements.has(selector)) elements.set(selector, element());
      return elements.get(selector);
    }
  }
};
context.window = context;
vm.createContext(context);
vm.runInContext(fs.readFileSync(path.join(__dirname, '../web-panel/live-panel.js'), 'utf8'), context);
function render(status, pending = false) {
  vm.runInContext(`page=0; snapshot={status:${JSON.stringify(status)},machines:[]}; busy=${pending}; render()`, context);
}
render('running');
assert.equal(scenarioSelect.disabled, true, 'Running simulation must lock the scenario selector');
render('user_stopped');
assert.equal(scenarioSelect.disabled, false, 'Stopped simulation must unlock the scenario selector');
render('completed', true);
assert.equal(scenarioSelect.disabled, true, 'Pending command must lock the scenario selector');
render('completed');
assert.equal(scenarioSelect.disabled, false, 'Completed command must unlock the scenario selector');
console.log('PASS: scenario selector locks during simulation and commands, then unlocks');
async function checkAlertScope() {
  const requests = [];
  context.fetch = async (url) => {
    requests.push(url);
    const pathname = new URL(url).pathname;
    let data = [];
    if (pathname.endsWith('/runs/current')) data = null;
    else if (pathname.endsWith('/runs')) data = [{runId:'25', status:'user_stopped'}];
    else if (pathname.endsWith('/snapshot')) data = {runId:'25',status:'user_stopped',machines:[],elapsedSeconds:50};
    else if (pathname.endsWith('/control/status')) data = {agentOnline:true};
    return {ok:true,json:async()=>data};
  };
  vm.runInContext("loading=false;page=1;historyId='25';rf='23';mf='2';tf='unexpected_stop'",context);
  await vm.runInContext('refresh()',context);
  let query = new URL(requests.find(url=>url.includes('/alerts?'))).searchParams;
  assert.equal(query.get('runId'),'25','Machine detail must use its displayed run');
  assert.equal(query.has('machineId'),false,'Alert center machine filter must not hide detail alerts');
  assert.equal(query.has('type'),false,'Alert center type filter must not hide detail alerts');
  requests.length=0;
  vm.runInContext('page=3',context);
  await vm.runInContext('refresh()',context);
  query=new URL(requests.find(url=>url.includes('/alerts?'))).searchParams;
  assert.equal(query.get('runId'),'25','Historical run must take priority over an old alert filter');
  assert.equal(query.get('machineId'),'2');
  requests.length=0;
  vm.runInContext('historyId=null',context);
  await vm.runInContext('refresh()',context);
  query=new URL(requests.find(url=>url.includes('/alerts?'))).searchParams;
  assert.equal(query.get('runId'),'23','Live alert center must still allow filtering by run');
  console.log('PASS: detail alert isolation, historical run priority and alert center filters');
}
checkAlertScope().catch(error=>{console.error(error);process.exitCode=1;});
