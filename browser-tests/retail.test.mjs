import test from "node:test";
import assert from "node:assert/strict";
import { load } from "../docs/engine.mjs";
import sample from "../docs/sample.mjs";
test("Reconcile totals in cents, including the loss and excluding the invalid sale", () => {
  const x = load(sample);
  assert.deepEqual(
    [x.revenue, x.margin, x.alerts, x.issues.length, x.rows.length],
    [500610, 157480, 3, 1, 8],
  );
  assert.equal(x.rows[5].margin, -2500);
  assert.equal(x.rows[2].alert, "Rupture");
});
test("Distinct SKUs only, and the threshold is inclusive", () => {
  const x = load(
    sample.split("\n")[0] + "\ns,a,3,1.10,0.10,3,3\ns,b,3,100,1,3,3",
  );
  assert.deepEqual(
    [x.revenue, x.margin, x.alerts, x.issues.length],
    [330, 300, 1, 1],
  );
});
