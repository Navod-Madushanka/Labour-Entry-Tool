// Start page: little memory free when Excel would open another workbook (the server answers 507,
// faked here: live Excel cannot run on Linux): the message, "Check again" and "Open it anyway",
// which asks the server to go ahead (?anyway=true). Made-up data:
//   cd backend && python ../scripts/demo_two_books.py      (fresh server)
//   node e2e/low-memory.cjs [screenshot-dir]
const { chromium } = require("playwright");
const BASE = process.env.BASE_URL || "http://127.0.0.1:8012/";
const SHOTS = process.argv[2];
(async () => {
  const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 1360, height: 900 } });
  const errs = []; p.on("pageerror", (e) => errs.push(e.message)); p.on("dialog", (d) => d.accept());
  await p.goto(BASE);
  await p.evaluate(() => localStorage.setItem("labour.user", "Tester")); await p.reload();
  await p.waitForSelector("#worker");
  const asked = [];
  const msg = "Only 1.3 GB of memory is free (of 8 GB). Opening DEMO A in Excel now may make Excel close, with every workbook open in it. Close a workbook you do not need, or other programs (a browser with many tabs), then press Check again.";
  await p.route("**/api/setup/check*", (route) => {
    const url = route.request().url();
    asked.push(url.includes("anyway=true") ? "anyway" : "plain");
    // like the server: once "anyway", that workbook opens (and then it is open in Excel)
    if (!url.includes("anyway=true") && !asked.includes("anyway")) return route.fulfill({ status: 507, contentType: "application/json", body: JSON.stringify({ detail: msg }) });
    return route.continue();
  });
  await p.getByRole("button", { name: "Check workbook" }).click();
  const banner = p.locator(".banner.BLOCK", { hasText: "of memory is free" });
  await banner.waitFor();
  const anyway = banner.getByRole("button", { name: "Open it anyway" });
  console.log("message shown:", (await banner.locator("p").innerText()).slice(0, 60), "… | Open it anyway:", await anyway.count());
  if (SHOTS) await banner.screenshot({ path: `${SHOTS}/low-memory.png` });
  // Check again: asks plainly again (still low)
  await banner.getByRole("button", { name: "Check again" }).click();
  await p.waitForFunction(() => document.querySelectorAll(".banner.BLOCK").length === 1);
  await p.waitForTimeout(300);
  await p.locator(".banner.BLOCK").getByRole("button", { name: "Open it anyway" }).click();
  const yes = p.getByRole("button", { name: /^Yes, / }); // the month, asked once per workbook
  if (await yes.waitFor({ timeout: 8000 }).then(() => true, () => false)) await yes.click();
  await p.getByRole("button", { name: /^Continue/ }).waitFor({ timeout: 30000 });
  console.log("asked:", asked.join(", "), "| banner gone:", (await p.locator(".banner.BLOCK").count()) === 0);
  if (asked.slice(0, 3).join() !== "plain,plain,anyway") throw new Error("plain, plain, then anyway");
  // another error (not memory): no "Open it anyway"
  await p.unroute("**/api/setup/check*");
  await p.route("**/api/setup/check*", (route) => route.fulfill({ status: 409, contentType: "application/json", body: JSON.stringify({ detail: "Excel is not answering." }) }));
  await p.getByRole("button", { name: "Check again" }).first().click().catch(async () => {
    await p.goto(BASE); await p.waitForSelector("#worker"); await p.getByRole("button", { name: "Check workbook" }).click();
  });
  await p.locator(".banner.BLOCK", { hasText: "not answering" }).waitFor();
  if (await p.locator(".banner.BLOCK").getByRole("button", { name: "Open it anyway" }).count()) throw new Error("only for low memory");
  console.log("other errors: no 'Open it anyway'");
  if (errs.length) throw new Error(errs.join("\n"));
  await b.close();
  console.log("low-memory e2e: ok");
})().catch((e) => { console.error(e); process.exit(1); });
