# CDX: Methods for distilling reusable design knowledge from source code

CDX is a group of general methods for turning an open-source project's source code into reusable design knowledge. Each gene states a procedure that a person or an agent can follow on a different codebase: how to pin the source version, how to locate evidence, how to verify citations, how to write a decision card, how to make conclusions transferable, how to compare against a narrative baseline, how to run the page pipeline, and how to lift a dossier into architecture patterns.

Per-project knowledge entries use a different scheme from the general CDX methods: `<software>-<topic>-<sequence>`, for example `GIT-ARCH-001`. The shared topic-code table and the boundary rules are reproduced in [`TOPIC-CODES.md`](TOPIC-CODES.md).

| id | One sentence |
|---|---|
| [CDX1](CDX1-pin-source.md) | Pin the version: pick a tag with ls-remote, shallow-clone it, record the hash in SOURCE.md |
| [CDX2](CDX2-locate-evidence.md) | Locate evidence: constants → structures → thresholds → function tables → gates → comments → design documents |
| [CDX3](CDX3-verify-refs.md) | Verify citations: expand refs with a script and an out-of-range check, then eyeball the start and end lines |
| [CDX4](CDX4-decision-card.md) | Decision card: practice → evidence → why → cost; keep speculation apart from fact and mark pending verification |
| [CDX5](CDX5-reuse-and-counterexample.md) | Make conclusions reusable; a conclusion must still hold after the project name is removed, and counterexamples derive from costs |
| [CDX6](CDX6-narrative-baseline.md) | Compare with the narrative baseline: paragraph number plus one sentence, and evolution after the book |
| [CDX7](CDX7-page-pipeline.md) | Single-page pipeline: draft → verify → add/edit page → full registry rebuild → check for HTTP 200 |
| [CDX8](CDX8-lift-to-patterns.md) | Lift from dossier to architecture patterns: layering → invariants → review checklist → hindsight costs → one pattern page per layer (recipe + required tests) |

Helper scripts are in `tools/`: `verify_code_refs.py` (CDX3) expands and checks code references.
