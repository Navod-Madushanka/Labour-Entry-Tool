// Phone width: no page scrolls sideways (the top tabs wrap; wide tables scroll in their own box).
// Every page at 390 and 360 px. Made-up data:
//   cd backend && python ../scripts/demo_two_books.py      (fresh server)
//   node e2e/phone-width.cjs [screenshot-dir]
const { chromium } = require("playwright");
const BASE = process.env.BASE_URL || "http://127.0.0.1:8012/";
const SHOTS = process.argv[2];
const PAGES = ["", "#codes/sql", "#codes/places", "#codes/checks", "#cards", "#analysis", "#supervisors"];
(async () => {
  const b = await chromium.launch();
  const bad = [];
  for (const width of [390, 360]) {
    const p = await b.newPage({ viewport: { width, height: 800 } });
    const errs = []; p.on("pageerror", (e) => errs.push(e.message));
    await p.goto(BASE); await p.evaluate(() => localStorage.setItem("labour.user", "Tester")); await p.reload(); await p.waitForSelector("#worker");
    for (const h of PAGES) {
      await p.evaluate((h) => (location.hash = h), h); await p.waitForTimeout(1200);
      const { over, who } = await p.evaluate(() => {
        const W = innerWidth;
        const out = [...document.querySelectorAll("body *")].filter((e) => {
          const r = e.getBoundingClientRect(); if (r.right <= W + 1 || !r.width) return false;
          for (let a = e.parentElement; a; a = a.parentElement) if (["auto", "scroll", "hidden"].includes(getComputedStyle(a).overflowX)) return false;
          return true;
        });
        return { over: document.documentElement.scrollWidth - W, who: out.filter((e) => !out.includes(e.parentElement)).slice(0, 3).map((e) => `${e.tagName.toLowerCase()}.${e.className}`) };
      });
      console.log(`${width}px ${h || "#entry"}: ${over > 0 ? `${over}px too wide (${who.join(", ")})` : "fits"}`);
      if (over > 0) bad.push(`${width} ${h}`);
      if (SHOTS && width === 360 && (h === "#codes/sql" || h === "")) await p.screenshot({ path: `${SHOTS}/phone${h.replace(/\W/g, "-") || "-entry"}.png` });
    }
    if (errs.length) throw new Error(errs.join("\n"));
    await p.close();
  }
  await b.close();
  if (bad.length) throw new Error(`too wide: ${bad.join("; ")}`);
  console.log("phone-width e2e: ok");
})().catch((e) => { console.error(e); process.exit(1); });
