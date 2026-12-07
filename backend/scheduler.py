# -*- coding: utf-8 -*-
"""Scheduler + watchdog del worker.

Crea jobs para schedules vencidos y reencola jobs running huérfanos.
Uso:
    python scheduler.py --once
    python scheduler.py
"""
from __future__ import annotations

import argparse
import time

from app.database import SessionLocal
from app.services.schedules import requeue_stale_jobs, run_due_schedules


def tick() -> None:
    db = SessionLocal()
    try:
        results = run_due_schedules(db)
        stale = requeue_stale_jobs(db)
        db.commit()
        if results or stale:
            print(f"schedules={results} stale_requeued={stale}", flush=True)
    finally:
        db.close()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--seconds", type=int, default=30)
    args = parser.parse_args()
    while True:
        tick()
        if args.once:
            break
        time.sleep(args.seconds)


if __name__ == "__main__":
    main()
