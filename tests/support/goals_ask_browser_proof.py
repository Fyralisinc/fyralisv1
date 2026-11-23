"""Existing company product fixture, with Work polling paused before startup.

Goal/Ask/source/report flows use ordinary native product routes. All semantic choices
are authored fixture data, outbound network is blocked, and no Learning worker is installed.
"""

import argparse
from pathlib import Path

from tests.support import workflow_teaching_browser as existing


class GoalsAskPilot(existing.Pilot):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.paused.set()
        assert self.runtime.learning_worker is None
        assert self.runtime.scientific_learning_loop is None


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receipts", type=Path, required=True)
    parser.add_argument("--port", type=int, default=5209)
    parser.add_argument("--lifetime-seconds", type=int, default=1800)
    parser.add_argument("--continue-from", type=Path)
    args = parser.parse_args()
    args.readback_from = None
    args.scenario = "company"
    existing.Pilot = GoalsAskPilot
    existing.serve(args)
