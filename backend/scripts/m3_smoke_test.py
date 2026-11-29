"""M3 smoke check: expose 2 clearly-tagged smoke IDs on docs_format_aa and send matching events.

Run from repo root:
  .\\.venv\\Scripts\\python.exe -m backend.scripts.m3_smoke_test
"""

from __future__ import annotations

import uuid

from backend.config import get_settings
from backend.flagsmith_client import FlagsmithService


def main() -> None:
    settings = get_settings()
    if not settings.flagsmith_environment_key:
        raise SystemExit("FLAGSMITH_ENVIRONMENT_KEY is not set in .env")

    fs = FlagsmithService(settings)
    flag_name = settings.flagsmith_aa_flag_name  # docs_format_aa — keeps real experiment clean!
    batch_tag = uuid.uuid4().hex[:6]
    smoke_ids = [f"aa_smoke_{batch_tag}_01", f"aa_smoke_{batch_tag}_02"]

    try:
        for idx, run_id in enumerate(smoke_ids):
            ev = fs.evaluate_experiment(flag_name, identifier=run_id)
            # Track 1 conversion + 1 non-conversion so both occurrence & mean pipelines receive real smoke traffic
            is_success = idx == 0
            steps = 2 if is_success else 5
            tokens = 1200 if is_success else 2400
            events = fs.track_metric_events(
                identifier=run_id,
                success=is_success,
                steps=steps,
                total_tokens=tokens,
            )
            print(
                f"SMOKE RUN id={run_id} flag={flag_name} variant={ev.variant} "
                f"in_experiment={ev.in_experiment} exposure_recorded={ev.exposure_recorded} "
                f"events={[e['event'] for e in events]}"
            )
    finally:
        fs.flush_and_close()


if __name__ == "__main__":
    main()
