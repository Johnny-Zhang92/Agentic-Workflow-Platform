from __future__ import annotations

import os
import tempfile
from pathlib import Path

os.environ.setdefault("ARP_LLM_MODE", "mock")
os.environ.setdefault("RUNNER_URL", "")
_tmp = Path(tempfile.mkdtemp(prefix="arp-test-"))
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_tmp}/arp.db")
os.environ.setdefault("ARTIFACT_ROOT", str(_tmp / "artifacts"))
os.environ.setdefault("EXPERIMENT_ROOT", str(_tmp / "experiments"))
os.environ.setdefault("ARP_HOME", str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("ARP_GATE_TIMEOUT", "120")
