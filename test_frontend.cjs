// Local end-to-end browser workflow smoke test using Node.js 20+.
// Start a fresh isolated demo database in one terminal:
//   python server.py --demo --port 8768 --database data/frontend-check.db
// In another terminal:
//   node test_frontend.cjs http://127.0.0.1:8768
// Requires Node.js 20 or newer.
const {readFileSync} = require('node:fs');
const {createContext, runInContext} = require('node:vm');
const {join} = require('node:path');
const assert = require('node:assert/strict');
const origin = new URL(process.argv[2] || process.env.RENTEASE_ORIGIN || 'http://127.0.0.1:8768');
const cookies = new Map();
const events = new Map();
const elementIds = ['main', 'dialog', 'toast', 'main-nav', 'account', 'results', 'filter-form', 'workspace-body'];
const nodes = Object.fromEntries(elementIds.map(id => [`#${id}`, {innerHTML: ''}]));
nodes['.skip-link'] = {addEventListener() {}};

for (const node of Object.values(nodes)) {
  node.classList = {toggle() {}};
  node.querySelector = () => null;
  node.querySelectorAll = () => [];
  node.focus = () => {};
}

let mainHtml = '';
Object.defineProperty(nodes['#main'], 'innerHTML', {
  get() {
    return mainHtml;
  },
  set(value) {
    mainHtml = value;
    nodes['#workspace-body'].innerHTML = '';
    nodes['#results'].innerHTML = '';
  },
});
const dialog = nodes['#dialog'];
dialog.showModal = () => { dialog.open = true; };
dialog.close = () => { dialog.open = false; };

Object.defineProperty(nodes['#workspace-body'], 'parentElement', {
  get() {
    const section = mainHtml.match(/data-section="([^"]*)"/)?.[1];
    return {dataset: {section}};
  },
});

let hash = '';
const observed = [];
const sandbox = {
  document: {
    querySelector: selector => nodes[selector] ?? null,
    querySelectorAll: () => [],
    addEventListener: (type, handler) => events.set(type, handler),
  },
  window: {
    scrollTo() {},
    location: {
      get hash() {
        return hash;
      },
      set hash(route) {
        hash = route;
        events.get('hashchange')?.();
      },
    },
    addEventListener: (type, handler) => events.set(type, handler),
  },
  async fetch(path, options = {}) {
    let url = new URL(path, origin);
    let response;
    do {
      const cookie = [...cookies].map(([name, value]) => `${name}=${value}`).join('; ');
      const headers = {...options.headers, cookie};
      response = await fetch(url, {...options, headers, redirect: 'manual'});
      observed.push([options.method ?? 'GET', url.pathname, response.status]);
      for (const header of response.headers.getSetCookie()) {
        const field = header.split(';', 1)[0];
        const separator = field.indexOf('=');
        const name = field.slice(0, separator);
        const value = field.slice(separator + 1);
        if (value) cookies.set(name, value);
        else cookies.delete(name);
      }
      if (response.status !== 302) return response;
      url = new URL(response.headers.get('location'), url);
    } while (true);
  },
  FormData: class {
    constructor(form) {
      this.form = form;
    }

    entries() {
      return Object.entries(this.form.values);
    }
  },
  URLSearchParams,
  Date,
  Intl,
  setTimeout() {},
  clearTimeout() {},
  console,
};

const app = readFileSync(join(__dirname, 'static', 'app.js'), 'utf8');
const context = createContext(sandbox);
runInContext(app, context, {filename: 'app.js'});

const main = () => nodes['#main'].innerHTML;
const results = () => nodes['#results'].innerHTML;
const workspace = () => nodes['#workspace-body'].innerHTML;
const account = () => nodes['#account'].innerHTML;

async function waitForText(read, pattern) {
  for (let attempts = 0; attempts < 100; attempts += 1) {
    if (pattern.test(read())) return;
    await new Promise(resolve => setTimeout(resolve, 20));
  }
  assert.match(read(), pattern);
}

async function click(action, id = '') {
  const button = {dataset: {action, id: String(id)}};
  await events.get('click')({target: {closest: () => button}});
}

async function submit(submitType, values, properties = {}) {
  const attributes = new Map();
  const output = {textContent: ''};
  const submitButton = {};
  const form = {
    id: submitType === 'filter' ? 'filter-form' : '',
    getAttribute: key => attributes.get(key),
    setAttribute: (key, value) => attributes.set(key, value),
    removeAttribute: key => attributes.delete(key),
    querySelector: selector => selector === '.form-error' ? output : submitButton,
    dataset: {submit: submitType, ...properties},
    values,
  };
  await events.get('submit')({target: form, preventDefault() {}});
  assert.equal(output.textContent, '');
}

function navigate(route) {
  sandbox.window.location.hash = route;
}

async function student() {
  const response = await sandbox.fetch('/oidc/start?account=student1');
  assert.equal(response.status, 200);
  await runInContext('render(true)', context);
  await waitForText(account, /Leen Ahmad/);
}

