# A5-03-P1B Coverage Exactness Proof

## Incidence relation

For target cell p and candidate center v,
\[
p\in v+C_0 \iff p-v\in C_0.
\]

Coverage incidence is exact. The model row
\[
\sum_{i=1}^k\sum_{\substack{v\in V\\p-v\in C_0}}y_{iv}\ge1
\]
requires at least one visited placement of at least one cutter that contains p.

## Lemma: movement coverage

For unit vector e and unit cutter cell s=[a,a+1]x[b,b+1],
\[
(v+s)+[0,e]=(v+s)\cup((v+e)+s).
\]
Taking the union over s in C0 gives the exact endpoint-union result. Therefore a graph edge contributes exactly the union of its two endpoint footprints.

## Lemma: row-to-official coverage

If the row is satisfied, choose i,v with y_iv=1 and p-v in C0. The cutter footprint at v contains p, so the physical tour covers p.

Conversely, given an official integer tour, subdivide all edges. Every swept target cell is covered at every visited unit endpoint or at one of the two endpoints of a unit movement. Mark y=1 at every endpoint, and the incidence row contains p.

## Boundary contacts

Official and local pyutils semantics represent cells as closed unit squares. Boundary contact is included by the set union. No special boundary-only approximation is introduced.

## Cutter overlap

Coverage is union coverage. The model does not require cutters to remain disjoint. Repeated traversal and overlapping sweeps are allowed.
