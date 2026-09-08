---
name: engineering-standards
description: "Use when enforcing or reviewing project engineering standards: logging conventions, constants placement, dependency injection, DDD layer separation, Pydantic patterns, error handling, SRP/OCP, sentinel pattern, testability, separation of concerns, pagination, API contracts. Read the TOC and pull only the relevant standard doc. Triggers: 'engineering standards', 'project conventions', 'DI', 'DDD', 'logging', 'constants', 'SRP', 'OCP', 'sentinel'."
---

# Engineering Standards (Bundled Skill)

This skill bundles the project's engineering-standards reference docs.
When invoked, read **only** the doc(s) relevant to the current task —
not the whole bundle. The `docs/` directory here is the canonical copy for
this repo.

## Standards index

| Standard | When to read it |
|---|---|
| [`api-contracts`](docs/api-contracts.mdc) | API Contracts - Field naming, type consistency, and response patterns |
| [`arrow-anti-pattern`](docs/arrow-anti-pattern.mdc) | Arrow Anti-Pattern - Deeply nested conditionals code smell |
| [`dispatch-tables`](docs/dispatch-tables.mdc) | Long if/elif chains on one value are a table keyed by an enum, checked complete at import |
| [`constants-rules`](docs/constants-rules.mdc) | Constants Rules - NO magic strings/numbers |
| [`coupling-patterns`](docs/coupling-patterns.mdc) | Tight vs Loose Coupling - Minimize dependencies |
| [`ddd-layers`](docs/ddd-layers.mdc) | DDD Layer Boundaries - Keep concerns separated |
| [`dependency-injection-dip`](docs/dependency-injection-dip.mdc) | Dependency Injection - Inject dependencies, don't hardcode |
| [`dependency-injection`](docs/dependency-injection.mdc) | Dependency Injection - Inject dependencies, don't hard-code them |
| [`dependency-management`](docs/dependency-management.mdc) | Dependency Management - ALWAYS use Poetry (NEVER pip) |
| [`dict-boundaries`](docs/dict-boundaries.mdc) | Data Boundary Types - TypeAlias guidelines and dict[str, Any] usage |
| [`tell-dont-ask`](docs/tell-dont-ask.mdc) | Encapsulation - put the derivation on the owner; never walk another object's data |
| [`structured-data-types`](docs/structured-data-types.mdc) | Bulk data is numpy columns (never an object per row); everything else is a frozen dataclass or Pydantic model; a bare list/dict/set is the justified exception |
| [`error-handling`](docs/error-handling.mdc) | (see doc) |
| [`factory-pattern-shared-infrastructure`](docs/factory-pattern-shared-infrastructure.mdc) | Factory Pattern - Centralize object creation in infrastructure |
| [`infrastructure-vs-business-logic`](docs/infrastructure-vs-business-logic.mdc) | Infrastructure vs Business Logic - Separate how from what |
| [`logging`](docs/logging.mdc) | Logging Standards - Curly brace formatting ONLY |
| [`open-closed-principle`](docs/open-closed-principle.mdc) | Open/Closed Principle - Open for extension, closed for modification |
| [`pagination-standards`](docs/pagination-standards.mdc) | API Pagination Standards - Cursor vs no pagination decision patterns |
| [`pydantic-defensive-coding`](docs/pydantic-defensive-coding.mdc) | NO hasattr/getattr on Pydantic models or guaranteed attributes |
| [`pydantic-encapsulation`](docs/pydantic-encapsulation.mdc) | Pydantic Encapsulation - Use methods for state/sentinel checks |
| [`pydantic-patterns`](docs/pydantic-patterns.mdc) | Pydantic Patterns - Trust type guarantees, use sentinel values |
| [`python-basics`](docs/python-basics.mdc) | Python Basics - Type hints, docstrings, pytest |
| [`python-best-practices`](docs/python-best-practices.mdc) | Python Best Practices - Refactoring anti-patterns |
| [`sentinel-pattern`](docs/sentinel-pattern.mdc) | Sentinel Pattern - Eliminate None checks and defensive coding |
| [`separation-of-concerns`](docs/separation-of-concerns.mdc) | Separation of Concerns - One concern per layer |
| [`single-responsibility-principle`](docs/single-responsibility-principle.mdc) | Single Responsibility Principle - One reason to change |
| [`testability-patterns`](docs/testability-patterns.mdc) | Testability Patterns - Design for easy testing |

## How to use this skill

1. Scan the table above to find the standard(s) that match the current task.
2. Read the matching doc(s) under `docs/` — do not bulk-read the whole bundle.
3. Apply the standard to the code you are writing or reviewing.
4. If a standard appears to conflict with another, escalate by asking the user.
