"""Print a proposed local demo policy for inspection. No execution or approval."""
import json
import sys
from pathlib import Path
from lab import file_hash


def demo():
    root = Path(__file__).resolve().parent
    program = Path(sys.executable).resolve()
    templates = {}
    for name, role in (("sum", "build"), ("formula", "check")):
        script = root/f"lab_{role}.py"
        templates[name] = dict(program=str(program), program_sha256=file_hash(program),
                               script=str(script), script_sha256=file_hash(script), role=role,
                               cpu=1, memory_mb=128, timeout_s=10, exclusive=None,
                               range=[1, 100000], reuse=role == "build")
    return dict(schema=1, cpu=2, memory_mb=256, workers=2, templates=templates)


if __name__ == "__main__":
    print(json.dumps(demo(), indent=2))
