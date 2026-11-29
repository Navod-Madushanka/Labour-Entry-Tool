// Supervisors page, Print: the sheets shown (filters applied), one landscape A4 page each, laid
// out like the paper, with the check and a signature line; nothing else of the page on paper.
// The print dialog is stubbed; the printout is made as a PDF (print media) and read back (its text
// loses "-" and ":", so AAA-01 reads AAA01).
// Made-up data:
//   cd backend && python ../scripts/demo_two_books.py      (fresh server)
//   node e2e/supervisor-print.cjs [screenshot-dir]
const { chromium } = require("playwright");
const { execFileSync } = require("child_process");
const path = require("path"), os = require("os"), fs = require("fs");
const BASE = process.env.BASE_URL || "http://127.0.0.1:8012/";
const SHOTS = process.argv[2];
const pdfText = (file) => JSON.parse(execFileSync("python", ["-I", "-c", `
import json, sys
from pypdf import PdfReader
r = PdfReader(sys.argv[1])
print(json.dumps([{"w": float(p.mediabox.width), "h": float(p.mediabox.height), "text": p.extract_text()} for p in r.pages]))
`, file]).toString());
const has = (page, word) => page.text.replace(/[^A-Za-z0-9]/g, "").includes(word);
(async () => {
  const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 1366, height: 1000 } });
  const errs = []; p.on("pageerror", (e) => errs.push(e.message)); p.on("dialog", (d) => d.accept());
  await p.addInitScript(() => { window.print = () => { window.__printed = (window.__printed || 0) + 1; }; });
  await p.goto(BASE);
  await p.evaluate(() => { localStorage.setItem("labour.user", "Tester"); localStorage.removeItem("labour.askSupervisor"); for (const k of Object.keys(localStorage)) if (k.startsWith("labour.queue")) localStorage.removeItem(k); });
  await p.reload(); await p.waitForSelector("#worker");
  const add = async (name, out) => {
    await p.locator("#worker").fill(name); await p.keyboard.press("Enter");
    await p.keyboard.press("Control+a"); await p.keyboard.type("7"); await p.keyboard.press("Enter");
    await p.keyboard.press("Control+a"); await p.keyboard.type(out); await p.keyboard.press("Enter");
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
  await p.getByRole("tab", { name: "9", exact: true }).click();
  await add("AAA-01", "19"); await add("AAA-02", "17"); await push("Kamal Perera");
  await add("AAA-03", "16"); await push("Nimal");
  await p.getByRole("link", { name: "Supervisors" }).click();
  await p.waitForSelector("table.sup-index tbody tr");
  await p.locator('.mp-day[data-supervisor="Kamal Perera"]').getByRole("button", { name: "✓ Yes, it matches" }).click();
  await p.waitForFunction(() => document.querySelector('.mp-day[data-supervisor="Kamal Perera"] .sup-check')?.className.includes("st-ok"));

  const printed = async () => {
    await p.waitForFunction(() => window.__printed > 0 && document.querySelector(".sup-print-portal"));
    const file = path.join(os.tmpdir(), `sup-print-${process.pid}-${Date.now()}.pdf`);
    await p.pdf({ path: file, preferCSSPageSize: true, printBackground: true });
    const pages = pdfText(file);
    if (SHOTS && !fs.existsSync(`${SHOTS}/supervisor-print.png`)) execFileSync("pdftoppm", ["-png", "-r", "60", "-f", "1", "-l", "1", "-singlefile", file, `${SHOTS}/supervisor-print`]);
    // back to normal, as after the browser's print dialog
    await p.evaluate(() => { window.__printed = 0; window.dispatchEvent(new Event("afterprint")); });
    await p.waitForFunction(() => !document.querySelector(".sup-print-portal") && !document.body.classList.contains("printing-sup"));
    return pages;
  };
  await p.getByRole("button", { name: /^🖨 Print \(2\)$/ }).click();
  const all = await printed();
  const land = all.every((x) => x.w > x.h);
  console.log("all:", all.length, "pages | landscape:", land, "|", all.map((x) => x.text.replace(/\s+/g, " ").match(/Supervisor: [^·]*?(?= DAILY)|Check: [^·]*?(?= ·| Checked|$)/g)?.join(" / ")).join(" || "));
  if (all.length !== 2 || !land) throw new Error("2 landscape pages");
  if (!/Kamal Perera/.test(all[0].text) || !has(all[0], "AAA01") || !has(all[0], "AAA02") || !/Matches the paper/.test(all[0].text) || !/Signature/.test(all[0].text)) throw new Error("page 1: Kamal's sheet, matched, signature line");
  if (!/Nimal/.test(all[1].text) || !has(all[1], "AAA03") || has(all[1], "AAA01")) throw new Error("page 2: Nimal's only");
  if (/Export to Excel|Manage supervisor names|Find/.test(all.map((x) => x.text).join(" "))) throw new Error("only the sheets on paper");
  // one sheet from its own button
  await p.getByRole("button", { name: "Print sheet 9 of Nimal" }).click();
  const one = await printed();
  console.log("one sheet:", one.length, "page |", /Nimal/.test(one[0].text) && !/Kamal/.test(one[0].text) ? "Nimal only" : "WRONG");
  if (one.length !== 1 || /Kamal/.test(one[0].text)) throw new Error("only that sheet");
  if (errs.length) throw new Error(errs.join("\n"));
  await b.close();
  console.log("supervisor-print e2e: ok");
})().catch((e) => { console.error(e); process.exit(1); });
