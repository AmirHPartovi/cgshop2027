# A5-03-P2 Implementation Plan

The implementation follows P1B frozen identifiers and separates:

1. `ir.py`: canonical variable/constraint/objective IR and validation.
2. `graph.py`: exact Q, unit vertices/arcs, coverage incidence, and sweep helper.
3. `builder.py`: separate general-integer and binary-expanded formulations.
4. `decoder.py`: assignment validation, binary decoding, Euler reconstruction, and official tour representation.
5. `verifier.py`: independent route/coverage/length verification and adapter boundary.
6. `a1.py`: canonical A1 reconciliation without copying formula logic.
7. `pyutils_adapter.py`: narrow official pyutils solution-schema/feasibility boundary.

No production model exporter or solver API is included.
