"""Independent closed-form check of a synthetic table sum."""
import sys
from pathlib import Path


if __name__ == "__main__":
    n = int(sys.argv[1])
    actual = int(Path("input0").read_text())
    Path("result").write_text("PASS\n" if actual == n*(n+1)//2 else "FAIL\n")
