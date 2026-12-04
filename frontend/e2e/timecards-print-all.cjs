// Time cards, Print for every open workbook: each workbook with everyone who worked this month and
// its own card sheet; one run, one workbook after the other (progress names the workbook); Stop,
// then Continue goes on from where it stopped, across workbooks. Practice copies: nothing prints.
// Made-up data:
//   cd backend && python ../scripts/demo_two_books.py      (fresh server)
//   node e2e/timecards-print-all.cjs [screenshot-dir]
const { chromium } = require("playwright");
const BASE = process.env.BASE_URL || "http://127.0.0.1:8012/";
const SHOTS = process.argv[2];
(async () => {
  const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 1366, height: 1000 } });
  const errs = []; p.on("pageerror", (e) => errs.push(e.message)); p.on("dialog", (d) => d.accept());
  await p.goto(BASE);
  await p.evaluate(() => localStorage.setItem("labour.user", "Tester")); await p.reload();
  await p.waitForSelector("#worker");
  await p.getByRole("link", { name: "Time cards" }).click();
  const box = p.locator(".tc-all");
  await box.getByRole("button", { name: "Set up a run for every workbook" }).click();
  await box.locator(".tc-all-table tbody tr").first().waitFor({ timeout: 60000 });
  const rows = (await box.locator(".tc-all-table tbody tr").allInnerTexts()).map((t) => t.replace(/\s+/g, " ").trim());
  console.log("workbooks:\n  " + rows.join("\n  "));
  const counts = await box.locator(".tc-all-table tbody td.num").allInnerTexts();
  const total = counts.reduce((s, n) => s + Number(n), 0);
  if (rows.length !== 3 || total < 2) throw new Error("three workbooks with workers");
  // one workbook on its External card
  const ext = box.locator("select").nth(1);
  await ext.selectOption("Time Card (External)");
  if (SHOTS) await box.screenshot({ path: SHOTS + "/timecards-print-all.png" });
  const go = box.getByRole("button", { name: new RegExp("^Print " + total + " time cards from 3 workbooks") });
  await go.click();
  const prog = p.locator(".tc-progress");
  await prog.waitFor();
  // the progress line names the workbook being printed
  await p.waitForFunction(() => /DEMO [ABC], Time Card/.test(document.querySelector(".tc-progress")?.textContent ?? ""), null, { timeout: 10000 });
  console.log("progress:", (await prog.innerText()).replace(/\s+/g, " ").slice(0, 90));
  await p.getByRole("button", { name: /^Stop/ }).click();
  await p.waitForFunction(() => /Stopped after/.test(document.querySelector(".tc-progress")?.textContent ?? ""), null, { timeout: 15000 });
  const stopped = await (await p.request.get(BASE + "api/timecards/job")).json();
  console.log("stopped:", stopped.done, "of", stopped.total, "| left:", stopped.left.length);
  if (!(stopped.done < stopped.total) || stopped.done + stopped.left.length !== stopped.total) throw new Error("the rest kept");
  await p.getByRole("button", { name: /Continue/ }).first().click();
  await p.waitForFunction(() => /Practice run done/.test(document.querySelector(".tc-progress")?.textContent ?? ""), null, { timeout: 60000 });
  const done = await (await p.request.get(BASE + "api/timecards/job")).json();
  console.log("done:", done.done, "of", done.total, "| printed twice:", done.printed.length - done.total, "| workbooks:", done.workbooks);
  if (done.done !== total || done.printed.length !== total || done.workbooks !== 3) throw new Error("every card once");
  if (errs.length) throw new Error(errs.join("\n"));
  await b.close();
  console.log("timecards-print-all e2e: ok");
})().catch((e) => { console.error(e); process.exit(1); });
