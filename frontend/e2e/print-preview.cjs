// Print preview: pressing Print shows the card as it will print (a PDF from the server: Excel's
// print in real use, a stand-in in practice), with the printer and the page setup beside it. A
// change updates the preview by itself a moment later and is saved as the card's page setup;
// ◀ ▶ steps through the workers; Print starts the run on the printer chosen. Made-up data:
//   cd backend && python ../scripts/demo_two_books.py      (fresh server)
//   node e2e/print-preview.cjs [screenshot-dir]
const { chromium } = require("playwright");
const BASE = process.env.BASE_URL || "http://127.0.0.1:8012/";
const SHOTS = process.argv[2];
(async () => {
  const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 1366, height: 900 } });
  const errs = []; p.on("pageerror", (e) => errs.push(e.message)); p.on("dialog", (d) => d.accept());
  const previews = [];
  p.on("response", async (r) => {
    if (r.url().endsWith("/api/timecards/preview") && r.status() === 200) {
      const body = (await r.body()).toString("latin1");
      previews.push({ name: (body.match(/Calling name: ([^)]*)\)/) || [])[1], box: (body.match(/MediaBox \[([^\]]*)\]/) || [])[1], bw: body.includes("Black and white"),
        copy: body.includes("tool's copy"), epf: /EPF No\.:/.test(body) });
    }
  });
  await p.goto(BASE);
  await p.evaluate(() => localStorage.setItem("labour.user", "Tester")); await p.reload();
  await p.waitForSelector("#worker");
  await p.getByRole("link", { name: "Time cards" }).click();
  await p.locator("#tc-names").fill("AAA-01, AAA-02, AAA-03");
  await p.getByRole("button", { name: /^🖨 ?Print 3 time cards|^Print 3 time cards/ }).click();
  const dlg = p.getByRole("dialog", { name: "Print preview" });
  await dlg.waitFor();
  const last = async (n) => { for (let t = 0; t < 60 && previews.length < n; t++) await p.waitForTimeout(250); return previews[previews.length - 1]; };
  let v = await last(1);
  console.log("first preview:", JSON.stringify(v));
  if (v.name !== "AAA-01" || v.box !== "0 0 595 842") throw new Error("AAA-01 on A4 portrait");
  if (!v.copy || v.epf) throw new Error("the tool's copy by default; no EPF No. on the Internal card");
  if (!v.bw) throw new Error("the tool's copy: black and white by default");
  // drawn in the page (PDF.js): a page, taller than wide (A4 portrait)
  const shape = async () => dlg.locator("canvas.pdf-page").first().evaluate((c) => c.width / c.height);
  await dlg.locator("canvas.pdf-page").first().waitFor({ timeout: 20000 });
  const r1 = await shape();
  console.log("drawn: width/height", r1.toFixed(2));
  if (!(r1 < 1)) throw new Error("A4 portrait drawn taller than wide");
  const placed = await dlg.getByTestId("card-place").textContent({ timeout: 10000 });
  console.log("placed:", placed);
  if (!/put in the middle: top [\d.]+ mm, bottom [\d.]+ mm/.test(placed)) throw new Error("measured on the page");
  // landscape, A5, colour: one preview after the changes, and kept in the tool
  await dlg.getByRole("button", { name: "Landscape" }).click();
  await dlg.getByLabel("Paper size").selectOption("A5");
  await dlg.getByText("Black and white").click();
  v = await last(2);
  await p.waitForTimeout(1200);
  console.log("after the changes:", JSON.stringify(previews[previews.length - 1]), "| previews made:", previews.length);
  v = previews[previews.length - 1];
  if (v.box !== "0 0 595 420" || v.bw) throw new Error("the preview follows the settings");
  if (previews.length > 3) throw new Error("quick changes make one preview, not one each");
  await p.waitForFunction(() => { const c = document.querySelector("canvas.pdf-page"); return c && c.width > c.height; }, null, { timeout: 10000 });
  console.log("drawn after: width/height", (await shape()).toFixed(2), "(landscape)");
  const saved = await (await p.request.get(BASE + "api/timecards/setup?tool_copy=true&sheet=" + encodeURIComponent("Time Card (Internal)"))).json();
  console.log("the tool's page setup:", JSON.stringify(saved.page));
  if (saved.page.orientation !== "landscape" || saved.page.paper !== "A5" || saved.page.black_white) throw new Error("kept in the tool");
  const excels = await (await p.request.get(BASE + "api/timecards/setup?sheet=" + encodeURIComponent("Time Card (Internal)"))).json();
  if (excels.page.paper !== "A4" || excels.page.orientation !== "portrait") throw new Error("Excel's card not changed");
  // ▶: the next worker
  await dlg.getByRole("button", { name: "Next worker" }).click();
  v = await last(previews.length + 1);
  console.log("next worker:", v.name);
  if (v.name !== "AAA-02") throw new Error("steps through the workers");
  if (SHOTS) await dlg.screenshot({ path: SHOTS + "/print-preview.png" });
  // print to another printer
  await dlg.getByLabel("Printer").selectOption("Microsoft Print to PDF");
  await dlg.getByRole("button", { name: /^🖨 Print 3 time cards/ }).click();
  await dlg.waitFor({ state: "detached" });
  await p.waitForFunction(() => /Practice run done/.test(document.querySelector(".tc-progress")?.textContent ?? ""), null, { timeout: 30000 });
  console.log("printed:", (await p.locator(".tc-progress").innerText()).replace(/\s+/g, " "));
  // the External card: the tool's copy with the EPF No.; Excel's card: as before; the print says which
  await p.locator("#tc-sheet").selectOption("Time Card (External)");
  await p.getByRole("button", { name: /^🖨 ?Print 3 time cards|^Print 3 time cards/ }).click();
  await dlg.waitFor();
  v = await last(previews.length + 1);
  console.log("External:", JSON.stringify(v));
  if (!v.copy || !v.epf) throw new Error("EPF No. on the External card");
  await dlg.getByText("EPF No. from Labour Detail").waitFor();
  // made-up workers have no EPF No.: the preview says so for this card
  await dlg.getByText("AAA-01 has no EPF No. in Labour Detail").waitFor({ timeout: 10000 });
  await dlg.getByRole("button", { name: "Excel's card" }).click();
  v = await last(previews.length + 1);
  console.log("Excel's card:", JSON.stringify(v));
  if (v.copy || v.epf) throw new Error("Excel's card: no copy, no EPF No.");
  await dlg.getByRole("button", { name: "Tool's copy" }).click();
  v = await last(previews.length + 1);
  const sent = p.waitForRequest((r) => r.url().endsWith("/api/timecards/print"));
  await dlg.getByRole("button", { name: /^🖨 Print 3 time cards/ }).click();
  const body = JSON.parse((await sent).postData());
  console.log("print sent:", JSON.stringify({ tool_copy: body.tool_copy, epf: body.epf }));
  if (body.tool_copy !== true || body.epf !== true) throw new Error("the run prints the tool's copy with the EPF No.");
  // made-up workers have no EPF No.: the run says so
  await p.waitForFunction(() => /No EPF No\. in Labour Detail.*AAA-03/.test(document.querySelector(".tc-progress")?.textContent ?? ""), null, { timeout: 30000 });
  const note = await p.locator(".tc-progress").innerText();
  console.log("run:", note.replace(/\s+/g, " "));
  if (errs.length) throw new Error(errs.join("\n"));
  await b.close();
  console.log("print-preview e2e: ok");
})().catch((e) => { console.error(e); process.exit(1); });
