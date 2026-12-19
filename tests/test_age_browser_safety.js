const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");

const source = fs.readFileSync("index.html", "utf8");

function extractFunction(name) {
  const marker = `function ${name}(`;
  const start = source.indexOf(marker);
  assert.notEqual(start, -1, `Missing function: ${name}`);
  const open = source.indexOf("{", start);
  let depth = 0, quote = null, escaped = false;
  for (let i = open; i < source.length; i += 1) {
    const ch = source[i];
    if (quote) {
      if (escaped) escaped = false;
      else if (ch === "\\") escaped = true;
      else if (ch === quote) quote = null;
      continue;
    }
    if (ch === "\"" || ch === "'" || ch === "`") { quote = ch; continue; }
    if (ch === "{") depth += 1;
    if (ch === "}" && --depth === 0) return source.slice(start, i + 1);
  }
  throw new Error(`Unclosed function: ${name}`);
}

const baseStart = source.indexOf("const BASE=");
const totalStart = source.indexOf("const TOTAL=", baseStart);
const baseEnd = source.lastIndexOf(";", totalStart);
assert.ok(baseStart >= 0 && baseEnd > baseStart, "Official BASE declaration must exist");
const BASE = vm.runInNewContext(source.slice(baseStart + "const BASE=".length, baseEnd));
const MIGRATION_VERSION = "2026-12-19-v1";
const BACKUP_KEY = "agePortfolioPreMigrationBackup_20261219_v1";
const migrationSource = [
  `const AGE_PORTFOLIO_MIGRATION_V1="${MIGRATION_VERSION}";`,
  'const AGE_PORTFOLIO_PRESERVE_FIELDS=["fundamental","technical","alert","event","analysis","profitTrend","debtTrend","salesTrend"];',
  extractFunction("buildOfficialPortfolioMigrationPlan"),
  extractFunction("showOfficialPortfolioMigration"),
].join(String.fromCharCode(10));

function makeStorage(initial = {}, { failOnKey = null } = {}) {
  const values = new Map(Object.entries(initial));
  const writes = [];
  const storage = {
    values, writes,
    getItem(key) { return values.has(key) ? values.get(key) : null; },
    setItem(key, value) {
      writes.push([key, String(value)]);
      if (key === failOnKey) throw new Error("quota exceeded");
      values.set(key, String(value));
      Object.defineProperty(storage, key, { value: String(value), writable: true, configurable: true, enumerable: true });
    },
    removeItem(key) { values.delete(key); delete storage[key]; },
    key(index) { return [...values.keys()][index] ?? null; },
    get length() { return values.size; },
  };
  for (const [key, value] of values) Object.defineProperty(storage, key, { value, writable: true, configurable: true, enumerable: true });
  return storage;
}

function makeNode(tag) {
  const listeners = {};
  return {
    tag, children: [], listeners, style: {}, attributes: {}, className: "",
    textContent: "", disabled: false, removed: false,
    append(...items) { this.children.push(...items); },
    appendChild(item) { this.children.push(item); return item; },
    setAttribute(key, value) { this.attributes[key] = value; },
    addEventListener(name, fn) { (listeners[name] ||= []).push(fn); },
    remove() { this.removed = true; },
    showModal() { this.open = true; },
    close() {
      this.open = false;
      for (const fn of listeners.close || []) fn();
    },
    click() { for (const fn of listeners.click || []) fn(); },
  };
}

