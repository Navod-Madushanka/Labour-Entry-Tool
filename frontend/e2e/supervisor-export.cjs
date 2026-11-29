// Supervisors page, Export to Excel: the sheets shown (filters applied) as an .xlsx with Sheets
// (and their check), Workers, Activity lines and By supervisor. Read back with openpyxl.
// Made-up data:
//   cd backend && python ../scripts/demo_two_books.py      (fresh server)
//   node e2e/supervisor-export.cjs [screenshot-dir]
const { chromium } = require("playwright");
const { execFileSync } = require("child_process");
const path = require("path"), os = require("os");
const BASE = process.env.BASE_URL || "http://127.0.0.1:8012/";
const SHOTS = process.argv[2];
const read = (file) => JSON.parse(execFileSync("python", ["-I", "-c", `
import json, sys
from openpyxl import load_workbook
wb = load_workbook(sys.argv[1])
print(json.dumps({ws.title: [[c for c in r] for r in ws.iter_rows(values_only=True)] for ws in wb}, default=str))
`, file]).toString());
(async () => {
  const b = await chromium.launch(); const c = await b.newContext({ viewport: { width: 1366, height: 1000 }, acceptDownloads: true });
  const p = await c.newPage();
  const errs = []; p.on("pageerror", (e) => errs.push(e.message)); p.on("dialog", (d) => d.accept());
  await p.goto(BASE);
  await p.evaluate(() => { localStorage.setItem("labour.user", "Tester"); localStorage.removeItem("labour.askSupervisor"); for (const k of Object.keys(localStorage)) if (k.startsWith("labour.queue")) localStorage.removeItem(k); });
  await p.reload(); await p.waitForSelector("#worker");
  const add = async (name, out) => {
    await p.locator("#worker").fill(name); await p.keyboard.press("Enter");
    await p.keyboard.press("Control+a"); await p.keyboard.type("7"); await p.keyboard.press("Enter");
    await p.keyboard.press("Control+a"); await p.keyboard.type(out); await p.keyboard.press("Enter");
    await p.keyboard.press("Control+a"); await p.keyboard.type("03-11-00-00-P"); await p.keyboard.press("Enter"); await p.keyboard.press("Enter");
    await p.waitForFunction((n) => document.querySelector(".queue tbody")?.innerText.includes(n), name);
  };
  const push = async (sup) => {
    await p.waitForFunction(() => !document.querySelector(".push-bar button")?.disabled, null, { timeout: 20000 });
    await p.locator(".push-bar button").click();
    const dlg = p.getByRole("dialog", { name: "Whose manpower sheet is this?" }); await dlg.waitFor();
    await p.getByLabel("Supervisor", { exact: true }).fill(sup);
    await dlg.getByRole("button", { name: new RegExp(`^Push \\d+ (entry|entries) for ${sup}$`) }).click();
    await p.waitForFunction(() => !document.querySelector(".queue tbody tr"), null, { timeout: 30000 });
  };
  await p.getByRole("tab", { name: "8", exact: true }).click();
  await add("AAA-01", "19"); await add("AAA-02", "17"); await push("Kamal Perera");
  await add("AAA-03", "16"); await push("Nimal");

  await p.getByRole("link", { name: "Supervisors" }).click();
  await p.waitForSelector("table.sup-index tbody tr");
  // Kamal's sheet matches the paper
  await p.locator('.mp-day[data-supervisor="Kamal Perera"]').getByRole("button", { name: "✓ Yes, it matches" }).click();
  await p.waitForFunction(() => document.querySelector('.mp-day[data-supervisor="Kamal Perera"] .sup-check')?.className.includes("st-ok"));
  const exportAs = async () => {
    const [dl] = await Promise.all([p.waitForEvent("download"), p.getByRole("button", { name: /^Export to Excel/ }).click()]);
    const file = path.join(os.tmpdir(), `sup-export-${process.pid}-${Date.now()}.xlsx`);
    await dl.saveAs(file);
    return { name: dl.suggestedFilename(), book: read(file) };
  };
  const all = await exportAs();
  const sheets = all.book["Sheets"], workers = all.book["Workers"], lines = all.book["Activity lines"], bySup = all.book["By supervisor"];
  console.log("file:", all.name, "| worksheets:", Object.keys(all.book).join(", "));
  const rows = (t) => t.slice(t.findIndex((r) => r[0] === "Day" || r[0] === "Supervisor") + 1);
  console.log("Sheets:", JSON.stringify(rows(sheets).map((r) => r.slice(0, 7))));
  console.log("Workers:", JSON.stringify(rows(workers).map((r) => [r[2], r[3], r[7], r[8], r[9], r[10], r[11]])));
  console.log("By supervisor:", JSON.stringify(rows(bySup)));
  if (rows(sheets).length !== 2 || rows(workers).length !== 3 || rows(lines).length !== 3) throw new Error("2 sheets, 3 workers, 3 lines");
  const k = rows(sheets).find((r) => r[2] === "Kamal Perera");
  if (k[3] !== 2 || k[6] !== "Matches the paper") throw new Error("Kamal: 2 workers, matches");
  const a2 = rows(workers).find((r) => r[3] === "AAA-02");
  if (a2[7] !== "07:00" || a2[8] !== "17:00" || a2[2] !== "Kamal Perera") throw new Error("AAA-02's times and supervisor");
  // filtered: Nimal only
  await p.locator('select[aria-label="Supervisor"]').selectOption("Nimal");
  if (SHOTS) await p.locator(".supervisors .section-head").screenshot({ path: `${SHOTS}/supervisor-export.png` });
  const one = await exportAs();
  console.log("filtered file:", one.name, "| sheets:", rows(one.book["Sheets"]).length, "| workers:", rows(one.book["Workers"]).map((r) => r[3]).join(","));
  if (rows(one.book["Sheets"]).length !== 1 || !one.name.includes("Nimal")) throw new Error("only Nimal's sheet");
  if (errs.length) throw new Error(errs.join("\n"));
  await b.close();
  console.log("supervisor-export e2e: ok");
})().catch((e) => { console.error(e); process.exit(1); });
