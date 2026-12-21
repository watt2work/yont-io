"""One independently supervised process per rule or model role."""

import argparse
import logging
import time

from yont_io.config import settings

from .conditioning import process_windows, score_jobs
from .store import connect


def once(role):
    with connect(settings.database_url) as db:
        if role == "rule":
            key = db.execute(
                """SELECT site_id,equipment_id,source,epoch, now() AS watermark FROM condition_dirty
                WHERE site_id=%s AND window_start+interval '5 minutes'<=now() ORDER BY window_start LIMIT 1""",
                (settings.site_id,),
            ).fetchone()
            if not key:
                return 0
            return process_windows(
                db,
                key["site_id"],
                key["equipment_id"],
                key["source"],
                key["epoch"],
                key["watermark"],
                limit=2,
            )
        key = db.execute(
            """SELECT f.site_id,f.equipment_id FROM condition_score_jobs j JOIN condition_features f USING(feature_id)
            WHERE f.site_id=%s AND j.status='pending' ORDER BY f.window_start LIMIT 1""",
            (settings.site_id,),
        ).fetchone()
        return score_jobs(db, key["site_id"], key["equipment_id"], limit=8) if key else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("role", choices=["rule", "model"])
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    while True:
        try:
            work = once(args.role)
        except Exception:
            if args.once:
                raise
            logging.exception("Condition worker transaction rolled back; retrying")
            time.sleep(5)
        else:
            if args.once:
                print(work)
                break
            if not work:
                time.sleep(1)
