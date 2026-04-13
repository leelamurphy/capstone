#bruteForce.py
import itertools
import time
import tracemalloc
import json
from z3 import Solver, sat, Distinct
from puzzles.llm import call_llm
import re

def build_bruteforce_prompt(attributes, clues_text, num_houses):

    prompt = f"You are solving a logic puzzle with {num_houses} houses, numbered 0 to {num_houses - 1}.\n\n"
    prompt += "Rules:\n"
    prompt += "- Each house has exactly one value per category.\n"
    prompt += "- Each value appears in exactly one house (no repeats).\n\n"
    prompt += "Categories and their possible values:\n"

    for category, values in attributes.items():
        prompt += f"  {category}: {', '.join(str(v) for v in values)}\n"

    prompt += "\nClues:\n"
    for clue in clues_text:
        prompt += f"  - {clue}\n"

    total_candidates = 1
    import math
    for vals in attributes.values():
        total_candidates *= math.factorial(len(vals))

    prompt += f"""
Step 1: There are {total_candidates} possible assignments (all permutations of each category).
Step 2: Filter to only those that satisfy ALL clues above.
Step 3: Return ONLY the valid solutions as a JSON array.

Each solution is a flat dictionary mapping each value name to its house number (0-based).
Example for a 2-house puzzle with Color=[red,blue] and Pet=[dog,cat]:
[{{"red": 0, "blue": 1, "dog": 0, "cat": 1}}, {{"red": 1, "blue": 0, "dog": 1, "cat": 0}}]

Return ONLY the JSON array. No explanation, no markdown.
"""
    return prompt

def parse_llm_output(llm_output):

    if isinstance(llm_output, list):
        return llm_output

    clean = re.sub(r"```(?:json)?", "", llm_output).strip()

    try:
        candidates = json.loads(llm_output)
        if isinstance(candidates, list):
            return candidates
        print("LLM returned JSON but not a list. Treating as empty.")
        return []
    except json.JSONDecodeError:
        print("LLM output could not be parsed as JSON. Raw text returned:")
        print(llm_output)
        return []

def run_brute_force_pipeline(attributes, clue_fns, clues_text, num_houses, skip_llm=False):

    if skip_llm:
        print("Skipping LLM call (debug mode)")
        return {"llm_candidates": [], "num_candidates": 0}

    prompt = build_bruteforce_prompt(attributes, clues_text, num_houses)

    tracemalloc.start()
    start_time = time.time()

    llm_result = call_llm(prompt)

    runtime = time.time() - start_time
    current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    raw_text = ""
    parsed_blocks = llm_result.get("parsed", [])

    llm_candidates = []

    if (isinstance(parsed_blocks, list) and
        len(parsed_blocks) > 0 and
        isinstance(parsed_blocks[0], dict) and
        not any(k in parsed_blocks[0] for k in ("solutions", "candidates", "constraints", "categories"))):
        llm_candidates = parsed_blocks

    else:
        for block in parsed_blocks:
            if isinstance(block, list):
                llm_candidates = block
                break
            elif isinstance(block, dict):
                for key in ("solutions", "candidates", "results", "answers"):
                    if key in block and isinstance(block[key], list):
                        llm_candidates = block[key]
                        break
                break
            elif isinstance(block, str):
                clean = re.sub(r"```(?:json)?|```", "", block).strip()
                try:
                    parsed = json.loads(clean)
                    if isinstance(parsed, list):
                        llm_candidates = parsed
                except json.JSONDecodeError:
                    print("Could not parse string block:", clean[:200])
                break

    print(f"LLM returned {len(llm_candidates)} candidates")

    tokens_used = "N/A"
    if llm_result.get("usage") is not None:
        tokens_used = getattr(llm_result["usage"], "total_tokens", "N/A")

    print(f"LLM call completed in {runtime:.2f}s, peak memory: {peak/1024:.2f} KB, tokens used: {tokens_used}")
    print(f"LLM returned {len(llm_candidates)} candidates")

    return {
        "llm_candidates": llm_candidates,
        "num_candidates": len(llm_candidates),
        "runtime_seconds": runtime,
        "peak_memory_mb": peak / 1024,
        "tokens_used": tokens_used
    }