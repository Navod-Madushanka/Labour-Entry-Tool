// Time cards, the EPF No. in one step: when the page opens, every open workbook's cards are
// checked by themselves; cards that do not look the EPF number up are named in one banner with
// one button, "Fix all N", which fixes only those (each in its own workbook); then a ✓ line with
// Undo. All right: no banner. The server's answers are faked in the shape of the workbooks seen
// (live Excel cannot run on Linux). Made-up data:
//   cd backend && python ../scripts/demo_two_books.py      (fresh server)
//   node e2e/timecards-epf-all.cjs [screenshot-dir]
const { chromium } = require("playwright");
const BASE = process.env.BASE_URL || "http://127.0.0.1:8012/";
const SHOTS = process.argv[2];
const LOOKUP = (c) => "=IFERROR(VLOOKUP($" + c[0] + "$" + c.slice(1) + ",'Labour Detail'!$A$3:$H$502,8,0),\"\")";
(async () => {
  const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 1366, height: 900 } });
  const errs = []; p.on("pageerror", (e) => errs.push(e.message)); p.on("dialog", (d) => d.accept());
  const books = {
    "Labour Entry Sheet November 2026 - Company.xlsb": {
      "Time Card (Internal)": { cell: "E8", epf: "G1", now: "=E8" },
      "Time Card (External)": { cell: "D8", epf: "D1", now: null },
    },
    "Labour Entry Sheet November 2026 - Supply.xlsb": {
      "Time Card (Internal)": { cell: "E8", epf: "G1", now: LOOKUP("E8") },
    },
  };
  const calls = [];
  let fail = false; // Excel does not keep the formula (the server says so)
  const card = (sheet, c) => {
    const ok = c.now === LOOKUP(c.cell);
    return { sheet, cell: c.cell, current: null, practice: false, note: null, epf: { cell: c.epf, now: c.now, ok, fix: ok ? null : LOOKUP(c.cell) } };
  };
  await p.route("**/api/timecards/epf/all", (r) => {
    if (r.request().method() === "GET") {
      const out = Object.entries(books).map(([workbook, cards]) => ({ workbook, practice: false, note: null, sheets: Object.entries(cards).map(([s, c]) => card(s, c)) }));
      return r.fulfill({ contentType: "application/json", body: JSON.stringify(out) });
    }
    const { items } = JSON.parse(r.request().postData());
    if (fail) return r.fulfill({ contentType: "application/json", body: JSON.stringify(items.map((it) => ({ workbook: it.workbook, sheet: it.sheet, fixed: null, error: "Excel did not keep the lookup in G1: it now holds =E8." }))) });
    const res = items.map((it) => {
      calls.push((it.undo ? "undo " : "fix ") + it.workbook.split(" - ")[1] + " " + it.sheet);
      const c = books[it.workbook][it.sheet];
      if (it.undo) { c.now = it.undo.before; return { workbook: it.workbook, sheet: it.sheet, fixed: null, error: null }; }
      const before = c.now; c.now = LOOKUP(c.cell);
      return { workbook: it.workbook, sheet: it.sheet, fixed: { sheet: it.sheet, cell: c.epf, before, now: c.now }, error: null };
    });
    return r.fulfill({ contentType: "application/json", body: JSON.stringify(res) });
  });
  await p.goto(BASE);
  await p.evaluate(() => localStorage.setItem("labour.user", "Tester")); await p.reload();
  await p.waitForSelector("#worker");
  await p.getByRole("link", { name: "Time cards" }).click();
  const banner = p.locator(".tc-epf-all");
  await banner.waitFor(); // checked by itself, no button to press first
  console.log("banner:", (await banner.innerText()).replace(/\s+/g, " "));
  if (!/2 time cards/.test(await banner.innerText())) throw new Error("names the two wrong cards");
  if (SHOTS) await banner.screenshot({ path: SHOTS + "/timecards-epf-all.png" });
  await banner.getByRole("button", { name: "Fix all 2" }).click();
  const ok = p.locator(".tc-epf-done");
  await ok.waitFor();
  console.log("after:", (await ok.innerText()).replace(/\s+/g, " "), "| banner gone:", (await banner.count()) === 0);
  if (await banner.count()) throw new Error("no banner once fixed");
  await ok.getByRole("button", { name: "Undo" }).click();
  await banner.waitFor();
  console.log("requests:", calls.join(", "));
  if (calls.join() !== "fix Company.xlsb Time Card (Internal),fix Company.xlsb Time Card (External),undo Company.xlsb Time Card (Internal),undo Company.xlsb Time Card (External)") throw new Error("only Company's two cards, fixed then undone");
  // all right: nothing shown
  for (const cards of Object.values(books)) for (const c of Object.values(cards)) c.now = LOOKUP(c.cell);
  await p.reload(); await p.waitForSelector(".timecards"); // back on Time cards
  await p.waitForTimeout(1500);
  console.log("all right: banner shown:", await banner.count());
  if (await banner.count()) throw new Error("no banner when all are right");
  // a fix that does not take: never silent
  books["Labour Entry Sheet November 2026 - Company.xlsb"]["Time Card (Internal)"].now = "=E8";
  fail = true;
  await p.reload(); await p.waitForSelector(".timecards");
  await banner.getByRole("button", { name: "Fix it" }).click();
  const why = banner.locator('[role="alert"].error-text');
  await why.waitFor();
  console.log("not taken:", (await why.innerText()).replace(/\s+/g, " "));
  if (!/Not fixed: .*did not keep the lookup in G1/.test(await why.innerText())) throw new Error("says why");
  if (errs.length) throw new Error(errs.join("\n"));
  await b.close();
  console.log("timecards-epf-all e2e: ok");
})().catch((e) => { console.error(e); process.exit(1); });
