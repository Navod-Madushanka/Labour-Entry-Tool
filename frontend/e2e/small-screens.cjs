// Smaller screens: the top bar stays at the top only where it fits (wide and tall), else it
// scrolls away; a box taking the focus is never hidden under it; on a phone the tabs are one
// sideways row with the page's tab in sight; every pop-up window fits and its last button can be
// reached; no page wider than the screen. Made-up data:
//   cd backend && python ../scripts/demo_two_books.py      (fresh server)
//   node e2e/small-screens.cjs [screenshot-dir]
const { chromium } = require("playwright");
const BASE = process.env.BASE_URL || "http://127.0.0.1:8012/";
const SHOTS = process.argv[2];
(async () => {
  const b = await chromium.launch();
  const bad = [];
  const open = async (w, h, hash = "") => {
    const p = await b.newPage({ viewport: { width: w, height: h } });
    await p.goto(BASE);
    await p.evaluate(() => localStorage.setItem("labour.user", "Tester"));
    await p.goto(BASE + hash); await p.reload();
    return p;
  };
  // 1. the top bar: pinned where it fits, else scrolls away
  for (const [w, h, pinned] of [[1366, 768, true], [1280, 720, true], [1024, 768, false], [1280, 650, false], [390, 844, false]]) {
    const p = await open(w, h);
    await p.waitForSelector("#worker");
    const pos = await p.evaluate(() => getComputedStyle(document.querySelector(".statusbar")).position);
    const head = await p.evaluate(() => getComputedStyle(document.documentElement).getPropertyValue("--head").trim());
    // the focused Worker box and its label are not under the bar
    const { label, bar } = await p.evaluate(() => {
      const l = document.querySelector('label[for="worker"]') ?? document.querySelector("#worker");
      const s = document.querySelector(".statusbar").getBoundingClientRect();
      return { label: l.getBoundingClientRect().top, bar: getComputedStyle(document.querySelector(".statusbar")).position === "sticky" ? s.bottom : -1 };
    });
    const ok = (pos === "sticky") === pinned && (pinned ? head !== "0px" : head === "0px") && label >= bar;
    console.log(`${w}x${h}: bar ${pos} (--head ${head}) | Worker label at ${Math.round(label)}, bar ends ${Math.round(bar)} → ${ok ? "ok" : "WRONG"}`);
    if (!ok) bad.push(`${w}x${h} top bar`);
    await p.close();
  }
  // 2. a phone: one row of tabs, the page's own in sight
  {
    const p = await open(390, 844, "#supervisors");
    await p.waitForSelector(".supervisors");
    await p.waitForTimeout(300);
    const t = await p.evaluate(() => {
      const nav = document.querySelector("nav.tabs"), a = nav.querySelector("a.active").getBoundingClientRect();
      const tops = new Set([...nav.querySelectorAll("a")].map((x) => Math.round(x.getBoundingClientRect().top)));
      return { rows: tops.size, left: a.left, right: a.right, bar: document.querySelector(".statusbar").offsetHeight };
    });
    const ok = t.rows === 1 && t.left >= 0 && t.right <= 390;
    console.log(`phone tabs: ${t.rows} row, Supervisors at ${Math.round(t.left)}–${Math.round(t.right)} of 390, bar ${t.bar}px → ${ok ? "ok" : "WRONG"}`);
    if (!ok) bad.push("phone tabs");
    if (SHOTS) await p.screenshot({ path: SHOTS + "/small-phone-top.png", clip: { x: 0, y: 0, width: 390, height: 320 } });
    await p.close();
  }
  // 3. pop-up windows: inside the screen, the last button reachable
  for (const [w, h] of [[1280, 600], [390, 700]]) {
    const p = await open(w, h);
    await p.waitForSelector("#worker");
    const check = async (name, openIt, last) => {
      await openIt();
      const dlg = p.locator('[role="dialog"]').first();
      await dlg.waitFor();
      await p.waitForTimeout(300);
      const btn = dlg.getByRole("button", { name: last }).last();
      await btn.scrollIntoViewIfNeeded();
      const r = await btn.boundingBox(), d = await dlg.boundingBox();
      const ok = r && r.y >= 0 && r.y + r.height <= h && d.y >= 0 && d.y + d.height <= h + 1;
      console.log(`${w}x${h} ${name}: window ${Math.round(d.y)}–${Math.round(d.y + d.height)}, last button at ${r ? Math.round(r.y) : "?"} → ${ok ? "ok" : "NOT reachable"}`);
      if (!ok) bad.push(`${w}x${h} ${name}`);
      await p.keyboard.press("Escape");
      await dlg.waitFor({ state: "detached", timeout: 3000 }).catch(async () => { await dlg.getByRole("button", { name: /Close|Cancel/ }).first().click().catch(() => {}); });
    };
    await check("Medical leave", () => p.getByRole("button", { name: /Medical leave/ }).click(), /Generate medical|Write|^Add/);
    await check("Recover", () => p.getByRole("button", { name: "Recover…" }).click(), "Clean up now");
    await check("Profile", () => p.getByRole("button", { name: "Profile…" }).click(), /Take in a profile/);
    await p.evaluate(() => (location.hash = "#codes/sql")); await p.waitForSelector(".sqlws");
    await check("Ask an AI", () => p.getByRole("button", { name: /Ask an AI/ }).click(), "Download (.md)");
    await p.close();
  }
  await b.close();
  if (bad.length) { console.error("too small for:", bad.join("; ")); process.exit(1); }
  console.log("small-screens e2e: ok");
})().catch((e) => { console.error(e); process.exit(1); });
