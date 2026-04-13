#schemas.py
from z3 import *
import random

def same_house(solver, vars, category1, value1, category2, value2):
    solver.add(
        vars[category1][value1] == vars[category2][value2]
    )

#def neighbors(solver, vars, category1, value1, category2, value2):
#    solver.add(
#        Or(
#            vars[category1][value1] == vars[category2][value2] + 1,
#            vars[category1][value1] == vars[category2][value2] - 1
#        )
#    )

def neighbors(solver, vars, c1, v1, c2, v2, num_houses):
    if num_houses < 2:
        return

    solver.add(
        Or(
            vars[c1][v1] == vars[c2][v2] + 1,
            vars[c1][v1] == vars[c2][v2] - 1
        )
    )

def left_of(solver, vars, c1, v1, c2, v2, num_houses):
    if num_houses < 2:
        return

    solver.add(
        vars[c1][v1] == vars[c2][v2] - 1
    )


def at_position(solver, vars, category, value, position):
    solver.add(
        vars[category][value] == position
    )

#def add_clues(solver, vars, num_houses):
#    middle = num_houses // 2
#    at_position(solver, vars, "drink", "water", middle)

def generate_candidate_clues(vars, n, seed=None):
    if seed is not None:
        random.seed(seed)
    clues = []
    categories = list(vars.keys())

    for c1 in categories:
        for c2 in categories:
            if c1 == c2:
                continue
            for v1 in vars[c1]:
                for v2 in vars[c2]:
                    text = f"{v1} is in the same house as {v2}"
                    clue = vars[c1][v1] == vars[c2][v2]
                    clues.append((text, clue))

    for c1 in categories:
        for c2 in categories:
            if c1 == c2:
                continue
            for v1 in vars[c1]:
                for v2 in vars[c2]:
                    text = f"{v1} lives next to {v2} (not the same house)"
                    clue = Or(
                        vars[c1][v1] == vars[c2][v2] + 1,
                        vars[c1][v1] == vars[c2][v2] - 1
                    )
                    clues.append((text, clue))

    for c1 in categories:
        for c2 in categories:
            if c1 == c2:
                continue
            for v1 in vars[c1]:
                for v2 in vars[c2]:
                    text = f"{v1} is immediately left of {v2}"
                    clue = vars[c1][v1] == vars[c2][v2] - 1
                    clues.append((text, clue))

    for c1 in categories:
        for c2 in categories:
            if c1 == c2:
                continue
            for v1 in vars[c1]:
                for v2 in vars[c2]:
                    text = f"{v1} is immediately right of {v2}"
                    clue = vars[c1][v1] == vars[c2][v2] + 1
                    clues.append((text, clue))

    for c in categories:
        for v in vars[c]:
            for pos in range(n):
                text = f"{v} is in house {pos}"
                clue = vars[c][v] == pos
                clues.append((text, clue))

    random.shuffle(clues)
    return clues

def enforce_unique_solution(solver, vars, candidate_clues, max_attempts=100):

    clues_text = []
    clue_fns = []

    for text, clue in candidate_clues:

        solver.add(clue)
        clues_text.append(text)
        clue_fns.append(clue)

        num_solutions = count_solutions(solver, vars, max_solutions=10)

        if num_solutions == 0:
            return [], [], False

        if num_solutions == 1:
            return clues_text, clue_fns, True

    return clues_text, clue_fns, False

def count_solutions(solver, vars, limit=20):

    solver_push = Solver()
    solver_push.append(solver.assertions())

    count = 0
    while solver_push.check() == sat:
        count += 1
        if count >= limit:
            break
        m = solver_push.model()
        block = [var != m.eval(var) for val_dict in vars.values() for var in val_dict.values()]
        solver_push.add(Or(block))
    return count


def puzzle_to_english(attributes, clues_text=None, num_houses=None, solution=None):

    if solution is not None:
        english_mapping = {}
        for cat, values in attributes.items():
            for i, name in enumerate(values):
                possible_keys = [f"{cat}_{cat}_{i}", f"{cat}_{i}"]
                for key in possible_keys:
                    if key in solution:
                        english_mapping[name] = solution[key]
                        break
        return english_mapping

    intro = f"There are {num_houses} houses in a row.\n"
    category_text = ""
    for cat in attributes.keys():
        category_text += f"Each house has one {cat}: {', '.join(attributes[cat])}.\n"
    clue_section = ""
    if clues_text:
        clue_section = "\nClues:\n" + "\n".join(f"- {c}" for c in clues_text)
    return intro + category_text + clue_section

def llm_flat_to_category_keys(flat_llm, attributes):

    new_flat = {}
    for cat, values in attributes.items():
        for v in values:
            if v in flat_llm:
                new_flat[f"{cat}_{v}"] = flat_llm[v]
    return new_flat

def english_solution_mapping(flat_solution, attributes):
    mapping = {}
    for cat, values in attributes.items():
        for name in values:
            key = f"{cat}_{name}"
            if key in flat_solution:
                mapping[name] = flat_solution[key]
    return mapping

def enumerate_solutions(solver, vars, num_houses, max_solutions=20):

    temp_solver = Solver()
    temp_solver.add(solver.assertions())

    solutions = []

    while temp_solver.check() == sat:
        model = temp_solver.model()
        sol = {f"{cat}_{val}": model[var].as_long() for cat, val_dict in vars.items() for val, var in val_dict.items()}
        solutions.append(sol)
        block = [var != model[var] for val_dict in vars.values() for var in val_dict.values()]
        temp_solver.add(Or(block))
    return solutions

def build_enumeration_prompt(vars, clues_text, n):
    categories = list(vars.keys())

    prompt = f"""
You are solving a logic puzzle.

There are {n} houses numbered 0 to {n-1}.

Categories:
"""

    for cat, values in vars.items():
        prompt += f"\n{cat}: {', '.join(values.keys())}"

    prompt += "\n\nClues:\n"

    for clue in clues_text:
        prompt += f"- {clue}\n"

    prompt += f"""

Your task:

1. Generate ALL possible solutions that satisfy the clues.
2. Each solution must assign every value to exactly one house (0 to {n-1}).
3. Return ALL valid solutions.
4. Output ONLY valid JSON.
5. Do NOT include explanations.
6. Output a JSON list of solution objects.

Each solution must look like this:

[
{{
    "A0_0": 0,
    "A0_1": 1,
    "A1_0": 0,
    "A1_1": 1
}},
...
]

Return ONLY the JSON list.
"""

    return prompt