// Site report of several workbooks (Analysis, advanced mode): the heading names every workbook and
// says how many, "By workbook" shows each one's share, the wording says "these workbooks", and it
// still prints on one A4 page; one workbook alone reads as before. Made-up data:
//   cd backend && python ../scripts/demo_two_books.py      (fresh server)
//   node e2e/site-report-books.cjs [screenshot-dir]
const { chromium } = require("playwright");
const BASE = process.env.BASE_URL || "http://127.0.0.1:8012/";
const SHOTS = process.argv[2];
const pages = (buf) => (buf.toString("latin1").match(/\/Type\s*\/Page[^s]/g) || []).length;
(async () => {
  const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 1360, height: 1000 } });
  const errs = []; p.on("pageerror", (e) => errs.push(e.message));
  await p.goto(BASE);
  await p.evaluate(() => { localStorage.setItem("labour.user", "Tester"); localStorage.removeItem("labour.analysis.combine"); });
  await p.reload(); await p.waitForSelector("#worker");
  await p.getByRole("link", { name: "Analysis" }).click();
  await p.waitForFunction(() => /\((\d+) of \1\)/.test(document.querySelector(".analysis")?.textContent ?? ""), null, { timeout: 60000 });
  const open = async () => {
    await p.locator(".analysis-tools").getByRole("button", { name: "Site report" }).click();
    await p.locator(".report-sheet").waitFor();
    await p.getByLabel("Period").selectOption("month");
    await p.waitForTimeout(300);
  };
  const close = async () => { await p.keyboard.press("Escape"); await p.locator(".report-portal").waitFor({ state: "detached" }); };
  const head = async () => [await p.locator(".rs-eyebrow").first().innerText(), (await p.locator(".rs-meta").first().innerText()).replace(/\s+/g, " ")];

  await open();
  const one = await head();
  const oneText = await p.locator(".report-sheet").innerText();
  console.log("one workbook:", one.join(" | "), "| By workbook:", await p.locator(".rs-books").count());
  if (!/DEMO A/.test(one[0]) || /\+/.test(one[0]) || /workbooks/.test(one[1]) || (await p.locator(".rs-books").count())) throw new Error("one workbook reads as before");
  if (!/in this workbook/.test(oneText)) throw new Error("'this workbook' with one");
  await close();

  await p.getByRole("button", { name: /Workbooks: this one/ }).click();
  await p.getByLabel(/Analyse .*DEMO C/).check();
  await p.waitForFunction(() => /2 workbooks/.test(document.querySelector(".analysis h2")?.textContent ?? ""), null, { timeout: 60000 });
  await p.getByRole("button", { name: "Close" }).first().click();
  await open();
  const two = await head();
  const text = await p.locator(".report-sheet").innerText();
  const rows = (await p.locator(".rs-books tbody tr").allInnerTexts()).map((r) => r.replace(/\s+/g, " "));
  console.log("two workbooks:", two.join(" | "));
  console.log("By workbook:", rows.join(" / "));
  if (!/DEMO A \+ DEMO C/.test(two[0]) || !/of 2 workbooks/.test(two[1])) throw new Error("the heading names both");
  if (rows.length !== 2 || !/DEMO A 282/.test(rows[0]) || !/DEMO C 282/.test(rows[1])) throw new Error("each workbook's share");
  if (/this workbook/.test(text) || !/in these workbooks/.test(text)) throw new Error("'these workbooks'");
  if (SHOTS) await p.locator(".report-sheet").screenshot({ path: `${SHOTS}/site-report-books.png` });
  await p.evaluate(() => document.body.classList.add("printing"));
  await p.emulateMedia({ media: "print" });
  const pdf = await p.pdf({ preferCSSPageSize: true, printBackground: true });
  console.log("printed pages:", pages(pdf));
  if (pages(pdf) !== 1) throw new Error("still one A4 page");
  await p.emulateMedia({ media: "screen" });
  await p.evaluate(() => document.body.classList.remove("printing"));
  await p.getByRole("button", { name: "Monthly labour return" }).click();
  await p.locator(".return-sheet").waitFor();
  const ret = await head();
  console.log("labour return:", ret.join(" | "));
  if (!/DEMO A \+ DEMO C/.test(ret[0])) throw new Error("the return names both");
  if (errs.length) throw new Error(errs.join("\n"));
  await b.close();
  console.log("site-report-books e2e: ok");
})().catch((e) => { console.error(e); process.exit(1); });
