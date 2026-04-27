import argparse
import json
from pathlib import Path
from typing import Any, Dict


TARGET_FIELDS = ("cognitive_dimension", "difficulty")


def fix_payload(data: Dict[str, Any]) -> int:
    changed = 0
    for question_set in data.get("sets", []):
        for question in question_set.get("questions", []):
            for field in TARGET_FIELDS:
                if question.get(field) is None:
                    question[field] = ""
                    changed += 1
    return changed


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Fix null enum fields in question bank JSON."
    )
    parser.add_argument("input", help="Path to question bank JSON file.")
    parser.add_argument(
        "--in-place",
        action="store_true",
        help="Overwrite the input file instead of writing <input>.fixed.json",
    )
    parser.add_argument(
        "--indent",
        type=int,
        default=2,
        help="Indent size for JSON output (default: 2).",
    )
    args = parser.parse_args()

    input_path = Path(args.input)
    with input_path.open("r", encoding="utf-8") as f:
        payload = json.load(f)

    changed_count = fix_payload(payload)

    output_path = input_path if args.in_place else input_path.with_suffix(".fixed.json")
    with output_path.open("w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=args.indent)
        f.write("\n")

    print(f"updated_fields={changed_count}")
    print(f"output={output_path}")


if __name__ == "__main__":
    main()
