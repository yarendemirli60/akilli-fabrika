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
