// Standard rates per workbook: rates and multipliers saved in one workbook do not change another;
// each keeps its own, and the rates window says so. Made-up data and rates:
//   cd backend && python ../scripts/demo_two_books.py      (fresh server)
//   node e2e/rates-per-workbook.cjs [screenshot-dir]
const { chromium } = require("playwright");
const BASE = process.env.BASE_URL || "http://127.0.0.1:8012/";
const SHOTS = process.argv[2];
(async () => {
  const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 1360, height: 1000 } });
  const errs = []; p.on("pageerror", (e) => errs.push(e.message)); p.on("dialog", (d) => d.accept());
  await p.goto(BASE);
  await p.evaluate(() => { localStorage.setItem("labour.user", "Tester"); localStorage.setItem("labour.analysis.money", "0"); }); await p.reload();
  await p.waitForSelector("#worker");
  const switchTo = async (name) => {
    await p.locator(".book-current").click();
    await p.locator(".book-list .book-name", { hasText: name }).click();
    // a workbook not opened yet goes through the start page: its month, the check, Start
    const start = p.getByRole("button", { name: /Start entering data|Start anyway/ });
    const entry = p.locator("#worker, section.analysis").first(); // the page it was on (Entry or Analysis)
    const startPage = p.locator("main.start");
    await startPage.waitFor({ timeout: 8000 }).catch(() => {}); // not there for a workbook opened before
    for (let t = 0; t < 90 && ((await startPage.count()) || !(await entry.isVisible().catch(() => false))); t++) {
      const yes = p.getByRole("button", { name: /^Yes, / });
      if (await yes.isVisible().catch(() => false)) await yes.click();
      const go = p.getByRole("button", { name: /^Continue/ });
      if (await go.isVisible().catch(() => false) && await go.isEnabled().catch(() => false)) await go.click();
      if (await start.isVisible().catch(() => false)) await start.click();
      await p.waitForTimeout(500);
    }
    await entry.waitFor();
  };
  const openRates = async () => {
    await p.getByRole("link", { name: "Analysis" }).click();
    await p.waitForFunction(() => /\((\d+) of \1\)/.test(document.querySelector(".analysis")?.textContent ?? ""), null, { timeout: 60000 });
    await p.getByRole("button", { name: /Standard rates/ }).click();
    const card = p.locator(".rates-card");
    await card.getByLabel(/^Daily rate for /).first().waitFor();
    return card;
  };
  const read = async (card) => ({
    scope: (await card.locator(".rates-scope").innerText()).replace(/\s+/g, " "),
    rate: await card.getByLabel(/^Daily rate for /).first().inputValue(),
    ot: await card.getByLabel("Overtime (normal day, Saturday)").inputValue(),
  });

  // DEMO A: a rate and its own overtime multiplier
  let card = await openRates();
  await card.getByLabel(/^Daily rate for /).first().fill("2400");
  await card.getByLabel("Overtime (normal day, Saturday)").fill("1.25");
  await card.getByRole("button", { name: "Save rates" }).click();
  await card.locator("text=Saved.").waitFor();
  const a = await read(card);
  console.log("DEMO A:", JSON.stringify(a));
  if (SHOTS) await card.screenshot({ path: SHOTS + "/rates-per-workbook.png" });

  // DEMO C: none of A's, and it says A has its own
  await switchTo("DEMO C");
  card = await openRates();
  const c = await read(card);
  console.log("DEMO C:", JSON.stringify(c));
  if (c.rate !== "" || c.ot !== "1.5") throw new Error("DEMO C starts without DEMO A's rates");
  if (!/this workbook only/.test(c.scope) || !/DEMO A/i.test(c.scope)) throw new Error("says whose rates these are");
  await card.getByLabel(/^Daily rate for /).first().fill("1800");
  await card.getByLabel("Overtime (normal day, Saturday)").fill("2");
  await card.getByRole("button", { name: "Save rates" }).click();
  await card.locator("text=Saved.").waitFor();

  // back in DEMO A: its own, untouched by DEMO C's
  await switchTo("DEMO A");
  card = await openRates();
  const a2 = await read(card);
  console.log("DEMO A again:", JSON.stringify(a2));
  if (a2.rate !== "2400" || a2.ot !== "1.25") throw new Error("DEMO A keeps its own");
  if (errs.length) throw new Error(errs.join("\n"));
  await b.close();
  console.log("rates-per-workbook e2e: ok");
})().catch((e) => { console.error(e); process.exit(1); });
