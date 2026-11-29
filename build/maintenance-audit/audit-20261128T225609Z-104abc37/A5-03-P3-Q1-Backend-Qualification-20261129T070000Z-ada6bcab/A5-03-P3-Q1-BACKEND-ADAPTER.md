# Backend Adapter

`tools/solver_qualification/gurobi_adapter.py` translates the P2 IR into Gurobi LP syntax. Exact integer coefficients are emitted as integers. Variable domains, bounds, constraint senses, RHS values, and objective sense are retained. Solver-native float conversion, if required, is delegated to Gurobi CLI.

The adapter does not build the rooted-flow formulation and does not use P2 builder output. It is synthetic-only qualification infrastructure.
