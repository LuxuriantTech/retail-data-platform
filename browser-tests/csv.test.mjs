import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import sample from "../docs/sample.mjs";
import { readCSV, cents } from "../docs/csv.mjs";
test("Download and embedded examples agree", () => {
  assert.equal(
    readFileSync(new URL("../docs/sample.csv", import.meta.url), "utf8"),
    sample,
  );
});
test("Quoted delimiters, decimal commas, bad rows and duplicates", () => {
  const data = readCSV(
    '\ufeffid;value\r\n"b;""x";1,20\r\nc;\r\nc;4\r\nc;4\r\nd;"broken\r\nx;4;5',
    "id,value",
    ([id, v]) => ({ id, value: cents(v) }),
    6,
  );
  assert.deepEqual(data.rows, [
    { id: 'b;"x', value: 120, line: 2 },
    { id: "c", value: 400, line: 4 },
  ]);
  assert.equal(data.issues.length, 4);
});
test("Bad schema, excessive rows, prices and empty input fail closed", () => {
  for (const csv of ["a,b\na,b", "id,x\n", "id,x\na,b\nc,d"])
    assert.throws(() => readCSV(csv, "id,x", ([id]) => ({ id }), 1));
  for (const n of ["-1", "1.999", "1e3", "1,0,1", "Infinity"])
    assert.throws(() => cents(n));
});
