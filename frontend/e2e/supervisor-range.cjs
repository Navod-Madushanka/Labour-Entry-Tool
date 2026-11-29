// Supervisors page, date range: From / To show the sheets of those days only (either end open;
// typed the wrong way round still works); a Day picked clears the range and the other way round;
// Export and Print take the range. Made-up data:
//   cd backend && python ../scripts/demo_two_books.py      (fresh server)
//   node e2e/supervisor-range.cjs [screenshot-dir]
const { chromium } = require("playwright");
const BASE = process.env.BASE_URL || "http://127.0.0.1:8012/";
const SHOTS = process.argv[2];
(async () => {
  const b = await chromium.launch(); const c = await b.newContext({ viewport: { width: 1366, height: 1000 }, acceptDownloads: true });
  const p = await c.newPage();
  const errs = []; p.on("pageerror", (e) => errs.push(e.message)); p.on("dialog", (d) => d.accept());
  await p.goto(BASE);
  await p.evaluate(() => { localStorage.setItem("labour.user", "Tester"); localStorage.removeItem("labour.askSupervisor"); for (const k of Object.keys(localStorage)) if (k.startsWith("labour.queue")) localStorage.removeItem(k); });
  await p.reload(); await p.waitForSelector("#worker");
  const add = async (name) => {
    await p.locator("#worker").fill(name); await p.keyboard.press("Enter");
    await p.keyboard.press("Control+a"); await p.keyboard.type("7"); await p.keyboard.press("Enter");
    await p.keyboard.press("Control+a"); await p.keyboard.type("17"); await p.keyboard.press("Enter");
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
  for (const [day, sup] of [["5", "Kamal Perera"], ["12", "Nimal"], ["19", "Kamal Perera"]]) {
    await p.getByRole("tab", { name: day, exact: true }).click();
    await add("AAA-01"); await push(sup);
  }
  await p.getByRole("link", { name: "Supervisors" }).click();
  await p.waitForSelector("table.sup-index tbody tr");
  const listed = async () => (await p.locator("table.sup-index tbody tr").allInnerTexts()).map((t) => t.match(/Sheet (\d+)/)[1]).sort((a, b) => a - b).join(",");
  const check = async (what, want) => {
    await p.waitForFunction((n) => document.querySelectorAll("table.sup-index tbody tr").length === n || (n === 0 && !document.querySelector("table.sup-index tbody tr")), want ? want.split(",").length : 0).catch(() => {});
    const got = want ? await listed() : "";
    console.log(`${what}: ${got || "none"}`);
    if (got !== want) throw new Error(`${what}: want ${want || "none"}`);
  };
  const from = p.getByLabel("From date"), to = p.getByLabel("To date");
  await check("no range", "5,12,19");
  await from.fill("2026-10-08"); await to.fill("2026-10-15");
  await check("8 to 15 Oct", "12");
  if (SHOTS) await p.locator(".sup-filters").screenshot({ path: `${SHOTS}/supervisor-range.png` });
  // export takes the range (file name, and only that sheet)
  const [dl] = await Promise.all([p.waitForEvent("download"), p.getByRole("button", { name: /^Export to Excel \(1 sheet\)/ }).click()]);
  console.log("export file:", dl.suggestedFilename());
  if (!/to/.test(dl.suggestedFilename())) throw new Error("the range in the file name");
  await to.fill(""); await check("from 8 Oct", "12,19");
  await from.fill(""); await to.fill("2026-10-12"); await check("to 12 Oct", "5,12");
  await from.fill("2026-10-20"); await to.fill("2026-10-10"); await check("20 to 10 Oct (reversed)", "12,19");
  await p.locator('select[aria-label="Day"]').selectOption("5");
  console.log("a day picked: range cleared:", (await from.inputValue()) === "" && (await to.inputValue()) === "");
  await check("day 5", "5");
  await from.fill("2026-10-01");
  console.log("a range typed: day cleared:", (await p.locator('select[aria-label="Day"]').inputValue()) === "");
  await check("from 1 Oct", "5,12,19");
  await p.getByRole("button", { name: "Clear filters" }).click();
  if ((await from.inputValue()) !== "") throw new Error("Clear filters clears the range");
  if (errs.length) throw new Error(errs.join("\n"));
  await b.close();
  console.log("supervisor-range e2e: ok");
})().catch((e) => { console.error(e); process.exit(1); });
