import test from "node:test";
import assert from "node:assert/strict";
import recorded from "../docs/recovery-sample.mjs";
import { inspectRecovery } from "../docs/recovery.mjs";

test("rebuild the recorded outcome from both runs and the per-file counts", () => {
  const report = JSON.parse(recorded);
  report.file_checkpoints.reverse();
  assert.deepEqual(inspectRecovery(report), {
    saved: 2, remaining: 3, accepted: 5008, rejected: 3, replayed: 5011,
  });
});

for (const [reason, change] of Object.entries({
  "unchanged count with a different fingerprint": x => { x.after_replay.data_fingerprint = "a".repeat(64); },
  "different figures with the same fingerprint": x => { x.before_replay.counts.sold_units++; },
  "two absent counters": x => { delete x.after_replay.counts.sold_units; delete x.before_replay.counts.sold_units; },
  "unverified flag": x => { x.idempotent_replay = "true"; },
  "missing interruption": x => { x.run_events.splice(1, 1); },
  "wrong checkpoint": x => { x.run_events[1].details.completed_files = 4; },
  "wrong event order": x => { x.run_events.reverse(); },
  "wrong final event": x => { x.run_events.at(-1).details.inserted_rows = 1; },
  "incomplete run": x => { x.runs[1].status = "failed"; },
  "missing file": x => { x.file_checkpoints.pop(); },
  "repeated file": x => { x.file_checkpoints[0] = x.file_checkpoints[1]; },
  "different file": x => { x.file_checkpoints[2].file_name = "unexpected.csv"; },
  "replay mistakenly adds data": x => { x.file_checkpoints[1].accepted_count++; },
  "inconsistent input": x => { x.file_checkpoints.at(-1).seen_count++; },
  "unreadable report": () => null,
})) {
  test("reject " + reason, () => {
    const report = JSON.parse(recorded);
    const changed = change(report);
    assert.throws(() => inspectRecovery(changed === null ? null : report), /Rapport/);
  });
}
