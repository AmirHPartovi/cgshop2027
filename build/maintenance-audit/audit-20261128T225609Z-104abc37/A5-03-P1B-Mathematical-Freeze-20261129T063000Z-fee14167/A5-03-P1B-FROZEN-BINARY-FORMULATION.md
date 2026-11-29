# A5-03-P1B Frozen Binary-Expanded Formulation

Retain y,r,w,f,s,S,L exactly as in the general-integer formulation.

Replace every general-integer arc multiplicity x_ia by
\[
B=U.\operatorname{bit\_length()},\qquad
x_{ia}=\sum_{b=0}^{B-1}2^b z_{iab},\qquad z_{iab}\in\{0,1\}.
\]

For U>0, B=ceil(log2(U+1))=U.bit_length(). It is unsigned binary encoding. For U=0, set x_ia=w_ia=0 and create no z variables.

All general-integer constraints remain with x replaced by the weighted sum.

Upper-bound encoding:
\[
x_{ia}\le U
\]
is preserved explicitly if U<2^B-1. Then only values 0..U are decoded. The weighted sum still gives 0..2^B-1, but the upper bound removes unused codes U+1..2^B-1.

Activation becomes
\[
w_{ia}\le x_{ia},\qquad x_{ia}\le Uw_{ia}.
\]

Euler balance and makespan use the weighted weighted sum, so length is exactly sum of decoded arc multiplicities.
