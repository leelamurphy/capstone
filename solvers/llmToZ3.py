#llmToZ3.py
from datetime import datetime
from solvers.z3Reference import solve_csp
from puzzles.llm import call_llm, flatten_assignment
from puzzles.generator import generate_zebra_csp
#from puzzles.schemas import flatten_assignment
import time
import json
import re
from z3 import IntVal, And, Or, Not
from z3 import Solver, Int, Or, And, Distinct, Implies, Sum, sat
import tracemalloc

def normalize_var(name):
    """Normalize category/value names to be safe Python identifiers for Z3."""
    return re.sub(r"\W|^(?=\d)", "_", str(name))

def normalize_constraints(raw_constraints, n, verbose=False):
    normalized = []

    for c in raw_constraints:
        try:
            if "type" in c:
                alias_map = {
                    "next_to": "neighbor",
                    "adjacent": "neighbor",
                    "adj": "neighbor",
                    "neighbors": "neighbor",
                    "immediately_left": "ImmediateLeft",
                    "immediately_right": "ImmediateRight",
                    "left_of": "ImmediateLeft",
                    "right_of": "ImmediateRight",
                    "same_house": "eq",
                    "same": "eq",
                    "equal": "eq",
                    "position": "at_position",
                    "at": "at_position",
                    "not_equal": "neq",
                    "different": "neq",
                    "next": "neighbor",
                    "right": "ImmediateRight",
                    "left": "ImmediateLeft",
                    "immediate_left": "ImmediateLeft",
                    "immediate_right": "ImmediateRight"
                }
                c = dict(c)
                c["type"] = alias_map.get(c["type"], c["type"])
                normalized.append(c)
                continue

            if "neighbor" in c:
                vals = c["neighbor"]
                normalized.append({
                    "type": "neighbor",
                    "var1_cat": vals[0],
                    "var1_val": vals[1],
                    "var2_cat": vals[2],
                    "var2_val": vals[3]
                })
                continue

            if "distinct_categories" in c:
                val = c["distinct_categories"]
                normalized.append({
                    "type": "distinct_categories",
                    "categories": [val] if isinstance(val, str) else val
                })
                continue

            if "range" in c:
                start, end = c["range"]
                normalized.append({
                    "type": "range",
                    "start": start,
                    "end": end
                })
                continue

            if verbose:
                print(f"⚠️ Unknown constraint format: {c}")

        except Exception as e:
            if verbose:
                print(f"⚠️ Failed to normalize constraint {c}: {e}")

    return normalized

