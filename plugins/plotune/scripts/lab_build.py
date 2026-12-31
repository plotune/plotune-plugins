"""Synthetic calibration table. No hardware or external data."""
import sys
from pathlib import Path


if __name__ == "__main__":
    n = int(sys.argv[1])
    Path("result").write_text(str(sum(range(n+1))))
