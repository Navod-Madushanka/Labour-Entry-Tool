// The print list's order (src/cardOrder.ts): by calling name, naturally. Made-up names.
//   node tests/cardorder.test.cjs
const { buildSync } = require("esbuild");
const path = require("path"), os = require("os"), fs = require("fs");
const assert = require("assert/strict");
const dir = fs.mkdtempSync(path.join(os.tmpdir(), "cardorder-"));
buildSync({ entryPoints: [path.join(__dirname, "../src/cardOrder.ts")], bundle: true, format: "cjs", platform: "node", outfile: path.join(dir, "o.cjs"), logLevel: "error" });
const { inCallingNameOrder } = require(path.join(dir, "o.cjs"));

assert.deepEqual(
  inCallingNameOrder(["INM-10", "INM-02", "INM-01 M", "INM-01", "EXM-03", "inm-03"]),
  ["EXM-03", "INM-01", "INM-01 M", "INM-02", "inm-03", "INM-10"],
);
assert.deepEqual(inCallingNameOrder(["7000", "5007", "5005"]), ["5005", "5007", "7000"]);
assert.deepEqual(inCallingNameOrder(["INB-01 CH", "INB-01"]), ["INB-01", "INB-01 CH"]);
console.log("card order: all passed");
