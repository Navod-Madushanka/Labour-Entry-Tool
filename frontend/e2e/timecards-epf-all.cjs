// Time cards, EPF No. on every open workbook: check lists each workbook's cards (wrong, right,
// practice), "Fix N cards" fixes only the wrong ones (each in its own workbook), Undo all puts
// them back. The server's answers are faked in the shape of the workbooks seen (live Excel cannot
// run on Linux). Made-up data:
//   cd backend && python ../scripts/demo_two_books.py      (fresh server)
//   node e2e/timecards-epf-all.cjs [screenshot-dir]
const { chromium } = require("playwright");
const BASE = process.env.BASE_URL || "http://127.0.0.1:8012/";
const SHOTS = process.argv[2];
const LOOKUP = (c) => "=IFERROR(VLOOKUP($" + c[0] + "$" + c.slice(1) + ",'Labour Detail'!$A$3:$H$502,8,0),\"\")";
(async () => {
  const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 1366, height: 1000 } });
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
  const card = (sheet, c) => {
    const ok = c.now === LOOKUP(c.cell);
    return { sheet, cell: c.cell, current: null, practice: false, note: null, epf: { cell: c.epf, now: c.now, ok, fix: ok ? null : LOOKUP(c.cell) } };
  };
  await p.route("**/api/timecards/epf/all", (r) => {
    if (r.request().method() === "GET") {
      const out = Object.entries(books).map(([workbook, cards]) => ({ workbook, practice: false, note: null, sheets: Object.entries(cards).map(([s, c]) => card(s, c)) }));
      out.push({ workbook: "Labour Entry Sheet October 2026 - DEMO A.json", practice: true, sheets: [], note: "Practice copy: not checked." });
      return r.fulfill({ contentType: "application/json", body: JSON.stringify(out) });
    }
    const { items } = JSON.parse(r.request().postData());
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
  const box = p.locator(".tc-epf-all");
  await box.getByRole("button", { name: "Check every open workbook" }).click();
  await box.locator(".tc-epf-table tbody tr").first().waitFor();
  const rows = (await box.locator(".tc-epf-table tbody tr").allInnerTexts()).map((t) => t.replace(/\s+/g, " ").trim());
  console.log("checked:\n  " + rows.join("\n  "));
  if (rows.length !== 4) throw new Error("3 cards and the practice copy");
  if (SHOTS) await box.screenshot({ path: SHOTS + "/timecards-epf-all.png" });
  await box.getByRole("button", { name: "Fix 2 cards" }).click();
  await box.getByRole("button", { name: "Undo all" }).waitFor();
  const after = (await box.locator(".tc-epf-table tbody tr").allInnerTexts()).filter((t) => /From Labour Detail/.test(t)).length;
  console.log("after fix:", after, "cards from Labour Detail |", (await box.locator(".actions").innerText()).replace(/\s+/g, " "));
  if (after !== 3) throw new Error("all three right now");
  await box.getByRole("button", { name: "Undo all" }).click();
  await box.getByText("Put back as they were.").waitFor();
  console.log("requests:", calls.join(", "));
  if (calls.join() !== "fix Company.xlsb Time Card (Internal),fix Company.xlsb Time Card (External),undo Company.xlsb Time Card (Internal),undo Company.xlsb Time Card (External)") throw new Error("only Company's two cards, fixed then undone");
  if (!(await box.getByRole("button", { name: "Fix 2 cards" }).count())) throw new Error("back to 2 to fix");
  if (errs.length) throw new Error(errs.join("\n"));
  await b.close();
  console.log("timecards-epf-all e2e: ok");
})().catch((e) => { console.error(e); process.exit(1); });
