"""Runs the spike's pytest suite INSIDE `nitric start`, as a Nitric service,
so it gets the SERVICE_ADDRESS that `nitric start` assigns to each service.
Writes spike-out/done.json when finished, which tells spike.py to stop."""
import json
import os
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "spike-out"
OUT.mkdir(exist_ok=True)
sys.path.insert(0, str(ROOT))

result = {
    "service_address": os.environ.get("SERVICE_ADDRESS"),
    "nitric_environment": os.environ.get("NITRIC_ENVIRONMENT"),
    "python": sys.version.split()[0],
}
try:
    import pytest
    rc = pytest.main(["-q", "-p", "no:cacheprovider", "-o", "console_output_style=classic",
                      str(ROOT / "tests"), f"--junit-xml={OUT / 'report.xml'}"])
    result["pytest_exit"] = int(rc)
except BaseException:
    result["error"] = traceback.format_exc()
(OUT / "done.json").write_text(json.dumps(result, indent=2))
