#from z3 import sat

#def solve_csp(solver, vars):
#    if solver.check() == sat:
#        model = solver.model()
#        solution = {}
#        for category in vars:
#            solution[category] = {name: model.eval(var).as_long() for name, var in vars[category].items()}
#        return solution
#    else:
#        return None


from z3 import sat

def solve_csp(solver):
    if solver.check() == sat:
        return solver.model()
    return None

