"""
Verify JARVIS UI packaging and optionally run a production build.
"""
import argparse
import json
from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.enterprise.build_verifier import FrontendBuildVerifier


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify JARVIS UI packaging and build readiness.")
    parser.add_argument("--build", action="store_true", help="Run npm build if dependencies are installed.")
    args = parser.parse_args()

    verifier = FrontendBuildVerifier(project_root=str(PROJECT_ROOT))
    report = verifier.build_frontend() if args.build else verifier.packaging_report()
    print(json.dumps(report, indent=2))
    return 0 if report.get("success") else 1


if __name__ == "__main__":
    raise SystemExit(main())
