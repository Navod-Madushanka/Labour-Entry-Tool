// Time cards: "Fill in each worker's EPF No." while printing, for a card with an EPF No. cell:
// on by default when the card does not look it up, sent with the run (single workbook and every
// workbook), and the run says how many were filled in. The cards' EPF state is faked (practice
// copies have none); the printing runs on the practice server. Made-up data:
//   cd backend && python ../scripts/demo_two_books.py      (fresh server)
//   node e2e/timecards-fill-epf.cjs [screenshot-dir]
const { chromium } = require("playwright");
const BASE = process.env.BASE_URL || "http://127.0.0.1:8012/";
const SHOTS = process.argv[2];
(async () => {
  const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 1366, height: 1000 } });
  const errs = []; p.on("pageerror", (e) => errs.push(e.message)); p.on("dialog", (d) => d.accept());
  const card = (sheet, cell, epfCell, ok) => ({ sheet, cell, current: null, practice: true, note: null, epf: { cell: epfCell, now: ok ? "=lookup" : "=E8", ok, fix: ok ? null : "=x" } });
  const sheets = [card("Time Card (Internal)", "E8", "G1", false), card("Time Card (External)", "D8", "D1", true)];
  await p.route("**/api/timecards", (r) => r.fulfill({ contentType: "application/json", body: JSON.stringify(sheets) }));
  const sent = [];
  await p.route("**/api/timecards/print*", (r) => { sent.push(JSON.parse(r.request().postData())); r.continue(); });
  await p.goto(BASE);
  await p.evaluate(() => localStorage.setItem("labour.user", "Tester")); await p.reload();
  await p.waitForSelector("#worker");
  await p.getByRole("link", { name: "Time cards" }).click();
  const fill = p.locator(".tc-fill-epf input");
  await fill.waitFor();
  console.log("Internal (not looked up): fill in ticked:", await fill.isChecked());
  if (!(await fill.isChecked())) throw new Error("on by default when the card does not look it up");
  if (SHOTS) await p.locator(".tc-config").screenshot({ path: SHOTS + "/timecards-fill-epf.png" });
  await p.locator("#tc-sheet").selectOption("Time Card (External)");
  console.log("External (looked up): fill in ticked:", await fill.isChecked());
  if (await fill.isChecked()) throw new Error("off when the card looks it up itself");
  await p.locator("#tc-sheet").selectOption("Time Card (Internal)");
  await p.getByRole("button", { name: /Everyone who worked this month/ }).click();
  await p.getByRole("button", { name: /^Print \d+ time cards?/ }).click();
  await p.waitForFunction(() => /Practice run done/.test(document.querySelector(".tc-progress")?.textContent ?? ""), null, { timeout: 60000 });
  const line = (await p.locator(".tc-progress").innerText()).replace(/\s+/g, " ");
  console.log("single run:", line.slice(0, 160), "| sent epf_cell:", sent[0].epf_cell);
  if (sent[0].epf_cell !== "G1" || !/EPF No\. filled in on \d+/.test(line)) throw new Error("G1 filled in on each card");

  // every workbook: the EPF column, on for the card that does not look it up
  await p.route("**/api/timecards/epf/all", async (r) => {
    const real = await (await p.request.get(BASE + "api/timecards/epf/all")).json();
    r.fulfill({ contentType: "application/json", body: JSON.stringify(real.map((bk) => ({ ...bk, sheets }))) });
  });
  const box = p.locator(".tc-all");
  await box.getByRole("button", { name: "Set up a run for every workbook" }).click();
  await box.locator(".tc-all-table tbody tr").first().waitFor({ timeout: 60000 });
  const ticks = await box.getByRole("checkbox", { name: /Fill in the EPF No\./ }).count();
  await box.locator("select").nth(1).selectOption("Time Card (External)"); // one on a card that looks it up
  await box.getByRole("button", { name: /^Print \d+ time cards from 3 workbooks/ }).click();
  let job;
  for (let t = 0; t < 180; t++) { // the run over every workbook, finished
    job = await (await p.request.get(BASE + "api/timecards/job")).json();
    if (!job.running && job.workbooks === 3) break;
    await p.waitForTimeout(500);
  }
  const all = sent[sent.length - 1];
  const cells = all.parts.map((x) => x.epf_cell);
  console.log("every workbook: EPF ticks", ticks, "| epf_cell per part:", JSON.stringify(cells));
  if (JSON.stringify(cells) !== JSON.stringify(["G1", null, "G1"])) throw new Error("G1 on the Internal cards, none on the External one");
  console.log("job: done", job.done, "| EPF filled in", job.epf_filled);
  if (job.epf_filled !== job.done - all.parts[1].names.length) throw new Error("filled on the Internal cards only");
  if (errs.length) throw new Error(errs.join("\n"));
  await b.close();
  console.log("timecards-fill-epf e2e: ok");
})().catch((e) => { console.error(e); process.exit(1); });
