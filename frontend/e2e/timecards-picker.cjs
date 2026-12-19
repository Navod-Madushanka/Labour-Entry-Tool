// Time cards, picking the workers: by trade group (Labour Detail) and "worked at least N days this
// month" or "everyone"; "Put in the list" replaces it, "Add to the list" adds without doubles.
// The counts are checked against the day sheets and Labour Detail read from the server. Made-up data:
//   cd backend && python ../scripts/demo_two_books.py 8012 big
//   node e2e/timecards-picker.cjs [screenshot-dir]
const { chromium } = require("playwright");
const BASE = process.env.BASE_URL || "http://127.0.0.1:8012/";
const SHOTS = process.argv[2];
(async () => {
  const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 1366, height: 1000 } });
  const errs = []; p.on("pageerror", (e) => errs.push(e.message));
  // what the counts should be: Labour Detail's trades, and the days each worker has an entry
  const master = await (await p.request.get(BASE + "api/master")).json();
  const days = new Map();
  for (const s of master.sheets) {
    const d = await (await p.request.get(BASE + "api/days/" + encodeURIComponent(s))).json();
    for (const n of new Set(d.entries.map((v) => v.entry.calling_name))) if (n) days.set(n, (days.get(n) ?? 0) + 1);
  }
  const tradeOf = (w) => String(w.trade_group ?? "").trim() || "(no trade)";
  const byTrade = new Map();
  for (const w of master.workers) byTrade.set(tradeOf(w), (byTrade.get(tradeOf(w)) ?? 0) + 1);
  const trades = [...byTrade].sort((a, b) => b[1] - a[1]);
  const [t1] = trades[0], [t2] = trades[1];
  const expect = (ts, min) => master.workers.filter((w) => ts.includes(tradeOf(w)) && (min === null || (days.get(w.calling_name) ?? 0) >= min)).map((w) => w.calling_name);
  console.log("trades:", trades.slice(0, 4).map(([t, n]) => `${t} ${n}`).join(", "));

  await p.goto(BASE);
  await p.evaluate(() => localStorage.setItem("labour.user", "Tester")); await p.reload();
  await p.waitForSelector("#worker");
  await p.getByRole("link", { name: "Time cards" }).click();
  // the page needs every day sheet read before "days worked" is right
  await p.waitForFunction(() => !/Loading month/.test(document.querySelector(".statusbar")?.textContent ?? ""), null, { timeout: 120000 });
  const box = p.getByRole("group", { name: "Pick workers to print" });
  await box.waitFor();
  const count = async () => Number((await box.getByRole("status").innerText()).match(/^(\d+)/)[1]);
  const list = async () => (await p.locator("#tc-names").inputValue()).split(/,\s*/).filter(Boolean);

  // one trade, worked at least N days: N chosen so that some of that trade are left out
  const ds = master.workers.filter((w) => tradeOf(w) === t1).map((w) => days.get(w.calling_name) ?? 0).sort((a, b) => a - b);
  const N = ds.find((d) => d > ds[0]) ?? ds[0] + 1;
  await box.getByRole("button", { name: new RegExp(`^${t1} \\(`) }).click();
  await box.getByLabel("Days worked this month, at least").fill(String(N));
  const want1 = expect([t1], N);
  console.log(`${t1}, ${N}+ days: shows ${await count()}, expected ${want1.length} of ${ds.length}`);
  if (want1.length === ds.length) throw new Error("the test should leave some out");
  if ((await count()) !== want1.length) throw new Error("count by trade and days");
  if (SHOTS) await box.screenshot({ path: SHOTS + "/timecards-picker.png" });
  await box.getByRole("button", { name: "Put in the list" }).click();
  const natural = (xs) => [...xs].sort((a, b) => a.localeCompare(b, undefined, { numeric: true, sensitivity: "base" }));
  if (JSON.stringify(await list()) !== JSON.stringify(natural(want1))) throw new Error("the list is those workers, in calling name order");

  // add a second trade's everyone, without doubles
  await box.getByRole("button", { name: new RegExp(`^${t1} \\(`) }).click(); // off
  await box.getByRole("button", { name: new RegExp(`^${t2} \\(`) }).click(); // on
  await box.getByLabel("Everyone in Labour Detail").check();
  const want2 = expect([t2], null);
  console.log(`${t2}, everyone: shows ${await count()}, expected ${want2.length}`);
  if ((await count()) !== want2.length) throw new Error("everyone of a trade");
  await box.getByRole("button", { name: "Add to the list" }).click();
  await box.getByRole("button", { name: "Add to the list" }).click(); // twice: nothing doubled
  const got = await list();
  console.log("list:", got.length, "names (", want1.length, "+", want2.length, ") | doubles:", got.length - new Set(got).size);
  if (got.length !== want1.length + want2.length || new Set(got).size !== got.length) throw new Error("added without doubles");
  if (JSON.stringify(got.slice(want1.length)) !== JSON.stringify(natural(want2))) throw new Error("added after the others, in calling name order");
  await p.locator(".tc-list").getByText(`${got.length} time cards`).waitFor();

  // all trades, worked at least 1 day = everyone who worked this month
  await box.getByRole("button", { name: /^All trades/ }).click();
  await box.getByLabel("Worked at least").check();
  await box.getByLabel("Days worked this month, at least").fill("1");
  const worked = master.workers.filter((w) => (days.get(w.calling_name) ?? 0) >= 1).length;
  console.log(`all trades, 1+ day: shows ${await count()}, expected ${worked}`);
  if ((await count()) !== worked) throw new Error("everyone who worked");
  if (errs.length) throw new Error(errs.join("\n"));
  await b.close();
  console.log("timecards-picker e2e: ok");
})().catch((e) => { console.error(e); process.exit(1); });
