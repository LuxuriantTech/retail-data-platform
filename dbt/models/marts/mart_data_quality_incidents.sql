select
    quarantine_id,
    record_type,
    source_file,
    source_line,
    error_code,
    error_detail,
    run_id,
    quarantined_at
from {{ source('raw', 'quarantine_events') }}
