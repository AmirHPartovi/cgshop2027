# A5-03-P2 Linear-Model IR

The IR contains:

- Stable variables with family, index, exact domain, bounds, and metadata.
- Stable constraints with family, sparse integer coefficients, sense, RHS, and metadata.
- A minimize objective with exact integer coefficients.
- Model metadata for formulation, instance identity, source SHA-256, and specification version.

Validation rejects missing variables, duplicate IDs, invalid domains/bounds, invalid senses, zero coefficients, and invalid source hashes.

Canonical serialization sorts variables, constraints, coefficients, metadata, and JSON keys. SHA-256 is deterministic for identical inputs.
