from __future__ import annotations

import argparse
from pathlib import Path

from fyralis.entity_resolution.promotion_calibration import build_promotion_calibration


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_bytes(build_promotion_calibration(args.input))


if __name__ == "__main__":
    main()
