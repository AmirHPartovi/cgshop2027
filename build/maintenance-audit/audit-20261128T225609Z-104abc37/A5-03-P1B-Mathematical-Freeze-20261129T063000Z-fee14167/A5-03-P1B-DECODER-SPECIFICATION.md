# A5-03-P1B Official Decoder Specification

No production decoder is implemented here.

For each robot i:

1. Start from x_ia and w_ia; ignore arcs with x=0.
2. Repeatedly traverse positive directed arc multiplicity to obtain an Euler circuit from the selected root r_i.
3. Record the tail/head sequence, implicitly close the route, and include the final root-to-root closing edge.
4. Expand every unit edge in D into one unit movement; repeated arc traversals remain repeated movements.
5. Convert the sequence to official `CutterTour` x/y corner lists. Use integer coordinates and the implicit closing convention.
6. Recompute the Manhattan length from every edge, including closure.
7. Recompute coverage from unit positions and C0 using the pinned pyutils verifier.
8. Recompute the official objective as max_i length_i.
9. Preserve exactly k tours, allowing one-point stationary tours.

The decoder must not use w flow alone to reconstruct a route. Euler balance plus rooted connectivity determines the support and Euler traversal provides the route sequence.
