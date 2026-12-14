const test = require('node:test'), assert = require('node:assert/strict');
const fs = require('node:fs'), path = require('node:path'), vm = require('node:vm');
const source = fs.readFileSync(path.join(__dirname, '../site-shell.js'), 'utf8');
const shell = require('../site-shell.js');

test('task navigation points to the actual research pages and studio sections', () => {
  assert.deepEqual(shell.primaryLinks.map(([label]) => label), ['发现与估值', '公司研究', '组合风险', '研究复盘', '问题反馈']);
  const pages = {'/': '../../upgrade/index.html', '/analysis': '../index.html', '/studio': '../studio.html',
    '/economy': '../economy.html', '/policy': '../policy.html', '/data': '../research-data.html'};
  for (const [, href] of [...shell.primaryLinks, ...shell.secondaryLinks]) {
    const target = new URL(href, 'http://localhost');
    assert.ok(pages[target.pathname], `unknown page ${href}`);
    const html = fs.readFileSync(path.join(__dirname, pages[target.pathname]), 'utf8');
    if (target.hash) assert.ok(html.includes(`id="${target.hash.slice(1)}"`), `missing anchor ${href}`);
    if (target.searchParams.get('tab') === 'report') assert.match(html, /report-route\.js/);
  }
});

test('active tasks distinguish risk, review, feedback and saved report routes', () => {
  for (const [location, expected] of [
    ['/', '/'], ['/analysis?code=00700', '/analysis'], ['/analysis?tab=report&code=00700', '/analysis'],
    ['/studio#risk', '/studio#risk'], ['/studio#review', '/studio#review'],
    ['/studio#feedback', '/studio#feedback'], ['/studio#upgrades', '/studio#feedback'],
    ['/studio#reports', '/analysis'], ['/economy', null], ['/policy', null],
  ]) assert.equal(shell.currentTask(location), expected);
  assert.ok(shell.currentDestination('/analysis?tab=report', '/analysis?tab=report&code=00700#report-risk'));
  assert.ok(shell.currentDestination('/analysis?tab=report', '/reports?code=00700'));
  assert.equal(shell.currentDestination('/analysis?tab=report', '/analysis'), false);
  assert.equal(shell.currentDestination('/studio#review', '/studio#feedback'), false);
  assert.equal(shell.currentDestination('javascript:showPayment()', '/analysis'), false);
  assert.equal(shell.currentDestination('https://foreign.example/analysis', '/analysis'), false);
});

class Element {
  constructor(tag) { this.tag = tag; this.children = []; this.attrs = {}; this.parentElement = null; this.textContent = ''; this.values = new Set();
    this.classList = {add: value => this.values.add(value), contains: value => this.values.has(value)}; }
  set href(value) { this.attrs.href = value; } get href() { return this.attrs.href; }
  setAttribute(name, value) { this.attrs[name] = String(value); }
  getAttribute(name) { return this.attrs[name] ?? null; }
  removeAttribute(name) { delete this.attrs[name]; }
  append(...nodes) { for (const node of nodes) { node.parentElement = this; this.children.push(node); } }
  replaceChildren(...nodes) { this.children.forEach(node => node.parentElement = null); this.children = []; this.append(...nodes); }
  querySelectorAll(tag) { return this.children.flatMap(node => [...(node.tag === tag ? [node] : []), ...node.querySelectorAll(tag)]); }
  closest(tag) { for (let node = this; node; node = node.parentElement) if (node.tag === tag) return node; return null; }
}
function harness(href = 'http://localhost/analysis') {
  const body = new Element('body'), head = new Element('head'), header = new Element('header'), nav = new Element('nav');
  body.append(header); header.append(nav);
  const original = ['/analysis', '#analyze', 'javascript:showPayment()'].map(href => { const a = new Element('a'); a.href = href; nav.append(a); return a; });
  const payment = original[2]; payment.onclick = () => 'existing handler';
  const events = {}, urls = [], location = new URL(href);
  const document = {body, head, hidden: false, createElement: tag => new Element(tag),
    querySelector: query => query === '[data-idos-nav]' ? nav : null,
    getElementById: id => head.children.find(node => node.id === id), addEventListener() {}};
  const window = {addEventListener: (name, handler) => { events[name] = handler; }};
  const context = {document, window, location, URL, setInterval() {},
    fetch: async url => { urls.push(url); return {ok: true, json: async () => ({revision: 'fixture'})}; }};
  vm.runInNewContext(source, context);
  return {nav, body, head, payment, events, location, urls};
}

test('shared navigation preserves existing actions and only requests update metadata', () => {
  const h = harness();
  assert.equal(h.nav.children.length, 2);
  const links = h.nav.querySelectorAll('a');
  assert.equal(links.filter(a => a.href === '/analysis').length, 1);
  assert.ok(links.some(a => a.href === '#analyze'));
  assert.equal(links.find(a => a.href === 'javascript:showPayment()'), h.payment);
  assert.equal(h.payment.onclick(), 'existing handler');
  assert.equal(h.head.children[0].href, '/static/site-shell.css?v=20261022-tasks');
  assert.ok(h.body.classList.contains('idos-readable'));
  assert.equal(h.nav.getAttribute('aria-label'), '研究任务与工具');
  assert.deepEqual(h.urls, ['/api/app-version']);
});

test('hash and back navigation update the active task without reloading research', () => {
  const h = harness('http://localhost/studio#risk');
  const primary = h.nav.children[0].querySelectorAll('a');
  assert.equal(primary.find(a => a.getAttribute('aria-current')).href, '/studio#risk');
  h.location.hash = '#feedback'; h.events.hashchange();
  assert.equal(primary.find(a => a.getAttribute('aria-current')).href, '/studio#feedback');
  h.location.hash = '#review'; h.events.popstate();
  assert.equal(primary.find(a => a.getAttribute('aria-current')).href, '/studio#review');
  assert.deepEqual(h.urls, ['/api/app-version']);
});

function luminance(hex) {
  const rgb = hex.replace('#', '').match(/../g).map(v => parseInt(v, 16) / 255)
    .map(v => v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4);
  return rgb[0] * .2126 + rgb[1] * .7152 + rgb[2] * .0722;
}
function contrast(a, b) { const x = luminance(a), y = luminance(b); return (Math.max(x, y) + .05) / (Math.min(x, y) + .05); }
test('small text, saved links, primary controls and focus meet contrast targets', () => {
  const css = fs.readFileSync(path.join(__dirname, '../site-shell.css'), 'utf8');
  const tokens = Object.fromEntries([...css.matchAll(/--idos-([a-z-]+):\s*(#[a-f0-9]{6})/g)].map(m => [m[1], m[2]]));
  for (const background of ['#ffffff', '#f7f9fe', '#edf2fc', '#e8eefc']) {
    for (const name of ['ink', 'muted', 'link']) assert.ok(contrast(tokens[name], background) >= 4.5, `${name} on ${background}`);
    assert.ok(contrast(tokens.focus, background) >= 3, 'focus ring contrast');
  }
  assert.ok(contrast('#ffffff', tokens.primary) >= 4.5, 'primary button text');
  assert.ok(contrast(tokens['control-border'], '#ffffff') >= 3, 'control boundary');
  assert.ok(contrast('#735698', '#eeeafa') >= 4.5, 'lavender value text');
});
