#runExperiment.py
import random
from puzzles.generator import generate_zebra_csp
from puzzles.schemas import enforce_unique_solution, puzzle_to_english, build_enumeration_prompt, count_solutions, enumerate_solutions, generate_candidate_clues, english_solution_mapping, llm_flat_to_category_keys
from solvers.z3Reference import solve_csp
from solvers.bruteForce import run_brute_force_pipeline
from puzzles.llm import call_llm, validate_solution_with_llm, evaluate_llm_output, flatten_assignment
from solvers.llmToZ3 import llm_to_z3_pipeline

import time
import tracemalloc
import json
from z3 import *
from z3 import sat
import string
from datetime import datetime

MAX_N = 12
#MAX_K = 3
SEED = None
SKIP_LLM = False
TRIALS_PER_SIZE = 20
#MAX_CLUE_ATTEMPTS = 20
MODEL_NAME = "mistral-small-latest"

for n in range(2, MAX_N + 1):
    size_results = []
    trial_num = 0

    while trial_num < TRIALS_PER_SIZE:

        print(f"\n----- {n}x{n} PUZZLE (Trial {trial_num + 1}/{TRIALS_PER_SIZE}) -----")
        print(f"\nGenerating {n}x{n} puzzle...")

        # ex categories
        EXAMPLE_CATEGORIES = ["Color", "Pet", "Drink", "Nationality", "Sport", "Car", "Job", "Music", "Food", "Hobby", "Accessory", "Name"]
        EXAMPLE_VALUES = {
            "Color": ["red", "blue", "green", "yellow", "purple", "orange", "pink", "white", "brown", "black", "grey", "beige"],
            "Pet": ["dog", "cat", "bird", "fish", "hamster", "rabbit", "snake", "turtle", "parrot", "horse", "frog", "lizard"],
            "Drink": ["tea", "coffee", "milk", "juice", "water", "soda", "beer", "wine", "cocoa", "lemonade", "cider", "smoothie"],
            "Nationality": ["Irish", "French", "German", "Spanish", "Italian", "Polish", "Korean", "Chinese", "Vietnamese", "Mexican", "Australian", "Belgian"],
            "Sport": ["soccer", "tennis", "golf", "basketball", "hockey", "rugby", "cricket", "baseball", "swimming", "cycling", "boxing", "rowing"],
            "Car": ["BMW", "Audi", "Tesla", "Ford", "Honda", "Toyota", "Volvo", "Mazda", "Nissan", "Kia", "Hyundai", "Subaru"],
            "Job": ["doctor", "teacher", "engineer", "lawyer", "chef", "artist", "pilot", "nurse", "farmer", "writer", "banker", "scientist"],
            "Music": ["jazz", "rock", "pop", "classical", "hiphop", "country", "blues", "reggae", "metal", "folk", "soul", "electronic"],
            "Food": ["pizza", "sushi", "pasta", "curry", "tacos", "burger", "steak", "salad", "ramen", "paella", "falafel", "dumplings"],
            "Hobby": ["reading", "cooking", "hiking", "painting", "gaming", "knitting", "fishing", "dancing", "gardening", "photography", "coding", "yoga"],
            "Accessory": ["watch", "bow", "tie", "glasses", "hat", "brooch", "ring", "necklace", "bracelet", "earrings", "headband", "belt"],
            "Name": ["Alice", "Bob", "Mary", "Tom", "Lucy", "Nick", "Talia", "Aaron", "Alex", "Dylan", "Mara", "Elle"]
        }

        attributes = {}
        chosen_categories = random.sample(EXAMPLE_CATEGORIES, n)

        for cat in chosen_categories:
            attributes[cat] = random.sample(EXAMPLE_VALUES[cat], n)
            attributes[cat] = random.sample(EXAMPLE_VALUES[cat], n)

        print("Attributes for puzzle:", attributes)

        solver, vars = generate_zebra_csp(n, attributes)

        candidate_clues = generate_candidate_clues(vars, n)
        random.shuffle(candidate_clues)

        selected_clues = []
        clues_text = []

        for text, clue in candidate_clues:
            solver.push()
            solver.add(clue)

            num_solutions = count_solutions(solver, vars, limit=10)

            solver.pop()

            if num_solutions == 0:
                continue

            solver.add(clue)
            selected_clues.append((text, clue))
            clues_text.append(text)

            if num_solutions < 10:
                break

        num_solutions = count_solutions(solver, vars, limit=20)
        if num_solutions == 0:
            print("Puzzle unsatisfiable, skipping...")
            continue

        print(f"Puzzle generated with {num_solutions} solutions and {len(selected_clues)} clues")

        #print(f"Puzzle generated with {num_solutions} solutions.")

        clues_text = [c[0] for c in selected_clues]
        puzzle_text = puzzle_to_english(attributes, clues_text, n)
        with open(f"puzzle_{n}x{n}_english.txt", "w") as f:
            f.write(puzzle_text)


        solutions = enumerate_solutions(solver, vars, n)
        print(f"Z3 found {len(solutions)} solutions")
        print("Example solution:", solutions[0])
        print(f"Generated {len(candidate_clues)} candidate clues")

        puzzle_text = puzzle_to_english(attributes, clues_text, n)

        with open(f"puzzle_{n}x{n}_english.txt", "w") as f:
            f.write(puzzle_text)

        model = solve_csp(solver)
        if model is None:
            print("Unsatisfiable")
            continue
        print("YAY Z3 Solvable")

        ground_truth_solutions = enumerate_solutions(solver, vars, n)

        print(f"Z3 ground truth has {len(ground_truth_solutions)} solutions")

        clues_text = [c[0] for c in selected_clues]
        puzzle_text = puzzle_to_english(attributes, clues_text, n)
        with open(f"puzzle_{n}x{n}_english.txt", "w") as f:
            f.write(puzzle_text)


        print("\n---BRUTE FORCE APPROACH---")
        if not SKIP_LLM:
            llm_call_start = datetime.now()
            llm_results = run_brute_force_pipeline(attributes, [c[1] for c in selected_clues], clues_text, n)
            llm_candidates = llm_results.get("llm_candidates", [])


            print(f"LLM candidates: {len(llm_candidates)}")

            if llm_candidates:

                def to_value_set(sol):
                    result = {}
                    for k, v in sol.items():
                        key = k.split("_", 1)[-1] if "_" in k else k
                        result[key] = v
                    return frozenset(result.items())

                gt_set = {to_value_set(sol) for sol in ground_truth_solutions}
                llm_set = {to_value_set(sol) for sol in llm_candidates}
                llm_correct_count = len(gt_set & llm_set)
            else:
                llm_correct_count = 0

            print(f"LLM correctly solved {llm_correct_count}/{len(llm_candidates)} candidates")

            llm_runtime = llm_results.get("runtime_seconds", 0)
            llm_peak = llm_results.get("peak_memory_mb", 0)
            llm_tokens = llm_results.get("tokens_used", 0)

            print("\n---TRANSLATION PIPELINE---")

            translation_results = llm_to_z3_pipeline(
                puzzle_text,
                attributes,
                clues_text,
                ground_truth_solutions,
                n
            )

            translation_success = translation_results["success"]
            print(f"Translation success: {translation_success}")
            print(f"Constraint coverage: {translation_results.get('constraints_added', 0)}/{len(clues_text)}")

            trial_result = {
                "trial": trial_num + 1,
                "puzzle_size": f"{n}x{n}",
                "z3_solutions": len(ground_truth_solutions),
                "num_clues": len(clues_text),
                "clues": clues_text,
                "brute_force": {
                    "llm_call_start": llm_call_start.strftime('%Y-%m-%d %H:%M:%S'),
                    "candidates_generated": len(llm_candidates),
                    "correct_candidates": llm_correct_count,
                    "runtime_seconds": llm_runtime,
                    "peak_memory_mb": llm_peak,
                    "tokens_used": llm_tokens,
                },
                "translation": {
                    "llm_call_start": translation_results['llm_call_start'].strftime('%Y-%m-%d %H:%M:%S'),
                    "subset_success": translation_results['success'],
                    "exact_success": translation_results['exact_success'],
                    "constraints_added": translation_results.get('constraints_added', 0),
                    "clues_given": len(clues_text),
                    "constraint_coverage": translation_results.get('constraint_coverage', 0),
                    "runtime_seconds": translation_results.get('runtime_seconds', 0),
                    "peak_memory_mb": translation_results.get('peak_memory_mb', 0),
                    "tokens_used": translation_results.get('tokens_used', 'N/A'),
                }
            }

            size_results.append(trial_result)
            trial_num += 1

    output_filename = f"{MODEL_NAME}_results_{n}x{n}.json"
    with open(output_filename, "w") as f:
        json.dump(size_results, f, indent=2, default=str)

    print(f"\nYAY Completed {TRIALS_PER_SIZE} trials for {n}x{n}. Results saved to {output_filename}")