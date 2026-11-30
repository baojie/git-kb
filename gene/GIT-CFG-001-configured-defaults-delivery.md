---
id: GIT-CFG-001
topic: CFG
checklist_row: 27
title: "Delivering and upgrading recommended defaults"
chapters: [config-system, scalar-opinionated-defaults, evolution-and-deprecation]
description: "Ship tuning as an explicit, documented table, write only settings the user has not made, selectively override corrected entries on upgrade, register managed instances for bulk reconfigure, and stage a changed default through feature groups and advice."
born: 2026-11-30
---

## The design question

A mature system accumulates dozens of settings that only work if they are turned on together, and an ordinary user cannot assemble them. The recommendations must not silently override choices the user made on purpose, yet they must also evolve and be corrected across versions. How do you deliver a recommended configuration and keep it upgradeable without taking control away from the user?

## Git's answer

Configuration itself is five layers (system, XDG, user, repository, worktree, command line) merged in a fixed read order with "last one wins", and every value carries its origin so a tool can answer where it came from. `scalar` turns the expert recommendation into an explicit table: one configuration key and one recommended value per row, with the volatile `feature.experimental` and `feature.manyFiles` groups set to false and their members written out item by item, so a managed repository's configuration is exactly what the table says. `set_config_if_missing` writes a recommended value only when the key is absent and otherwise keeps the user's setting; `reconfigure` rewrites only the few rows marked overridable, such as a previously wrong recommendation, and every decision is logged to trace2.

Managed repositories are recorded in the multivalued global key `scalar.repo` idempotently, so `reconfigure --all`, background maintenance, and diagnostics can act on all of them at once. For a default that should ship before it becomes permanent, `feature.*` groups give early adopters a one-line preview, and the advice system lets a coming change be announced individually and turned off, while the BreakingChanges register records the decision and its replacement.

## Evidence

- `git@03b4152:scalar.c#L133-L186` — the recommended-configuration table writes each value explicitly and disables the `feature.*` groups.
- `git@03b4152:scalar.c#L109-L125` — a recommended value is written only when missing, with reconfigure overriding only marked entries and every decision logged.
- `git@03b4152:scalar.c#L237-L257` — managed repositories are registered idempotently in `scalar.repo` for bulk operations.
- `git@03b4152:config.c#L1556-L1622` — the five configuration layers are read in a fixed order.
- `git@03b4152:repo-settings.c#L48-L64` — `feature.experimental` and `feature.manyFiles` turn on a group of related defaults at once.
- `git@03b4152:advice.c#L133-L148` — each hint has a name and level and can be turned off individually or globally.

## Cost

The recommendation table and its documentation must be kept in sync by hand, and the recommendations are one opinion that may not fit every deployment. "The user has set it" cannot distinguish a deliberate choice from a value some earlier tool wrote, so a stale value may be preserved forever. Silent fallbacks (for example from partial clone to a full clone) can leave the user unaware, and the registry can disagree with the disk after a manual deletion. Feature-group contents change from version to version, so "experimental is on" means different things in different releases.

## When not to

- With a small, homogeneous user base, documenting the recommended configuration is enough; a dedicated delivery tool is over-engineering.
- When recommended values usually conflict with stale user values, "write only missing items" never takes effect, and an explicit difference-listing migration is clearer.
- Silent degradation is wrong where the fallback hides a policy violation (a bandwidth or compliance limit): that case should be an error, not a fallback.

## Related genes

- [GIT-EVOL-002](GIT-EVOL-002-format-versioning-evolution.md) — changed defaults ride the same register-and-stage discipline as format changes.
- [GIT-CONC-005](GIT-CONC-005-background-maintenance-scheduling.md) — scalar moves heavy maintenance out of the foreground into a scheduler.
- [GIT-SEC-007](GIT-SEC-007-discovery-and-config-trust.md) — which configuration layer may set a value is a trust decision, not just a precedence one.
