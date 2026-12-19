// Time cards picker, medical leave lines (calling names ending in " M", e.g. INC-14 M): left out
// by default, "Only these", or "Include". A medical line is made first through Medical leave
// (practice copy). Made-up data:
//   cd backend && python ../scripts/demo_two_books.py      (fresh server)
//   node e2e/timecards-medical.cjs [screenshot-dir]
const { chromium } = require("playwright");
const BASE = process.env.BASE_URL || "http://127.0.0.1:8012/";
const SHOTS = process.argv[2];
(async () => {
  const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 1366, height: 1000 } });
  const errs = []; p.on("pageerror", (e) => errs.push(e.message)); p.on("dialog", (d) => d.accept());
  await p.goto(BASE);
  await p.evaluate(() => localStorage.setItem("labour.user", "Tester")); await p.reload();
  await p.waitForSelector("#worker");
  // a medical leave line for AAA-03 (adds "AAA-03 M" to Labour Detail, days of leave written)
  await p.getByRole("tab", { name: "6", exact: true }).click();
  await p.getByRole("button", { name: /Medical leave/ }).click();
  await p.locator("#med-worker").fill("AAA-03");
  await p.locator(".medical-plan tbody tr").first().waitFor({ timeout: 20000 });
  for (const cb of await p.locator(".medical-plan input[type=checkbox]").all()) await cb.check();
  await p.getByRole("button", { name: /Add AAA-03 M and write|Write \d+ days? of medical leave/ }).click();
  await p.locator(".modal .result.ok").waitFor({ timeout: 30000 });
  await p.getByRole("dialog").getByRole("button", { name: "Close" }).click();

  await p.getByRole("link", { name: "Time cards" }).click();
  const box = p.getByRole("group", { name: "Pick workers to print" });
  await box.waitFor();
  await box.getByText("Medical leave lines (… M, 1)").waitFor({ timeout: 20000 });
  const count = async () => Number((await box.getByRole("status").innerText()).match(/^(\d+)/)[1]);
  const pick = async () => { await box.getByRole("button", { name: "Put in the list" }).click(); return (await p.locator("#tc-names").inputValue()).split(/,\s*/).filter(Boolean); };
  const med = box.getByRole("radiogroup", { name: "Medical leave lines" });

  // default: left out
  await box.getByLabel("Everyone in Labour Detail").check();
  const out = await pick();
  console.log("leave out (default):", await count(), "| AAA-03 M in list:", out.includes("AAA-03 M"));
  if (out.includes("AAA-03 M") || !(await med.getByLabel("Leave out").isChecked())) throw new Error("left out by default");
  // only these
  await med.getByLabel("Only these").check();
  const only = await pick();
  console.log("only these:", JSON.stringify(only));
  if (JSON.stringify(only) !== JSON.stringify(["AAA-03 M"])) throw new Error("only the medical line");
  if (SHOTS) await box.screenshot({ path: SHOTS + "/timecards-medical.png" });
  // include
  await med.getByLabel("Include").check();
  const all = await pick();
  console.log("include:", all.length, "=", out.length, "+ 1 | AAA-03 M in list:", all.includes("AAA-03 M"));
  if (all.length !== out.length + 1 || !all.includes("AAA-03 M")) throw new Error("everyone and the medical line");
  if (errs.length) throw new Error(errs.join("\n"));
  await b.close();
  console.log("timecards-medical e2e: ok");
})().catch((e) => { console.error(e); process.exit(1); });