def llm_to_z3_pipeline(puzzle_text, attributes, clues_text, ground_truth_solutions, n, verbose=True):

    start_time = time.time()
    tracemalloc.start()
    llm_call_start = datetime.now()

    prompt = f"""
Convert the puzzle below into JSON with this exact structure:
{{
  "categories": {{"Color": ["red", "blue"], "Pet": ["dog", "cat"]}},
  "constraints": [
    {{"type": "eq", "var1_cat": "Color", "var1_val": "red", "var2_cat": "Pet", "var2_val": "dog"}},
    ...
  ]
}}

Puzzle:
Houses: {n} (numbered 0 to {n-1})
Categories: {json.dumps(attributes)}
Clues:
{chr(10).join(f'- {c}' for c in clues_text)}

Return ONLY valid JSON. No explanation, no markdown.
"""
    llm_response = call_llm(prompt)
    tokens_used = "N/A"
    if llm_response.get("usage") is not None:
        tokens_used = getattr(llm_response["usage"], "total_tokens", "N/A")

    try:
        parsed = llm_response.get("parsed", [])
        if not parsed:
            raise ValueError("Empty parsed response")

        first = parsed[0]
        if isinstance(first, dict):
            llm_output = first
        elif isinstance(first, str):
            clean = re.sub(r"```(?:json)?|```", "", first).strip()
            llm_output = json.loads(clean)
        else:
            raise ValueError(f"Unexpected parsed type: {type(first)}")
    except Exception as e:
        if verbose:
            print(f"LLM output could not be parsed: {e}")
            print(llm_response)
        return {'z3_solution': None, 'llm_output': llm_response, 
                'success': False, 'constraints_added': 0, 'constraint_coverage': 0}

    runtime = time.time() - start_time
    current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    raw_constraints = llm_output.get("constraints", [])
    constraints = normalize_constraints(raw_constraints, n, verbose)

    if verbose:
        print("\n--- Normalized Constraints ---")
        print(constraints)

    try:
        solver = Solver()
        categories_source = llm_output.get("categories", attributes)
        vars = {
            cat: {val: Int(f"{normalize_var(cat)}_{normalize_var(val)}") for val in vals}
            for cat, vals in categories_source.items()
        }

        constraints_added = 0

        for cat in vars:
            solver.add(Distinct(list(vars[cat].values())))
        for cat in vars:
            for v in vars[cat].values():
                solver.add(v >= 0, v <= n - 1)

        for c in constraints:
            try:
                t = c["type"]

                if t == "distinct_categories":
                    for cat in c.get("categories", vars.keys()):
                        solver.add(Distinct(list(vars[cat].values())))
                        constraints_added += 1

                elif t == "range":
                    start = c.get("start", 0)
                    end = c.get("end", n - 1)
                    for cat in vars:
                        for v in vars[cat].values():
                            solver.add(v >= start, v <= end)
                            constraints_added += 1

                elif t == "at_position":
                    var_cat = c.get("var1_cat") or c.get("var_cat")
                    var_val = c.get("var1_val") or c.get("var_val")
                    position = c.get("position")
                    if var_cat and var_val and position is not None:
                        solver.add(vars[var_cat][var_val] == int(position))
                        constraints_added += 1

                else:
                    var1_cat = c.get("var1_cat")
                    var2_cat = c.get("var2_cat")
                    var1_val = c.get("var1_val")
                    var2_val = c.get("var2_val")

                    if not all([var1_cat, var2_cat, var1_val, var2_val]):
                        if verbose:
                            print(f"⚠️ Skipping incomplete constraint: {c}")
                        continue

                    a = vars[var1_cat][var1_val]
                    b = vars[var2_cat][var2_val]

                    if t == "eq":
                        solver.add(a == b)
                    elif t == "neq":
                        solver.add(a != b)
                    elif t == "eq_offset":
                        solver.add(a == b + c.get("offset", 0))
                    elif t == "ImmediateLeft":
                        solver.add(a == b - 1)
                    elif t == "ImmediateRight":
                        solver.add(a == b + 1)
                    elif t == "leftOf":
                        solver.add(a < b)
                    elif t == "rightOf":
                        solver.add(a > b)
                    elif t == "neighbor":
                        solver.add(Or(a == b - 1, a == b + 1))
                    elif t == "abs_diff":
                        solver.add(abs(a - b) == c.get("diff", 0))
                    else:
                        if verbose:
                            print(f"⚠️ Unsupported type: {t}")
                        continue

                    constraints_added += 1

            except Exception as e:
                if verbose:
                    print(f"⚠️ Failed constraint {c}: {e}")

        def enumerate_from_solver(solver, vars_dict, max_solutions=50):
            """Enumerate all solutions directly, returning flat dicts."""
            results = []
            temp = Solver()
            temp.add(solver.assertions())
    
            while temp.check() == sat:
                model = temp.model()
                sol = {}
                block = []
                for cat, val_dict in vars_dict.items():
                    for val, var in val_dict.items():
                        result = model.eval(var, model_completion=True)
                        sol[f"{cat}_{val}"] = result.as_long()
                        block.append(var != result)
                results.append(sol)
                temp.add(Or(block))
                if len(results) >= max_solutions:
                    print(f"⚠️ Hit solution cap of {max_solutions}, stopping enumeration")
                    break
            return results

        solutions_flat = enumerate_from_solver(solver, vars)
        ground_flat = ground_truth_solutions

        def _normalize_sol(sol):
            """Strip to just value->position, ignoring category prefix."""
            return frozenset((k.split("_", 1)[-1], v) for k, v in sol.items())

        gt_set = {_normalize_sol(s) for s in ground_flat}
        llm_set = {_normalize_sol(s) for s in solutions_flat}

        subset_success = gt_set.issubset(llm_set)

        exact_success = gt_set == llm_set

        success = subset_success

        total_clues = len(clues_text)
        total_constraints = len(raw_constraints)
        coverage = min(constraints_added / total_clues, 1.0) if total_clues else 0

    except Exception as e:
        if verbose:
            print("Z3 build failed:", e)
        return {'z3_solution': None, 'llm_output': llm_output, 'success': False, 'constraints_added': constraints_added, 'constraint_coverage': 0}

    runtime = time.time() - start_time
    if verbose:
        print(f"Pipeline runtime: {runtime:.2f}s")
        print(f"Constraints added: {constraints_added}")
        print(f"Constraint coverage: {constraints_added}/{total_clues} ({coverage:.2f})")
        print("Z3 solutions from LLM translation:", solutions_flat)
        print("Ground truth solutions:", ground_flat)
        print("Translation success:", success)

    return {
        'z3_solution': solutions_flat,
        'llm_output': llm_output,
        'success': subset_success,
        'exact_success': exact_success,
        'constraints_added': constraints_added,
        'constraint_coverage': coverage,
        'runtime_seconds': runtime,
        'peak_memory_mb': peak / 1024,
        'tokens_used': tokens_used,
        'llm_call_start': llm_call_start
    }