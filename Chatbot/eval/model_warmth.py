"""Measure one first-after-unload generation and two repeated warm generations.

Run `ollama stop MODEL` first when a true cold load is desired. This script
does not unload a model used by another application.
"""

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.llm import OllamaLLM


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="llama3.2:3b")
    parser.add_argument("--output", type=Path, default=ROOT / "eval/reports/model_warmth.json")
    args = parser.parse_args()
    client = OllamaLLM(model=args.model)
    rows = []
    for trial in range(3):
        result = client.generate("In one short sentence, explain why standing water can attract mosquitoes.")
        rows.append({"trial": trial + 1, **{k: result.get(k) for k in (
            "success", "latency_ms", "load_duration_ms", "prompt_eval_duration_ms",
            "eval_duration_ms", "prompt_tokens", "completion_tokens", "tokens_per_second",
        )}})
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps({"model": args.model, "trials": rows}, indent=2), encoding="utf-8")
    print(json.dumps({"model": args.model, "trials": rows}, indent=2))


if __name__ == "__main__":
    main()
