# Timeout Validation

The external watchdog implemented in `tools/solver_qualification/resource_control.py` starts an isolated process group and terminates it on wall-clock deadline. Synthetic normal sleep and timeout sleep tests were exercised.

Gurobi native `TimeLimit` parameter was included in synthetic probes. Effective native termination can only be reported after a completed solver process, and it is not treated as infeasibility.
