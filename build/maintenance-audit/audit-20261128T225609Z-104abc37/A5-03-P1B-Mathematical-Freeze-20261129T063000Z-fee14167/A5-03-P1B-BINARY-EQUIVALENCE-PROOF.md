# A5-03-P1B Binary-General Equivalence

## General to binary

Given 0<=x_ia<=U, take standard binary expansion
\[
x_{ia}=\sum_{b=0}^{B-1}2^b z_{iab}.
\]
Set z from the base-2 digits. It satisfies all bounds and the weighted Euler/makespan equations.

## Binary to general

Given binary z, decode x. Because x<=U is a constraint, the decoded value lies in [0,U]. It is integral and satisfies activation, Euler balance, makespan, and every constraint in which x appears.

## Unused codes

If U<2^B-1, the weighted sum could otherwise represent U+1..2^B-1. The row x<=U excludes them.

## Zero upper bound

If U=0, no arc can be positive and no z variables are needed. This follows from x<=0 and w<=x.

## Objective preservation

The weighted sum is identical to x, so ell_i and L are unchanged.