function migrationHarness({ stored = true, marker = null, failOnKey = null, invalid = false } = {}) {
  const legacy = BASE.map((x) => ({ ...x, value: x.value + 1, analysis: "یادداشت دستی", technical: "صعودی" }));
  if (invalid) legacy.pop();
  const initial = {
    agePortfolioData: JSON.stringify(legacy),
    ageStockHoldings: JSON.stringify({ عیار: 12345 }),
    agePortfolioReports: JSON.stringify([{ title: "گزارش موجود" }]),
  };
  if (!stored) delete initial.agePortfolioData;
  if (marker) initial.agePortfolioMigrationVersion = marker;
  const localStorage = makeStorage(initial, { failOnKey });
  const nodes = [];
  const document = {
    head: makeNode("head"), body: makeNode("body"),
    createElement(tag) { const node = makeNode(tag); nodes.push(node); return node; },
  };
  const alerts = [], renders = [];
  const context = {
    BASE, data: legacy, hadStoredPortfolio: stored, localStorage, document,
    alert: (message) => alerts.push(message),
    render: () => renders.push(true),
    persist() { localStorage.setItem("agePortfolioData", JSON.stringify(context.data)); },
    Map, Set, Array, Number, Object, JSON, Date,
  };
  vm.createContext(context);
  vm.runInContext(migrationSource, context);
  return { context, localStorage, nodes, alerts, renders, legacy };
}

function dialogOf(h) { return h.nodes.find((node) => node.tag === "dialog"); }
function buttonsOf(dialog) {
  const actions = dialog.children.find((node) => node.className === "migration-actions");
  return actions.children;
}

test("fresh browser does not show migration dialog", () => {
  const h = migrationHarness({ stored: false });
  h.context.showOfficialPortfolioMigration();
  assert.equal(dialogOf(h), undefined);
  assert.equal(h.localStorage.getItem("agePortfolioMigrationVersion"), null);
});

test("already migrated browser does not show the dialog again", () => {
  const h = migrationHarness({ marker: MIGRATION_VERSION });
  h.context.showOfficialPortfolioMigration();
  assert.equal(dialogOf(h), undefined);
});

test("invalid stored portfolio shows a blocked preview and disables approval", () => {
  const h = migrationHarness({ invalid: true });
  h.context.showOfficialPortfolioMigration();
  const dialog = dialogOf(h);
  assert.ok(dialog?.open);
  const [, apply] = buttonsOf(dialog);
  assert.equal(apply.disabled, true);
  assert.equal(h.localStorage.getItem(BACKUP_KEY), null);
  assert.equal(h.localStorage.getItem("agePortfolioMigrationVersion"), null);
});

test("canceling migration closes preview without changing stored data or marker", () => {
  const h = migrationHarness();
  const before = h.localStorage.getItem("agePortfolioData");
  h.context.showOfficialPortfolioMigration();
  const [cancel] = buttonsOf(dialogOf(h));
  cancel.click();
  assert.equal(h.localStorage.getItem("agePortfolioData"), before);
  assert.equal(h.localStorage.getItem(BACKUP_KEY), null);
  assert.equal(h.localStorage.getItem("agePortfolioMigrationVersion"), null);
  assert.equal(h.renders.length, 0);
});

test("approving migration snapshots first, applies official values and preserves user data", () => {
  const h = migrationHarness();
  const before = h.localStorage.getItem("agePortfolioData");
  let snapshotSawOriginal = false;
  const originalSet = h.localStorage.setItem.bind(h.localStorage);
  h.localStorage.setItem = (key, value) => {
    if (key === BACKUP_KEY) snapshotSawOriginal = h.localStorage.getItem("agePortfolioData") === before;
    return originalSet(key, value);
  };
  h.context.showOfficialPortfolioMigration();
  const [, apply] = buttonsOf(dialogOf(h));
  apply.click();
  assert.equal(snapshotSawOriginal, true, "snapshot must be written before portfolio mutation");
  const migrated = JSON.parse(h.localStorage.getItem("agePortfolioData"));
  assert.equal(migrated.length, 35);
  assert.equal(migrated.find((x) => x.symbol === "عیار").value, BASE.find((x) => x.symbol === "عیار").value);
  assert.equal(migrated.find((x) => x.symbol === "عیار").analysis, "یادداشت دستی");
  assert.equal(migrated.find((x) => x.symbol === "عیار").technical, "صعودی");
  assert.equal(h.localStorage.getItem("ageStockHoldings"), JSON.stringify({ عیار: 12345 }));
  assert.equal(h.localStorage.getItem("agePortfolioReports"), JSON.stringify([{ title: "گزارش موجود" }]));
  assert.equal(h.localStorage.getItem("agePortfolioMigrationVersion"), MIGRATION_VERSION);
  const backup = JSON.parse(h.localStorage.getItem(BACKUP_KEY));
  assert.equal(backup.localStorage.agePortfolioData, before);
  assert.equal(h.renders.length, 1);
});

