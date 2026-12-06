"""Exercise practice wiring for two decisions without retaining a large dummy tape."""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import referee.run
from referee.__main__ import main

referee.run.MAX_RUN_FRAMES = 24
with tempfile.TemporaryDirectory(prefix="contra-check-") as tmp:
    out = Path(tmp) / "practice"
    result = main(["practice", "--p1", "dummy:random:1", "--p2", "dummy:random:2",
                   "--runs", "1", "--out", str(out)])
    records = [json.loads(line) for line in (out / "run1" / "records.jsonl").read_text().splitlines()]
    assert result == 2 and records[-1] == {"type": "pause", "reason": "stuck", "player": None}, records[-1]
    assert sum(r["type"] == "decision" and bool(r.get("frame_hashes")) for r in records) == 2
print("ok   two dummy decisions, screenshots and tape written")
