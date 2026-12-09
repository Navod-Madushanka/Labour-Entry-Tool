// Recover…, "Space used by the tool": what the tool keeps on this PC (backups, whole copies,
// change log, logs), the clean-up rules, and "Clean up now". Made-up data:
//   cd backend && python ../scripts/demo_two_books.py      (fresh server)
//   node e2e/storage.cjs [screenshot-dir]
const { chromium } = require("playwright");
const BASE = process.env.BASE_URL || "http://127.0.0.1:8012/";
const SHOTS = process.argv[2];
(async () => {
  const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 1366, height: 1000 } });
  const errs = []; p.on("pageerror", (e) => errs.push(e.message));
  await p.setViewportSize({ width: 1366, height: 640 }); // a laptop screen: the button must be reachable
  await p.goto(BASE);
  await p.evaluate(() => localStorage.setItem("labour.user", "Tester")); await p.reload();
  await p.waitForSelector("#worker");
  await p.getByRole("button", { name: /Recover/ }).first().click();
  const dlg = p.getByRole("dialog", { name: "Recover pushed entries" });
  await dlg.waitFor();
  const box = dlg.locator("details.storage");
  await box.waitFor({ timeout: 30000 });
  console.log("summary:", (await box.locator("summary").innerText()).replace(/\s+/g, " "));
  if (!(await box.evaluate((d) => d.open))) throw new Error("open by default");
  const rows = (await box.locator(".storage-table tr").allInnerTexts()).map((t) => t.replace(/\s+/g, " "));
  console.log("parts:", rows.join(" | "));
  if (rows.length !== 4) throw new Error("backups, copies, change log, logs");
  if ((await box.locator(".storage-rules li").count()) < 3) throw new Error("the rules shown");
  const btn = box.getByRole("button", { name: "Clean up now" });
  await btn.scrollIntoViewIfNeeded();
  const r = await btn.boundingBox();
  console.log("button at y =", Math.round(r.y), "of 640 (visible:", r.y > 0 && r.y + r.height < 640, ")");
  if (!(r.y > 0 && r.y + r.height < 640)) throw new Error("Clean up now reachable on a small screen");
  await btn.click();
  const msg = box.locator('[role="status"]');
  await msg.waitFor({ timeout: 30000 });
  console.log("clean up:", await msg.innerText());
  if (!/Cleaned up|Nothing old/.test(await msg.innerText())) throw new Error("says what it did");
  if (!/last:/.test(await box.innerText())) throw new Error("the last clean-up shown");
  if (SHOTS) await box.screenshot({ path: SHOTS + "/storage.png" });
  if (errs.length) throw new Error(errs.join("\n"));
  await b.close();
  console.log("storage e2e: ok");
})().catch((e) => { console.error(e); process.exit(1); });
