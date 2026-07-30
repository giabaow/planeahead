# ADR-0007: Safety Findings Always Override Efficiency Optimizations
## Status
Accepted
## Decision
Every agent output carries severity_class: "safety" | "operational".
Safety-tagged outputs never blend into delay-risk scoring, and
hard-block cases are enforced at the orchestration graph level.
