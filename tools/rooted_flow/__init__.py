"""Solver-independent rooted-flow model implementation."""

from .ir import Constraint, LinearModel, Objective, Variable
from .graph import MovementArc, RootedFlowInstance, UnitGraph
from .builder import build_binary_expanded, build_general_integer
from .decoder import AssignmentError, DecodedResult, DecodedTour, decode_assignment
from .verifier import VerificationResult, verify_decoded_result, verify_official_pyutils
from .a1 import reconcile_with_canonical
from .pyutils_adapter import OfficialCheckResult, official_feasibility_check
from .normalization import (
    AssignmentNormalizationResult,
    NormalizationPolicy,
    normalize_assignment,
)
from .accepted_assignment import accepted_assignment_document

__all__ = [
    "Constraint",
    "LinearModel",
    "Objective",
    "Variable",
    "MovementArc",
    "RootedFlowInstance",
    "UnitGraph",
    "build_binary_expanded",
    "build_general_integer",
    "AssignmentError",
    "DecodedResult",
    "DecodedTour",
    "decode_assignment",
    "VerificationResult",
    "verify_decoded_result",
    "verify_official_pyutils",
    "reconcile_with_canonical",
    "OfficialCheckResult",
    "official_feasibility_check",
    "AssignmentNormalizationResult",
    "NormalizationPolicy",
    "normalize_assignment",
    "accepted_assignment_document",
]
