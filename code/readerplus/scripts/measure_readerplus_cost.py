from __future__ import annotations

import json
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from readerplus.config import ORDERS, SEMSTATE
from readerplus.generator import NativeGenerator
from src.answer_ranking_features import build_prompt

FINAL_RESULTS = ROOT / "reports" / "READERPLUS_TEST_358_FINAL.json"
FALLBACK_COST = ROOT / "reports" / "NRN_FALLBACK_COST.json"
OUT = ROOT / "reports" / "READERPLUS_COST_BREAKDOWN.json"
SOURCE = SEMSTATE / "data" / "normalized" / "math500_five_head_numeric.jsonl"


def reader_prompt_tokens(tokenizer, question: str, candidates, analysis=None) -> int:
    context = question if not analysis else f"{question}\nDecision basis:\n{analysis}"
    total = 0
    for order in ORDERS:
        options = [candidates[i] for i in order]
        body, _ = build_prompt(context, options, include_question=True)
        prompt = tokenizer.apply_chat_template(
            [{"role": "user", "content": body}],
            tokenize=False,
            add_generation_prompt=True,
            enable_thinking=False,
        )
        total += int(tokenizer(prompt, truncation=False, return_tensors="pt")["input_ids"].shape[1])
    return total


def main() -> None:
    result = json.loads(FINAL_RESULTS.read_text(encoding="utf-8"))
    fallback_cost = json.loads(FALLBACK_COST.read_text(encoding="utf-8"))
    source = {
        row["id"]: row
        for row in (
            json.loads(line)
            for line in SOURCE.read_text(encoding="utf-8").splitlines()
            if line.strip()
        )
    }

    generator = NativeGenerator()
    tokenizer = generator.native.tokenizer

    def tokenize_only(self, system: str, user: str, max_new_tokens: int, temperature: float) -> str:
        batch = self.native.tokenizer.apply_chat_template(
            [{"role": "system", "content": system}, {"role": "user", "content": user}],
            tokenize=True,
            add_generation_prompt=True,
            return_tensors="pt",
            enable_thinking=False,
        )
        encoded = batch["input_ids"] if hasattr(batch, "keys") else batch
        self.last_input_tokens += int(encoded.shape[-1])
        return "measurement-only"

    generator._generate_text = types.MethodType(tokenize_only, generator)

    records = []
    reader_first = reader_second = 0
    native_analysis = native_solution = 0

    for record in result["records"]:
        row = source[record["id"]]
        question = row["question"]
        candidates = row["candidates"]
        first = reader_prompt_tokens(tokenizer, question, candidates)
        second = 0
        analysis_input = 0
        solution_input = 0

        if record.get("route", "slow") == "slow":
            second = reader_prompt_tokens(
                tokenizer, question, candidates, analysis=record["analysis"]
            )
            generator.last_input_tokens = 0
            generator.generate_analysis(question, candidates, max_new_tokens=96)
            analysis_input = generator.last_input_tokens

            generator.last_input_tokens = 0
            generator.generate_solution(
                question,
                candidates,
                record["reader_with"]["answer_index"],
                record["analysis"],
                max_new_tokens=512,
            )
            solution_input = generator.last_input_tokens

        reader_first += first
        reader_second += second
        native_analysis += analysis_input
        native_solution += solution_input
        records.append(
            {
                "id": record["id"],
                "route": record.get("route", "slow"),
                "reader_first_input_tokens": first,
                "reader_second_input_tokens": second,
                "native_analysis_input_tokens": analysis_input,
                "native_solution_input_tokens": solution_input,
                "native_main_input_tokens": analysis_input + solution_input,
            }
        )

    native_main_input = native_analysis + native_solution
    fallback_input = int(fallback_cost["test"]["input_tokens"])
    fallback_output = int(fallback_cost["test"]["generated_tokens"])
    native_main_output = int(result["native_main_generated_tokens"])
    reader_input = reader_first + reader_second
    total_input = reader_input + native_main_input + fallback_input
    total_output = native_main_output + fallback_output

    summary = {
        "count": result["count"],
        "fast_count": result["fast_count"],
        "slow_count": result["slow_count"],
        "reader": {
            "first_pass_input_tokens": reader_first,
            "second_pass_input_tokens": reader_second,
            "total_input_tokens": reader_input,
            "generated_tokens": 0,
        },
        "native_main": {
            "analysis_input_tokens": native_analysis,
            "solution_input_tokens": native_solution,
            "input_tokens": native_main_input,
            "generated_tokens": native_main_output,
        },
        "fallback": {
            "calls": int(fallback_cost["test"]["calls"]),
            "input_tokens": fallback_input,
            "generated_tokens": fallback_output,
            "seconds": float(fallback_cost["test"]["seconds"]),
        },
        "combined": {
            "input_tokens": total_input,
            "generated_tokens": total_output,
            "total_tokens": total_input + total_output,
            "nrn_seconds": float(result["nrn_seconds"]),
            "fallback_seconds": float(fallback_cost["test"]["seconds"]),
            "seconds": float(result["nrn_seconds"]) + float(fallback_cost["test"]["seconds"]),
        },
        "records": records,
        "note": (
            "Reader token counts are exact tokenizer counts for the four cyclic option orders; "
            "Native analysis and solution input counts use the exact production prompt builders. "
            "No generation was performed in this measurement pass. Fallback counts are from "
            "NRN_FALLBACK_COST.json."
        ),
    }
    OUT.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: summary[k] for k in ("reader", "native_main", "fallback", "combined")}, ensure_ascii=False, indent=2))
    print("wrote", OUT)


if __name__ == "__main__":
    main()
