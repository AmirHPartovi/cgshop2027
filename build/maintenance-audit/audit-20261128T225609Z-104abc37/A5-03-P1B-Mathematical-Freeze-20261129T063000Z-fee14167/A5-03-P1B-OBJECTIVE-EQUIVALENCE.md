# A5-03-P1B Objective Equivalence

For robot i, an Euler circuit with traversal multiplicity x_ia has length
\[
\ell_i=\sum_{a\in D}x_{ia}
\]
because every directed unit arc contributes exactly one physical Manhattan unit.

The model objective is min L with ell_i<=L for all i. Feasible L is bounded below by max_i ell_i, and the minimum attains this bound. Therefore
\[
\min L=\min\max_i \operatorname{length}(T_i).
\]

No sum, area, visited-cell count, or coverage-metric objective is substituted.
