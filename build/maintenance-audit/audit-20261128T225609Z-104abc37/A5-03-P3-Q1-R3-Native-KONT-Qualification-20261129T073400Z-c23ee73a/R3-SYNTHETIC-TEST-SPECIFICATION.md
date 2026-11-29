# Synthetic Test Specification

LP: minimize 3x+2y with x+y>=4 and x+2y>=5, expected objective 8.

Binary MIP: maximize 3x+2y with 2x+y<=2 and x+2y<=2, expected objective 3.

General-integer MIP: maximize 5x+3y with 2x+y<=7 and x+2y<=8, expected objective 19.

Infeasible LP: x>=2 and x<=1.

All tests are NOT_RUN because license validation and native library loading are unresolved.
