# Phase-03 Resume Reconciliation

## Starting state

- Git: `main`, HEAD `4624fe2df0f11e1dc855fe92c013f279e61a2ede`.
- The original clean working state remained clean after the previous phase.
- `build/exact-ip/phase03/REPORT.md`, `census.json`, `instances.tsv`, partition
  TSVs, scripts, and binaries were preserved unchanged.

## 234-versus-232 reconstruction

The previous merge of `instances-part*.tsv` produced 234 data rows. The merge
used the four partition TSVs and did not distinguish completed rows from
truncated rows. The row for `dke3097_19k_1d6.instance.json` contained 55
characters? It was truncated before the model-size and serialization fields.
The row for `pr1002_332k_2d12.instance.json` was truncated before `qx1`.

Original preserved exact lines:

```text
dke3097_19k_1d6.instance.json	dke3097_19k_1d6	1	18593	18593	32	32	0	181	0	163	-3	2	-3	2	187	169	31603	125700	125700	-2	184	-2	166	594976	32	32	18593	18593	22450	9153	354	6581922	23	31603	31603	125
pr1002_332k_2d12.instance.json	pr1002_332k_2d12	2	331668	331668	448	448	0	899	0	605	-12	11	-12	11	923	629	580567	2319164	2319164	-11
```

Both lines are structurally incomplete. The first has partial grid and
coverage fields only; the second has partial grid fields only. Neither line is
a valid complete census record and neither was copied into the original
finalized `instances.tsv`.

Before filtering: 234 rows.

Removed: 2 malformed rows.

After filtering: 232 valid rows.

The two malformed identifiers are part of the reconciled 18 remaining
identifiers, not an additional outside set.

## Set reconciliation

- `EXPECTED`: 250 names from `data/instances/*.instance.json`.
- `COMPLETED_VALID`: unique 232-row set from the original final TSV, after
  removal of malformed records and duplicate checks.
- `INCOMPLETE`: exactly the 18 names listed in `INCOMPLETE.tsv` below.
- Equation: `EXPECTED = COMPLETED_VALID ∪ INCOMPLETE`,
  `COMPLETED_VALID ∩ INCOMPLETE = ∅`.

No active census process is treated as authoritative until new checkpoint
verification completes.
