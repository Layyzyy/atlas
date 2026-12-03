"""Create a disposable two-commit fixture repository; no reviewed code is executed."""

import argparse
from pathlib import Path

from atlas.evaluation import create_case_repo, load_cases


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", default="01-off-by-one")
    parser.add_argument("--output", type=Path, default=Path("runs/sample-repo"))
    args = parser.parse_args()
    case = next((item for item in load_cases() if item.id == args.case), None)
    if case is None:
        parser.error("Unknown case; see benchmark/cases/*.json")
    repo = create_case_repo(case, args.output)
    print(f"Created {repo}; base=atlas-base, head=HEAD")


if __name__ == "__main__":
    main()
