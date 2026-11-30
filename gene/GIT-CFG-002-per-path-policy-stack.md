---
id: GIT-CFG-002
topic: CFG
checklist_row: 30
title: "Per-path policy stack"
chapters: [attributes-per-path-policy]
description: "Attach policy to data by path pattern in a table versioned with the data, give attributes four states, merge them per attribute with the nearer rule winning, define macros in one place only, and treat the policy files as untrusted input and as a semantic-free lookup service."
born: 2026-11-30
---

## The design question

Writing a per-category policy into global configuration is too coarse, and writing it into every record is too fine. Text, binaries, generated files, and third-party code in one store need different comparison, merge, line-ending, filtering, and export rules, and the policy should travel with the data so every replica gets it. How do you let different kinds of data follow different policies without a central policy server and without trusting the data's own rules too far?

## Git's answer

`.gitattributes` attaches attributes to data by path pattern, versioned with the data and orthogonal to configuration: configuration is layered by who set it, attributes by which paths they apply to. An attribute has four states, set, unset, value, and unspecified, with `!` restoring unspecified, so "explicitly no" is distinct from "nobody said anything". The rule stack pushes built-in, system, global, root, and info files, then each directory's file on the way down; lookup runs from the top of the stack and from the last line backward, stopping once an attribute is assigned, and merges per attribute so a line overrides only what it mentions.

Macros name common combinations, with the built-in `binary` equal to `-diff -merge -text`; macros may be defined only at the top level so one name has one meaning repository-wide. Because the files arrive with a clone, reading is bounded: symlinks are not followed, files over 100MB are ignored, lines over 2048 bytes are ignored with a warning, and negative patterns are rejected. The authoritative copy depends on direction: checkout reads the index first, commit reads the working tree first, and a bare repository reads the index or a specified tree. Consumers declare the attribute names they care about; the framework itself assigns no meaning.

## Evidence

- `git@03b4152:attr.c#L910-L948` — the rule stack is built from built-in, system, global, root, and info frames in order.
- `git@03b4152:attr.c#L1092-L1136` — lookup goes top-down and last-line-first, stops after assignment, and expands macros.
- `git@03b4152:attr.c#L638-L641` — the built-in `binary` macro is defined as `-diff -merge -text`.
- `git@03b4152:attr.c#L693-L733` — reading does not follow symlinks, ignores oversized files, and strips a UTF-8 BOM.
- `git@03b4152:attr.c#L841-L872` — the authoritative attribute source depends on the operation's direction.
- `git@03b4152:merge-ll.c#L45-L45` — a consumer declares the attribute it cares about instead of the framework knowing semantics.

## Cost

Every subsystem that reads an attribute must handle all four states, and the final attributes of a path must be reconstructed from several files, which needs a tool for diagnosis. A file over the limit is ignored as a whole, so the policy silently stops applying with only one warning. A misspelled attribute name raises no error and silently has no effect. Users and tool authors easily forget that keys are case-insensitive except for a case-sensitive subsection.

## When not to

- When the policy affects security or permissions (for example letting paths execute code), do not let a table distributed with the data decide; accept that only from a high-trust configuration layer.
- When there are only one or two categories of data, a per-path rule stack is over-engineering; one configuration item is enough.
- When a misspelled rule must be an error, build a registry of names and validate at admission instead of keeping "unknown means unspecified".

## Related genes

- [GIT-CFG-001](GIT-CFG-001-configured-defaults-delivery.md) — configuration layered by who set it, the other axis of policy.
- [GIT-DATA-006](GIT-DATA-006-stored-vs-working-representation.md) — attributes such as `text` and `filter` drive the stored-versus-working conversion.
- [GIT-SEC-004](GIT-SEC-004-untrusted-input-boundaries.md) — the rule files come from the data and must be read under the untrusted-input limits.
