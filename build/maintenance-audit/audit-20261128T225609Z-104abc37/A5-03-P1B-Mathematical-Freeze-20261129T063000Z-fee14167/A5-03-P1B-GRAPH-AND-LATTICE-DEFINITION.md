# A5-03-P1B Graph and Lattice Definition

## Input sets

Let R be the rasterized official target unit cells. Let C be the rasterized cutter unit cells. Let c=(c_x,c_y) be the designated cutter center. Define
\[
C_0=\{(a_x-c_x,a_y-c_y):(a_x,a_y)\in C\}.
\]

## Finite center domain

Let
\[
r_x^-=\min p_x,\ r_x^+=\max p_x,\ r_y^-=\min p_y,\ r_y^+=\max p_y,
\]
\[
c_x^-=\min q_x,\ c_x^+=\max q_x,\ c_y^-=\min q_y,\ c_y^+=\max q_y
\]
for p in R and q in C0.

Define
\[
Q=[r_x^- - c_x^+,\ r_x^+ - c_x^-]\times
[r_y^- - c_y^+,\ r_y^+ - c_y^-]\cap Z^2.
\]

All cutter positions that can cover at least one target cell belong to Q.

For every official integer tour, subdivide every rectilinear segment into unit lattice moves, coordinate-wise clamp every position to Q, remove immediate duplicates, and keep the tour closed. Coverage and closure are preserved and Manhattan length cannot increase. Therefore no legal integer-lattice optimum is excluded.

## Vertices and arcs

Let V=Q and N=|V|. For v=(x,y) in V, connect v to
(x+1,y),(x-1,y),(x,y+1),(x,y-1) whenever the neighbor belongs to V.

Let D be the set of both orientations of each resulting undirected unit edge. Each arc a=(u,v) has:
\[
\ell(a)=1,\quad \operatorname{tail}(a)=u,\quad \operatorname{head}(a)=v.
\]

## Movement-to-sweep relation

For a unit arc v to v+e,
\[
\operatorname{Sweep}(v,v+e,C_0)=
(v+C_0)\cup((v+e)+C_0).
\]
It is not a coverage approximation. Since C0 is a union of unit squares, the continuous swept region is exactly the union of the two endpoint footprints.
