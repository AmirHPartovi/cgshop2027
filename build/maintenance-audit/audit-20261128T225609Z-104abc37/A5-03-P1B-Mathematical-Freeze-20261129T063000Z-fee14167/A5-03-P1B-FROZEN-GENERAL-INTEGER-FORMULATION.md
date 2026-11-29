# A5-03-P1B Frozen General-Integer Formulation

Let k be the robot count, V the finite grid vertex set, D directed unit arcs, R target cells, C0 center-relative cutter cells, N=|V|, and U a valid feasible upper bound.

## Variables

| Symbol | Index | Domain | Meaning |
|---|---|---|---|
| y_iv | i in [k], v in V | {0,1} | robot i visits vertex v |
| r_iv | i in [k], v in V | {0,1} | v is robot i's root |
| w_ia | i in [k], a in D | {0,1} | directed arc a is used |
| x_ia | i in [k], a in D | Z∩[0,U] | traversal multiplicity of arc a |
| f_ia | i in [k], a in D | R∩[0,N-1] | connectivity flow on a |
| s_iv | i in [k], v in V | R∩[0,N] | root-supply linearization |
| S_i | i in [k] | Z∩[1,N] | explicit visited-count aggregate |
| L | none | R∩[0,U] | global maximum tour length |

## Constraints

**RF-C1 Coverage**
\[
\sum_{i=1}^k\sum_{\substack{v\in V\\p-v\in C_0}}y_{iv}\ge1,\quad p\in R.
\]

**RF-C2 Root**
\[
\sum_{v\in V}r_{iv}=1,\qquad r_{iv}\le y_{iv}.
\]

**RF-C3 Euler balance**
\[
\sum_{a\in\delta^+(v)}x_{ia}-\sum_{a\in\delta^-(v)}x_{ia}=0.
\]

**RF-C4 Activation**
\[
w_{ia}\le x_{ia},\qquad x_{ia}\le U w_{ia}.
\]

**RF-C5 Endpoint linking**
\[
w_{ia}\le y_{i,\operatorname{tail}(a)},\qquad
w_{ia}\le y_{i,\operatorname{head}(a)}.
\]

**RF-C6 Visited support**
\[
y_{iv}\le r_{iv}+\sum_{a\in\delta^+(v)\cup\delta^-(v)}w_{ia}.
\]

**RF-C7 Root supply definition**
\[
S_i=\sum_{v\in V}y_{iv}.
\]

**RF-C8 Supply linearization**
\[
0\le s_{iv}\le Nr_{iv},\quad
s_{iv}\le S_i,\quad
s_{iv}\ge S_i-N(1-r_{iv}).
\]

**RF-C9 Connectivity flow**
\[
\sum_{a\in\delta^-(v)}f_{ia}-\sum_{a\in\delta^+(v)}f_{ia}=y_{iv}-s_{iv}.
\]

**RF-C10 Flow capacity**
\[
0\le f_{ia}\le(N-1)w_{ia}.
\]

**RF-C11 Makespan**
\[
\ell_i=\sum_{a\in D}x_{ia},\qquad \ell_i\le L.
\]

Objective: minimize L.

## Exactly k tours

One r per robot guarantees exactly k roots. A robot may have only its root, representing a stationary empty-movement tour.
