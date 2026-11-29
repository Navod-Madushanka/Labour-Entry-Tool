// SQL panel, "Ask an AI…": the guide (tables, rules, examples; no workbook data) with what the
// user needs at the end is copied for an AI chat; a reply pasted back (in a code fence, with ";")
// runs. Also at phone width. Made-up data:
//   cd backend && python ../scripts/demo_two_books.py      (fresh server)
//   node e2e/sql-ai-guide.cjs [screenshot-dir]
const { chromium } = require("playwright");
const BASE = process.env.BASE_URL || "http://127.0.0.1:8012/";
const SHOTS = process.argv[2];
(async () => {
  const b = await chromium.launch();
  const c = await b.newContext({ viewport: { width: 1366, height: 900 }, permissions: ["clipboard-read", "clipboard-write"] });
  const p = await c.newPage();
  const errs = []; p.on("pageerror", (e) => errs.push(e.message));
  await p.goto(BASE + "#codes/sql");
  await p.evaluate(() => { localStorage.setItem("labour.user", "Tester"); });
  await p.reload(); await p.waitForSelector(".sqlws-tree");
  await p.getByRole("button", { name: "✨ Ask an AI…" }).click();
  const dlg = p.getByRole("dialog", { name: "Ask an AI for a query" });
  await dlg.waitFor();
  await dlg.getByLabel("What do you need?").fill("the absence dates of AAA-10");
  if (SHOTS) await dlg.screenshot({ path: `${SHOTS}/sql-ai-guide.png` });
  await dlg.getByRole("button", { name: "Copy for the AI" }).click();
  await dlg.getByRole("status").waitFor();
  const clip = await p.evaluate(() => navigator.clipboard.readText());
  const lines = clip.trim().split("\n");
  console.log("copied:", lines.length, "lines | starts:", lines[0], "| ends:", lines[lines.length - 1]);
  if (!clip.startsWith("# Labour Entry Tool") || !clip.trim().endsWith("the absence dates of AAA-10")) throw new Error("the guide with the need at the end");
  if (!/### absences/.test(clip) || !/JOIN/.test(clip)) throw new Error("tables and rules in it");
  // no workbook data: no worker names from the demo's Labour Detail
  const names = (await (await p.request.get(BASE + "api/master")).json()).workers.map((w) => String(w.name ?? "")).filter((n) => n.length > 3);
  const leaked = names.filter((n) => clip.includes(n));
  if (leaked.length) throw new Error(`workbook data in the guide: ${leaked.slice(0, 3)}`);
  await dlg.getByRole("button", { name: "Close" }).click();
  // an AI's reply pasted back as it comes
  const reply = "```sql\nSELECT day, date, weekday, day_type FROM absences WHERE calling_name = 'AAA-10' ORDER BY day;\n```";
  const ed = p.getByLabel("SQL query");
  await ed.click(); await p.keyboard.press("Control+a"); await p.keyboard.press("Delete");
  await p.evaluate((t) => navigator.clipboard.writeText(t), reply);
  await p.keyboard.press("Control+v"); await p.keyboard.press("Escape");
  await p.keyboard.press("Control+Enter");

  await p.waitForFunction(() => /from absences/.test(document.querySelector(".sqlws-status")?.innerText ?? ""), null, { timeout: 10000 });
  console.log("pasted reply ran:", (await p.locator(".sqlws-status").first().innerText()).split("\n")[0]);
  // phone width: the dialog fits
  await p.setViewportSize({ width: 390, height: 800 });
  await p.getByRole("button", { name: "✨ Ask an AI…" }).click();
  await dlg.waitFor();
  const box = await dlg.boundingBox();
  if (SHOTS) await p.screenshot({ path: `${SHOTS}/sql-ai-guide-phone.png` });
  console.log("phone: dialog", Math.round(box.x), "to", Math.round(box.x + box.width), "of 390 px");
  if (box.x < 0 || box.x + box.width > 390) throw new Error("the dialog fits a phone screen");
  if (errs.length) throw new Error(errs.join("\n"));
  await b.close();
  console.log("sql-ai-guide e2e: ok");
})().catch((e) => { console.error(e); process.exit(1); });
