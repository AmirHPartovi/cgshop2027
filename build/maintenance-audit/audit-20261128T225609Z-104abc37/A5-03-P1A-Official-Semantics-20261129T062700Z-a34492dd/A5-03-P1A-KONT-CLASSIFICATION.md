# A5-03-P1A KONT Classification

Classification: **DOCUMENTED_SURROGATE**

The existing C++ `IlpAlgorithm` writes and solves a vertical-column assignment surrogate. It is not the rooted-flow formulation:

- It minimizes a modeled column/load maximum.
- It reconstructs routes heuristically.
- It does not implement y/r/x/w/f/s rooted-flow variables.
- Its surrogate optimality does not prove original-route optimality.
- The public ip-kont mode is explicitly unavailable.

KONT evidence must remain separate from exact rooted-flow/general-versus-binary experiments. No change to this classification is justified by P1A; the official semantics confirm the existing KONT model is not equivalent to the target problem.