test("snapshot quota failure aborts migration without changing portfolio or marker", () => {
  const h = migrationHarness({ failOnKey: BACKUP_KEY });
  const before = h.localStorage.getItem("agePortfolioData");
  h.context.showOfficialPortfolioMigration();
  const [, apply] = buttonsOf(dialogOf(h));
  apply.click();
  assert.equal(h.localStorage.getItem("agePortfolioData"), before);
  assert.equal(h.localStorage.getItem("agePortfolioMigrationVersion"), null);
  assert.equal(h.renders.length, 0);
  assert.match(h.alerts[0], /quota exceeded/);
});

function restoreHarness({ initial = { agePortfolioData: "current", ageKeep: "yes" }, confirmValue = false, failOnKey = null } = {}) {
  const localStorage = makeStorage(initial, { failOnKey });
  const alerts = [], confirms = [], reloads = [], delegated = [];
  const importElement = { onchange: (event) => { delegated.push(event); } };
  const exportElement = {};
  const $ = (id) => {
    if (id === "importFile") return importElement;
    if (id === "exportJson") return exportElement;
    throw new Error("Unexpected selector: " + id);
  };
  const start = source.indexOf('const importLegacyHandler=$("importFile").onchange;');
  const end = source.indexOf("const loadDigitalWithStaleNotice=", start);
  assert.ok(start >= 0 && end > start, "backup import wrapper must exist");
  const wrapper = source.slice(start, end);
  const context = {
    $, localStorage, BASE, data: BASE.map((x) => ({ ...x })),
    confirm: (message) => { confirms.push(message); return confirmValue; },
    alert: (message) => alerts.push(message),
    location: { reload: () => reloads.push(true) },
    JSON, Array, Set, Map, Object, Number, String,
  };
  vm.createContext(context);
  vm.runInContext(wrapper, context);
  return { handler: importElement.onchange, localStorage, alerts, confirms, reloads, delegated };
}

function fileEvent(value) {
  const target = { files: [{ text: async () => JSON.stringify(value) }], value: "selected.json" };
  return { target };
}

test("canceling localStorage backup restore performs no writes and no reload", async () => {
  const h = restoreHarness({ confirmValue: false });
  const before = [...h.localStorage.values.entries()];
  const event = fileEvent({ format: "age-local-backup", localStorage: { agePortfolioData: "backup" } });
  await h.handler(event);
  assert.deepEqual([...h.localStorage.values.entries()], before);
  assert.equal(h.reloads.length, 0);
  assert.equal(event.target.value, "");
});

test("approving localStorage backup restore writes supplied keys and retains unrelated current keys", async () => {
  const h = restoreHarness({ confirmValue: true });
  const event = fileEvent({ format: "age-local-backup", localStorage: { agePortfolioData: "restored", ageNewSetting: "1" } });
  await h.handler(event);
  assert.equal(h.localStorage.getItem("agePortfolioData"), "restored");
  assert.equal(h.localStorage.getItem("ageNewSetting"), "1");
  assert.equal(h.localStorage.getItem("ageKeep"), "yes");
  assert.equal(h.reloads.length, 1);
  assert.equal(event.target.value, "");
});

test("invalid localStorage backup keys are rejected before confirmation or writes", async () => {
  const h = restoreHarness({ confirmValue: true });
  const before = [...h.localStorage.values.entries()];
  const event = fileEvent({ format: "age-local-backup", localStorage: { "not-age-key": "x" } });
  await h.handler(event);
  assert.deepEqual([...h.localStorage.values.entries()], before);
  assert.equal(h.confirms.length, 0);
  assert.equal(h.reloads.length, 0);
  assert.match(h.alerts[0], /معتبر نیست/);
});

