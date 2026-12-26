// Only the two-run demo.sh format is supported. A consistent export is not
// evidence of who generated it. No PostgreSQL connection runs in this page.
const files = ["atlas.csv", "boreal.json", "cedar.csv", "sales.csv", "stock.json"];
const countKeys = ["anomalies", "current_offers", "offer_versions", "quarantine_events",
  "raw_events", "sold_units", "stock_daily_rows"];
const count = n => Number.isSafeInteger(n) && n >= 0;

function check(condition, reason) {
  if (!condition) throw new Error("Rapport refusé. " + reason);
}

export function inspectRecovery(report) {
  check(report?.format_version === 1 && report.intentional_failure_exit_code === 75 &&
    report.intentional_failure_observed === true && report.idempotent_replay === true &&
    Array.isArray(report.runs) && report.runs.length === 2 &&
    Array.isArray(report.run_events) && report.run_events.length === 6 &&
    Array.isArray(report.file_checkpoints) && report.file_checkpoints.length === 10,
  "Utilisez le fichier run-report.json produit par demo.sh.");

  const [resume, replay] = ["demo-resume", "demo-replay"];
  const events = report.run_events;
  const sequence = ["started", "intentional_failure", "resumed", "completed", "started", "completed"];
  check(sequence.every((name, i) => events[i]?.event_type === name &&
    events[i].run_id === (i < 4 ? resume : replay)) &&
    events[1].details?.completed_files === 2 && events[2].details?.previous_status === "failed",
  "L’arrêt après deux fichiers et la reprise ne sont pas confirmés.");

  const [before, after] = [report.before_replay, report.after_replay];
  check(typeof before?.data_fingerprint === "string" &&
    /^[a-f0-9]{64}$/.test(before.data_fingerprint) &&
    before.data_fingerprint === after?.data_fingerprint,
  "Les empreintes avant et après le rejeu sont absentes ou différentes.");
  check(countKeys.every(k => count(before.counts?.[k]) && before.counts[k] === after.counts?.[k]),
    "Les compteurs avant et après le rejeu sont incomplets ou différents.");

  function readRun(id, mode, start, end) {
    const run = report.runs.find(r => r?.run_id === id);
    check(run?.status === "completed" && run.mode === mode && run.files_completed === files.length &&
      run.resume_count === (id === resume ? 1 : 0) && events[start].details?.mode === mode,
    "Une exécution manque ou reste inachevée.");
    const rows = files.map(name => report.file_checkpoints.find(row =>
      row?.run_id === id && row.file_name === name));
    check(rows.every(row => row?.status === "completed" && count(row.seen_count) &&
      count(row.accepted_count) && count(row.quarantined_count) && count(row.duplicate_count) &&
      row.accepted_count + row.quarantined_count + row.duplicate_count === row.seen_count),
    "Il manque un fichier ou son décompte est incohérent.");
    // The resumed completion event counts only files processed after restart.
    const active = id === resume ? rows.slice(events[1].details.completed_files) : rows;
    const final = events[end].details;
    for (const [summary, column] of [["inserted_rows", "accepted_count"],
      ["quarantined_rows", "quarantined_count"], ["duplicate_rows", "duplicate_count"]]) {
      const total = active.reduce((sum, r) => sum + r[column], 0);
      check(count(total) && total === final?.[summary], "Le bilan ne correspond pas aux fichiers.");
    }
    return rows;
  }

  const original = readRun(resume, "normal", 0, 3);
  const repeated = readRun(replay, "replay", 4, 5);
  const accepted = original.reduce((sum, r) => sum + r.accepted_count, 0);
  const rejected = original.reduce((sum, r) => sum + r.quarantined_count, 0);
  check(accepted === before.counts.raw_events && rejected === before.counts.quarantine_events &&
    original.every(r => r.duplicate_count === 0) && count(accepted + rejected),
  "Le total du premier import ne correspond pas aux événements.");
  check(repeated.every((r, i) => r.duplicate_count === original[i].seen_count &&
    r.accepted_count === 0 && r.quarantined_count === 0),
  "Le rejeu ne retrouve pas exactement les mêmes lignes.");
  const saved = events[1].details.completed_files;
  return { saved, remaining: files.length - saved, accepted, rejected, replayed: accepted + rejected };
}
