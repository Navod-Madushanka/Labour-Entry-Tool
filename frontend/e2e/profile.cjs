// Profile…: save the profile file (a zip with the change log, settings, history and this page's
// data), take it in again (nothing new), and a profile from "another PC" (answer faked) shows what
// was added and gives the page back its waiting entries without overwriting this browser's name.
// Made-up data:
//   cd backend && python ../scripts/demo_two_books.py      (fresh server)
//   node e2e/profile.cjs [screenshot-dir]
const { chromium } = require("playwright");
const fs = require("fs"), path = require("path"), os = require("os");
const { execFileSync } = require("child_process");
const BASE = process.env.BASE_URL || "http://127.0.0.1:8012/";
const SHOTS = process.argv[2];
(async () => {
  const b = await chromium.launch(); const c = await b.newContext({ viewport: { width: 1366, height: 800 }, acceptDownloads: true });
  const p = await c.newPage();
  const errs = []; p.on("pageerror", (e) => errs.push(e.message));
  await p.goto(BASE);
  await p.evaluate(() => localStorage.setItem("labour.user", "Tester")); await p.reload();
  await p.waitForSelector("#worker");
  await p.getByRole("button", { name: "Profile…" }).click();
  const dlg = p.getByRole("dialog", { name: "Profile" });
  await dlg.waitFor();
  const [dl] = await Promise.all([p.waitForEvent("download"), dlg.getByRole("button", { name: "Save profile file" }).click()]);
  const file = path.join(os.tmpdir(), `profile-${process.pid}.ltprofile`);
  await dl.saveAs(file);
  const names = execFileSync("python", ["-I", "-c", "import sys, zipfile; print(','.join(sorted(zipfile.ZipFile(sys.argv[1]).namelist())))", file]).toString().trim();
  const browser = JSON.parse(execFileSync("python", ["-I", "-c", "import sys, zipfile; print(zipfile.ZipFile(sys.argv[1]).read('browser.json').decode())", file]).toString());
  console.log("saved:", dl.suggestedFilename(), "| contains:", names, "| page data:", Object.keys(browser).join(","));
  if (!/\.ltprofile$/.test(dl.suggestedFilename()) || !names.includes("manifest.json") || !names.includes("settings.json")) throw new Error("a profile file");
  if (browser["labour.user"] !== "Tester") throw new Error("the page's data goes along");
  await dlg.getByText("✓ Saved as").waitFor();
  // taken in again on the same PC: nothing new
  await dlg.locator('input[type="file"]').setInputFiles(file);
  await dlg.locator(".profile-result").waitFor();
  console.log("same PC:", (await dlg.locator(".profile-result").innerText()).replace(/\s+/g, " "));
  if (!/Nothing new/.test(await dlg.locator(".profile-result").innerText())) throw new Error("nothing new from itself");
  // a profile from another PC (the server's answer faked: practice copies keep their log apart)
  await p.route("**/api/profile/import*", (r) => r.fulfill({ contentType: "application/json", body: JSON.stringify({
    pushes: 3, cells: 120, supervisor_rows: 27, reviews: 2, lost_time: 1, saves: 0, settings: 4, supervisor_names: 2, months: 1,
    created: "2026-12-08T17:30:00+05:30", notes: [],
    browser: { "labour.user": "Other PC", "labour.queue.Labour Entry Sheet October 2026 - DEMO X.json": "{\"inputs\":[{\"sheet\":\"1\"}],\"saved\":\"x\"}" } }) }));
  await dlg.locator('input[type="file"]').setInputFiles(file);
  await dlg.getByText("27 worker-days with their supervisor").waitFor();
  const text = (await dlg.locator(".profile-result").innerText()).replace(/\s+/g, " ");
  console.log("other PC:", text);
  const kept = await p.evaluate(() => [localStorage.getItem("labour.user"), localStorage.getItem("labour.queue.Labour Entry Sheet October 2026 - DEMO X.json")]);
  console.log("this browser's name kept:", kept[0], "| waiting entries restored:", !!kept[1]);
  if (kept[0] !== "Tester" || !kept[1]) throw new Error("name kept, waiting entries restored");
  if (!/2 supervisor names/.test(text) || !/Reload the page/.test(text)) throw new Error("what was added");
  if (SHOTS) await dlg.screenshot({ path: SHOTS + "/profile.png" });
  fs.unlinkSync(file);
  if (errs.length) throw new Error(errs.join("\n"));
  await b.close();
  console.log("profile e2e: ok");
})().catch((e) => { console.error(e); process.exit(1); });
