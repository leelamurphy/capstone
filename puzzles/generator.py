from z3 import *
import random

def generate_zebra_csp(num_houses, attributes, seed=None):
    solver = Solver()

    vars = {}
    for category, names in attributes.items():
        vars[category] = {
            name: Int(f"{category}_{name}") for name in names
        }

    for category in vars:
        for v in vars[category].values():
            solver.add(v >= 0, v < num_houses)

    for category in vars:
        solver.add(Distinct(list(vars[category].values())))

    first_category = list(vars.keys())[0]
    values = list(vars[first_category].values())

    for i, v in enumerate(values):
        solver.add(v == i)

    return solver, vars


# add next to, left/right of, is a neighbor of