test("canceling legacy JSON restore does not delegate to importer", async () => {
  const h = restoreHarness({ confirmValue: false });
  const event = fileEvent({ data: BASE.map((x) => ({ ...x })) });
  await h.handler(event);
  assert.equal(h.delegated.length, 0);
  assert.equal(h.reloads.length, 0);
  assert.equal(event.target.value, "");
});

test("approving valid legacy JSON restore delegates to the original importer", async () => {
  const h = restoreHarness({ confirmValue: true });
  const event = fileEvent({ data: BASE.map((x) => ({ ...x })) });
  await h.handler(event);
  assert.equal(h.delegated.length, 1);
  assert.equal(h.delegated[0], event);
  assert.equal(h.confirms.length, 1);
});

test("legacy JSON with duplicate or missing official symbols is rejected", async () => {
  const h = restoreHarness({ confirmValue: true });
  const invalid = BASE.map((x) => ({ ...x }));
  invalid[34].symbol = invalid[33].symbol;
  const event = fileEvent({ data: invalid });
  await h.handler(event);
  assert.equal(h.delegated.length, 0);
  assert.equal(h.confirms.length, 0);
  assert.match(h.alerts[0], /مطابقت ندارد/);
});

const detailSource = fs.readFileSync("detail.html", "utf8");

test("automatic ROSHA selection requires READY and explicit production authorization on dashboard and detail pages", () => {
  const guard = 'snapshot.snapshotReadiness?.status!=="READY"||snapshot.snapshotReadiness?.productionActivationAuthorized!==true';
  const dashboardStart = source.indexOf("async function loadMarketData(){");
  const dashboardEnd = source.indexOf("const DIGITAL_META=", dashboardStart);
  const dashboardSelector = source.slice(dashboardStart, dashboardEnd);
  const dashboardGuard = dashboardSelector.indexOf(guard);
  const dashboardAssignment = dashboardSelector.indexOf("selected=snapshot;");
  assert.ok(dashboardStart >= 0 && dashboardEnd > dashboardStart, "dashboard source selector must exist");
  assert.ok(dashboardGuard >= 0, "dashboard must enforce the readiness guard");
  assert.ok(dashboardAssignment > dashboardGuard, "dashboard must validate before accepting a snapshot");

  const detailGuard = 'candidate.snapshotReadiness?.status!=="READY"||candidate.snapshotReadiness?.productionActivationAuthorized!==true';
  const detailStart = detailSource.indexOf('const mode=localStorage.getItem("ageMarketApiMode")');
  const detailGuardIndex = detailSource.indexOf(detailGuard, detailStart);
  const detailAssignment = detailSource.indexOf("market=candidate;", detailStart);
  assert.ok(detailStart >= 0, "detail source selector must exist");
  assert.ok(detailGuardIndex > detailStart, "detail page must enforce the readiness guard");
  assert.ok(detailAssignment > detailGuardIndex, "detail page must validate before accepting a snapshot");
});

test("manual ROSHA selection remains independent of automatic readiness authorization", () => {
  const dashboardStart = source.indexOf("async function loadMarketData(){");
  const dashboardEnd = source.indexOf("const DIGITAL_META=", dashboardStart);
  const selector = source.slice(dashboardStart, dashboardEnd);
  assert.match(selector, /mode==="auto"&&source==="rosha"/);
  assert.match(selector, /order=mode==="auto"\?\[preferred,preferred==="brsapi"\?"rosha":"brsapi"\]:\[preferred\]/);

  const detailStart = detailSource.indexOf('const mode=localStorage.getItem("ageMarketApiMode")');
  const detailAssignment = detailSource.indexOf("market=candidate;", detailStart);
  const detailSelector = detailSource.slice(detailStart, detailAssignment + "market=candidate;".length);
  assert.match(detailSelector, /mode==="auto"&&source==="rosha"/);
  assert.match(detailSelector, /order=mode==="auto"\?\[preferred,preferred==="brsapi"\?"rosha":"brsapi"\]:\[preferred\]/);
});
