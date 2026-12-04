// Time cards: a card whose EPF No. is not looked up from Labour Detail (seen: Internal had =E8,
// the calling name; External had no formula) is flagged, with "Fix the EPF formula" for that card
// only and Undo; a card that is fine just shows ✓. The server's answers are faked in the shape of
// that workbook (live Excel cannot run on Linux). Made-up data:
//   cd backend && python ../scripts/demo_two_books.py      (fresh server)
//   node e2e/timecards-epf.cjs [screenshot-dir]
const { chromium } = require("playwright");
const BASE = process.env.BASE_URL || "http://127.0.0.1:8012/";
const SHOTS = process.argv[2];
const LOOKUP = (c) => "=IFERROR(VLOOKUP($" + c[0] + "$" + c.slice(1) + ",'Labour Detail'!$A$3:$H$502,8,0),\"\")";
(async () => {
  const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 1366, height: 900 } });
  const errs = []; p.on("pageerror", (e) => errs.push(e.message));
  const cards = {
    "Time Card (Internal)": { cell: "E8", epf: { cell: "G1", now: "=E8" } },
    "Time Card (External)": { cell: "D8", epf: { cell: "D1", now: null } },
  };
  const fixes = [];
  const listed = () => Object.entries(cards).map(([sheet, c]) => {
    const ok = c.epf.now === LOOKUP(c.cell);
    return { sheet, cell: c.cell, current: null, practice: false, note: null, epf: { cell: c.epf.cell, now: c.epf.now, ok, fix: ok ? null : LOOKUP(c.cell) } };
  });
  await p.route("**/api/timecards", (r) => r.fulfill({ contentType: "application/json", body: JSON.stringify(listed()) }));
  await p.route("**/api/timecards/epf", (r) => {
    const body = JSON.parse(r.request().postData());
    fixes.push((body.undo ? "undo " : "fix ") + body.sheet);
    const c = cards[body.sheet];
    if (body.undo) { c.epf.now = body.undo.before; return r.fulfill({ contentType: "application/json", body: "null" }); }
    const before = c.epf.now; c.epf.now = LOOKUP(c.cell);
    return r.fulfill({ contentType: "application/json", body: JSON.stringify({ sheet: body.sheet, cell: c.epf.cell, before, now: c.epf.now }) });
  });
  await p.goto(BASE);
  await p.evaluate(() => localStorage.setItem("labour.user", "Tester")); await p.reload();
  await p.waitForSelector("#worker");
  await p.getByRole("link", { name: "Time cards" }).click();
  const warn = p.locator(".tc-epf.banner");
  await warn.waitFor();
  const text = (await warn.innerText()).replace(/\s+/g, " ");
  console.log("Internal:", text.slice(0, 150));
  if (!/G1 holds =E8 \(the calling name, not the EPF number\)/.test(text)) throw new Error("says what G1 holds");
  if (SHOTS) await p.locator(".tc-config").screenshot({ path: SHOTS + "/timecards-epf.png" });
  await warn.getByRole("button", { name: "Fix the EPF formula" }).click();
  await p.locator(".tc-epf.ok-text").waitFor();
  console.log("after fix:", (await p.locator(".tc-epf.ok-text").innerText()).replace(/\s+/g, " "));
  // External: still flagged on its own (the fix was for Internal only)
  await p.locator("#tc-sheet").selectOption("Time Card (External)");
  const ext = (await p.locator(".tc-epf.banner").innerText()).replace(/\s+/g, " ");
  console.log("External:", ext.slice(0, 90));
  if (!/D1 is empty/.test(ext)) throw new Error("External: D1 empty");
  // Undo on Internal
  await p.locator("#tc-sheet").selectOption("Time Card (Internal)");
  await p.locator(".tc-epf.ok-text").getByRole("button", { name: "Undo" }).click();
  await p.locator(".tc-epf.banner").waitFor();
  console.log("requests:", fixes.join(", "));
  if (fixes.join() !== "fix Time Card (Internal),undo Time Card (Internal)") throw new Error("one fix, one undo, Internal only");
  if (errs.length) throw new Error(errs.join("\n"));
  await b.close();
  console.log("timecards-epf e2e: ok");
})().catch((e) => { console.error(e); process.exit(1); });
