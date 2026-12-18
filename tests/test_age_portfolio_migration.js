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
  let depth = 0;
  let quote = null;
  let escaped = false;
  for (let i = open; i < source.length; i += 1) {
    const ch = source[i];
    if (quote) {
      if (escaped) escaped = false;
      else if (ch === "\\") escaped = true;
      else if (ch === quote) quote = null;
      continue;
    }
    if (ch === "\"" || ch === "'" || ch === "`") {
      quote = ch;
      continue;
    }
    if (ch === "{") depth += 1;
    if (ch === "}") {
      depth -= 1;
      if (depth === 0) return source.slice(start, i + 1);
    }
  }
  throw new Error(`Unclosed function: ${name}`);
}

const symbols = Array.from({ length: 35 }, (_, i) => `SYM${String(i + 1).padStart(2, "0")}`);
const official = symbols.map((symbol, i) => ({
  symbol, value: (i + 1) * 1000, profit: (i + 1) * 100,
  profitPct: i + 1, dailyPct: 0.5,
}));
const planFunction = extractFunction("buildOfficialPortfolioMigrationPlan");
const runPlan = (data) => {
  const context = { BASE: official, data, Set, Map, Array, Number };
  return vm.runInNewContext(`(${planFunction})()`, context);
};

test("clean 35-symbol portfolio has no migration differences", () => {
  const result = runPlan(official.map((item) => ({ ...item })));
  assert.equal(result.blocked, false);
  assert.equal(result.changedSymbols, 0);
  assert.equal(result.changedFields, 0);
});

test("legacy 35-symbol portfolio reports numeric differences accurately", () => {
  const legacy = official.map((item) => ({ ...item }));
  legacy[0].value += 25;
  legacy[1].profit -= 50;
  const result = runPlan(legacy);
  assert.equal(result.blocked, false);
  assert.equal(result.changedSymbols, 2);
  assert.equal(result.changedFields, 2);
  assert.equal(
    JSON.stringify(result.differences.map((item) => [item.symbol, item.fields])),
    JSON.stringify([[symbols[0], ["value"]], [symbols[1], ["profit"]]]),
  );
});

test("missing, duplicate, or extra symbols block migration", () => {
  const missing = official.slice(1).map((item) => ({ ...item }));
  const duplicate = official.map((item) => ({ ...item }));
  duplicate[34].symbol = duplicate[33].symbol;
  const extra = official.map((item) => ({ ...item }));
  extra[34].symbol = "NOT_OFFICIAL";
  for (const invalid of [missing, duplicate, extra]) {
    assert.equal(runPlan(invalid).blocked, true);
  }
});

test("migration prompt is limited to legacy browsers without the version marker", () => {
  const dialog = extractFunction("showOfficialPortfolioMigration");
  assert.match(source, /const hadStoredPortfolio=localStorage\.getItem\("agePortfolioData"\)!==null/);
  assert.match(dialog, /if\(!hadStoredPortfolio\|\|localStorage\.getItem\("agePortfolioMigrationVersion"\)===AGE_PORTFOLIO_MIGRATION_V1\)return/);
});

test("snapshot write precedes portfolio mutation and persist; failure aborts", () => {
  const dialog = extractFunction("showOfficialPortfolioMigration");
  const snapshotWrite = dialog.indexOf('localStorage.setItem(backupKey,JSON.stringify');
  const mutation = dialog.indexOf("data=BASE.map");
  const persist = dialog.indexOf("persist()");
  assert.ok(snapshotWrite >= 0 && snapshotWrite < mutation);
  assert.ok(mutation < persist);
  assert.match(dialog, /catch\(error\)\{alert\([\s\S]*?return\}/);
});

test("manual annotations are preserved while official fields replace legacy values", () => {
  const dialog = extractFunction("showOfficialPortfolioMigration");
  assert.match(dialog, /const merged=\{\.\.\.old,\.\.\.official\}/);
  assert.match(dialog, /for\(const key of AGE_PORTFOLIO_PRESERVE_FIELDS\)if\(old\[key\]!==undefined\)merged\[key\]=old\[key\]/);
  assert.match(source, /const AGE_PORTFOLIO_PRESERVE_FIELDS=\["fundamental","technical","alert","event","analysis","profitTrend","debtTrend","salesTrend"\]/);
  assert.doesNotMatch(dialog, /stockHoldings\s*=/);
});

test("localStorage backup restore validates keys and confirms before writes", () => {
  const start = source.indexOf('const importLegacyHandler=$("importFile").onchange;');
  const end = source.indexOf('const loadDigitalWithStaleNotice=', start);
  assert.ok(start >= 0 && end > start);
  const handler = source.slice(start, end);
  assert.match(handler, /backup\.format==="age-local-backup"/);
  assert.match(handler, /\^age\[A-Za-z0-9\]\+\$/);
  const confirmAt = handler.indexOf("if(!confirm(message))return");
  const writeAt = handler.indexOf("localStorage.setItem(key,value)");
  const reloadAt = handler.indexOf("location.reload()");
  assert.ok(confirmAt >= 0 && confirmAt < writeAt && writeAt < reloadAt);
  assert.match(handler, /finally\{event\.target\.value=""\}/);
});

test("legacy JSON restore validates the exact official symbol set and confirms first", () => {
  const start = source.indexOf('const importLegacyHandler=$("importFile").onchange;');
  const end = source.indexOf('const loadDigitalWithStaleNotice=', start);
  const handler = source.slice(start, end);
  const legacyBranch = handler.slice(handler.indexOf("Array.isArray(backup.data)"));
  assert.match(legacyBranch, /backup\.data\.length===35/);
  assert.match(legacyBranch, /unique\.size!==35/);
  assert.match(legacyBranch, /BASE\.some\(x=>!unique\.has\(x\.symbol\)\)/);
  assert.ok(legacyBranch.indexOf("if(!confirm(message))return") < legacyBranch.indexOf("await importLegacyHandler(event)"));
});