const isoDay = offset => new Date(Date.now() + offset * 86_400_000).toISOString().slice(0, 10);
const appMessage = 'Synthetic Elm tenancy application.';
const repairMessage = 'The faucet leaks in the synthetic accommodation.';
async function test() {
  await waitForText(main,/Find a room/);
  await waitForText(results,/6 rooms found/);
  for (const asset of ['/style.css','/app.js','/assets/hero.webp',...Array.from(results().matchAll(/<img src="([^"]+)"/g), match=>match[1])]) {
    const response = await sandbox.fetch(asset);
    assert.equal(response.status,200,asset);
  }
  await submit('filter',{area:'University Street',max_rent:'170',room_type:'Single',facility:'Desk',available:isoDay(0)});
  assert.match(results(),/1 room found/);
  assert.match(results(),/The Olive Room/);
  await click('map');
  assert.match(results(),/aria-label="Listing coordinate plot"/);
  await click('listing',1);
  assert.match(dialog.innerHTML,/The Olive Room/);
  assert.match(dialog.innerHTML,/www\.openstreetmap\.org/);
  await click('close-dialog');
  await click('grid');
  await click('reset');
  assert.match(results(),/6 rooms found/);
  console.log('Public landing renders six listings; actual image/script/CSS URLs, combined filter, map and listing details verified');
  await click('signin');
  assert.match(dialog.innerHTML,/\/oidc\/start\?account=student1/);
  await student();
  await click('apply',1);
  assert.match(dialog.innerHTML,/Apply for The Olive Room/);
  await submit('apply',{start_date:isoDay(0),end_date:isoDay(14),message:appMessage},{id:'1'});
  await waitForText(workspace,/Synthetic Elm tenancy application/);
  assert.match(workspace(), />Pending</);
  await click('logout');
  await click('demo','landlord');
  await waitForText(account,/Nour Haddad/);
  navigate('#workspace/applications');
  await waitForText(workspace,/Synthetic Elm tenancy application/);
  const id = workspace().match(/data-action="application-accepted" data-id="(\d+)"/)[1];
  await click('application-accepted',id);
  await submit('application-decision',{}, {id,decision:'accepted'});
  await waitForText(workspace,/>Accepted</);
  navigate('#workspace/tenancies');
  await waitForText(workspace,/<dt>Starts<\/dt>/);
  console.log('Student test-identity sign-in, application, landlord login and acceptance, and tenancy record verified');
  await click('logout');
  await student();
  navigate('#workspace/notifications');
  await waitForText(workspace,/Application accepted/);
  navigate('#workspace/repairs');
  await waitForText(workspace,/Report a repair/);
  await click('new-repair');
  assert.match(dialog.innerHTML,/The Olive Room/);
  const tenancy = dialog.innerHTML.match(/<option value="(\d+)"[^>]*>The Olive Room/)[1];
  await submit('new-repair',{tenancy_id:tenancy,category:'plumbing',urgency:'routine',description:repairMessage});
  await waitForText(workspace,/The faucet leaks/);
  assert.match(workspace(),/>Reported</);
  console.log('Student notification and repair submission verified');
  const repairResponse = await (await sandbox.fetch('/api/repairs')).json();
  const repairId = String(repairResponse.repairs[0].id);
  await click('logout');
  await click('demo','landlord');
  navigate('#workspace/repairs');
  await waitForText(workspace,/Schedule visit/);
  await click('repair-schedule',repairId);
  await submit('repair-action',{scheduled_at:isoDay(1)+'T10:00',contractor:'Demo Contractor'},{id:repairId,actionName:'schedule'});
  await waitForText(workspace,/>Scheduled</);
  await click('repair-start',repairId);
  await submit('repair-action',{}, {id:repairId,actionName:'start'});
  await waitForText(workspace,/>In Repair</);
  await click('repair-close',repairId);
  await submit('repair-action',{note:'Changed the faucet washer.'},{id:repairId,actionName:'close'});
  await waitForText(workspace,/Awaiting tenant confirmation/);
  await click('logout');
  await student();
  navigate('#workspace/repairs');
  await waitForText(workspace,/Confirm fix/);
  await click('repair-confirm',repairId);
  await submit('repair-action',{}, {id:repairId,actionName:'confirm'});
  await waitForText(workspace,/>Resolved</);
  console.log('Landlord schedule, start and closure proposal, and student resolution verified');
  await click('logout');
  await click('demo','office');
  await waitForText(account,/Housing Office/);
  await waitForText(workspace,/Average monthly rent by area/);
  assert.match(workspace(),/Vacant rooms<\/div><strong class="stat-value">5</);
  assert.match(workspace(),/Closed repairs<\/div><strong class="stat-value">1</);
  await submit('dashboard-filter',{month:isoDay(0).slice(0,7),landlord_id:'1'});
  await waitForText(workspace,/value="1" selected>Nour Haddad/);
  assert.match(workspace(),/Repair performance by landlord/);
  assert.ok(observed.some(([method,path,status]) => method==='GET' && path==='/api/dashboard' && status===200));
  assert.ok(observed.every(([, ,status]) => status < 400),JSON.stringify(observed.filter(([, ,status])=>status>=400)));
  console.log('Housing office statistics and filtered dashboard verified; all '+observed.length+' HTTP responses successful');
}
test().catch(error => {
  console.error(error);
  console.error(JSON.stringify(observed));
  process.exitCode = 1;
});
