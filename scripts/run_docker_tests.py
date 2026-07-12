from __future__ import annotations

import os
import subprocess
import sys


def main() -> None:
    environment = os.environ.copy()
    environment["SENTINELRISK_RUN_DOCKER_TESTS"] = "1"
    command = [sys.executable, "-m", "pytest", "tests/e2e", "-m", "docker"]
    raise SystemExit(subprocess.call(command, env=environment))


if __name__ == "__main__":
    main()
