import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent_core import run_agent


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("query")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    result = run_agent([{"role": "user", "content": args.query}])
    if args.json:
        print(
            json.dumps(
                {
                    "reply": result.reply,
                    "requirement": result.requirement,
                    "recommendations": result.recommendations,
                    "debug": result.debug,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        print(result.reply)


if __name__ == "__main__":
    main()

