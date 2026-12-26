// Unmodified JSON from bash demo.sh dist/demo (default synthetic batch).
export default String.raw`{
  "after_replay": {
    "counts": {
      "anomalies": 16,
      "current_offers": 6,
      "offer_versions": 9,
      "quarantine_events": 3,
      "raw_events": 5008,
      "sold_units": 10033.0,
      "stock_daily_rows": 102
    },
    "data_fingerprint": "c2dfc305e266bf24b3ece33d7a4daa08f67977ea2187637dd3450034f3bdf745"
  },
  "before_replay": {
    "counts": {
      "anomalies": 16,
      "current_offers": 6,
      "offer_versions": 9,
      "quarantine_events": 3,
      "raw_events": 5008,
      "sold_units": 10033.0,
      "stock_daily_rows": 102
    },
    "data_fingerprint": "c2dfc305e266bf24b3ece33d7a4daa08f67977ea2187637dd3450034f3bdf745"
  },
  "file_checkpoints": [
    {
      "accepted_count": 0,
      "duplicate_count": 5,
      "file_name": "atlas.csv",
      "quarantined_count": 0,
      "run_id": "demo-replay",
      "seen_count": 5,
      "status": "completed"
    },
    {
      "accepted_count": 0,
      "duplicate_count": 3,
      "file_name": "boreal.json",
      "quarantined_count": 0,
      "run_id": "demo-replay",
      "seen_count": 3,
      "status": "completed"
    },
    {
      "accepted_count": 0,
      "duplicate_count": 3,
      "file_name": "cedar.csv",
      "quarantined_count": 0,
      "run_id": "demo-replay",
      "seen_count": 3,
      "status": "completed"
    },
    {
      "accepted_count": 0,
      "duplicate_count": 2500,
      "file_name": "sales.csv",
      "quarantined_count": 0,
      "run_id": "demo-replay",
      "seen_count": 2500,
      "status": "completed"
    },
    {
      "accepted_count": 0,
      "duplicate_count": 2500,
      "file_name": "stock.json",
      "quarantined_count": 0,
      "run_id": "demo-replay",
      "seen_count": 2500,
      "status": "completed"
    },
    {
      "accepted_count": 4,
      "duplicate_count": 0,
      "file_name": "atlas.csv",
      "quarantined_count": 1,
      "run_id": "demo-resume",
      "seen_count": 5,
      "status": "completed"
    },
    {
      "accepted_count": 3,
      "duplicate_count": 0,
      "file_name": "boreal.json",
      "quarantined_count": 0,
      "run_id": "demo-resume",
      "seen_count": 3,
      "status": "completed"
    },
    {
      "accepted_count": 3,
      "duplicate_count": 0,
      "file_name": "cedar.csv",
      "quarantined_count": 0,
      "run_id": "demo-resume",
      "seen_count": 3,
      "status": "completed"
    },
    {
      "accepted_count": 2499,
      "duplicate_count": 0,
      "file_name": "sales.csv",
      "quarantined_count": 1,
      "run_id": "demo-resume",
      "seen_count": 2500,
      "status": "completed"
    },
    {
      "accepted_count": 2499,
      "duplicate_count": 0,
      "file_name": "stock.json",
      "quarantined_count": 1,
      "run_id": "demo-resume",
      "seen_count": 2500,
      "status": "completed"
    }
  ],
  "format_version": 1,
  "idempotent_replay": true,
  "intentional_failure_exit_code": 75,
  "intentional_failure_observed": true,
  "run_events": [
    {
      "created_at": "2026-12-26 01:01:25.976465+01",
      "details": {
        "mode": "normal"
      },
      "event_type": "started",
      "run_id": "demo-resume"
    },
    {
      "created_at": "2026-12-26 01:01:25.992009+01",
      "details": {
        "completed_files": 2
      },
      "event_type": "intentional_failure",
      "run_id": "demo-resume"
    },
    {
      "created_at": "2026-12-26 01:01:26.128173+01",
      "details": {
        "previous_status": "failed"
      },
      "event_type": "resumed",
      "run_id": "demo-resume"
    },
    {
      "created_at": "2026-12-26 01:01:26.234145+01",
      "details": {
        "duplicate_rows": 0,
        "inserted_rows": 5001,
        "quarantined_rows": 2
      },
      "event_type": "completed",
      "run_id": "demo-resume"
    },
    {
      "created_at": "2026-12-26 01:01:31.664439+01",
      "details": {
        "mode": "replay"
      },
      "event_type": "started",
      "run_id": "demo-replay"
    },
    {
      "created_at": "2026-12-26 01:01:31.730081+01",
      "details": {
        "duplicate_rows": 5011,
        "inserted_rows": 0,
        "quarantined_rows": 0
      },
      "event_type": "completed",
      "run_id": "demo-replay"
    }
  ],
  "runs": [
    {
      "completed_at": "2026-12-26 01:01:26.233993+01",
      "failure_reason": null,
      "files_completed": 5,
      "mode": "normal",
      "resume_count": 1,
      "run_id": "demo-resume",
      "started_at": "2026-12-26 01:01:25.976136+01",
      "status": "completed"
    },
    {
      "completed_at": "2026-12-26 01:01:31.729862+01",
      "failure_reason": null,
      "files_completed": 5,
      "mode": "replay",
      "resume_count": 0,
      "run_id": "demo-replay",
      "started_at": "2026-12-26 01:01:31.664095+01",
      "status": "completed"
    }
  ]
}
`;
