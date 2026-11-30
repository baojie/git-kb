---
id: evolution-security
type: practice
topic: SEC
genes: ["GIT-SEC-001", "GIT-SEC-003", "GIT-SEC-004", "GIT-SEC-005", "GIT-SEC-007", "GIT-SEC-008", "GIT-EVOL-004"]
label: "Evolution of security and trust boundaries"
description: "Git's security posture evolved by incident and boundary discovery: collision-detecting SHA-1 in 2017, compile-time banning in 2018, ownership checks and safe.directory in 2022, ownership checks for local clones and hook trust refinement in 2024, and credential and bundle-URI hardening in 2024–2025. Each fix names a trust boundary that was implicit."
---
Security is not a part of the code in the way storage or transport is; it is a property of every boundary. Git's security history is a sequence of discovered boundaries: the repository owner, the hook path, the credential protocol, the bundle-URI writer, the path parser. The current code shows the checks; the history shows which incident or design review produced each one.

## The problem this part solves

A version-control system reads untrusted paths, URLs, object streams, and configuration from repositories that may belong to someone else. It also executes extension code (hooks, helpers) and writes files based on names supplied by the repository. The design problem is to decide, at each boundary, what is trusted, what is validated, and what is refused; and to add those checks without breaking legitimate workflows.

## Timeline

| Date | Commit | Change |
|---|---|---|
| 2017-03-16 | [git@28dc98e343](https://github.com/git/git/commit/28dc98e343) | Collision-detecting SHA-1 (sha1dc) is adopted after SHAttered. |
| 2018-07-26 | [git@c8af66ab8](https://github.com/git/git/commit/c8af66ab8) | `banned.h`: unsafe C string functions are banned at compile time. |
| 2022-03-02 | [git@8959555ce](https://github.com/git/git/commit/8959555ce) | Ownership check for the top-level directory (`safe.directory`). |
| 2024-04-13 | [git@9e65df5ea](https://github.com/git/git/commit/9e65df5ea) | Ownership checks extended to local clones. |
| 2024-05-20 | [git@873a466ea](https://github.com/git/git/commit/873a466ea) | Clone drops protections where hooks are not run: the trust model is refined, not just tightened. |
| 2024-11-04 | [git@b01b9b81d](https://github.com/git/git/commit/b01b9b81d) | Credential protocol rejects carriage returns by default. |
| 2025-05-28 | [git@d2bc61fcab](https://github.com/git/git/commit/d2bc61fcab) | Bundle-URI arbitrary-write fix (CVE-driven). |
| 2025-07-08 | [git@3f07230844](https://github.com/git/git/commit/3f07230844) | `open`/`exec` hardening series (CVE-driven). |

## Turning points

### Collision detection and compile-time banning (2017–2018)

After SHAttered, Git adopts a collision-detecting SHA-1 implementation and plans the SHA-256 migration. The lesson is that a hash used as an identity is a security primitive, not just a naming function. `banned.h` then bans unsafe C string functions at compile time, which prevents whole classes of bugs before they reach review. Both are examples of defense in depth: one defends the identity algorithm, the other defends the code that handles input.

### Ownership and safe.directory (2022)

Git used to trust the repository it found. The ownership check makes discovery a trust decision: if the repository is not owned by the current user, Git refuses to operate unless the path is explicitly allowed. The immediate opt-out (`safe.directory=*`) acknowledges that the check broke CI and container workflows. The later leading-path glob support narrows the exception. The evolution is a template for a security default: check by default, explain the refusal, provide a narrow exception, and iterate on the exception.

### Clone and hook trust refinement (2024)

Ownership checks extend to local clones, and clone drops some protections where hooks are not run. The second change is important: security is not "tighten everything"; it is "check the boundary that actually matters". If a code path does not execute hooks, it does not need the hook protection, and removing it avoids breaking legitimate use.

### Credential and bundle-URI hardening (2024–2025)

The credential protocol rejects carriage returns by default, closing a class of injection through helper output. Bundle-URI fixes an arbitrary-write path. The `open`/`exec` hardening series reduces the ways a repository can influence which program is executed. These are CVE-driven changes: each one names a specific boundary and adds a check, rather than redesigning the whole system.

## What the evolution teaches

- **Security evolves by incident and boundary.** Each fix names a trust boundary that was implicit: repository ownership, hook execution, credential input, bundle-URI writes.
- **Default-on hardening needs an escape hatch.** `safe.directory` broke some workflows and immediately gained an explicit opt-out; the escape hatch must be narrow and auditable.
- **Defense in depth is layered.** `banned.h` prevents classes of bugs at compile time; fsck validates data; path checks validate runtime input; no single layer is sufficient.
- **Compatibility is a security cost.** Refusing unsafe behavior can break legitimate setups; the design must distinguish "untrusted repository" from "trusted but unusual".
- **Refinement is part of security.** The 2024 clone change removes protections where they are not needed; a security model that only tightens becomes unusable.

## Design lessons and boundaries

- **Identify the trust boundary before adding a check.** "Untrusted repository" and "untrusted network peer" are different boundaries; a check for one may be irrelevant to the other.
- **Make the refusal diagnosable.** A security check that fails silently is an operational risk; say what was checked and how to allow it deliberately.
- **When not to copy `safe.directory=*`:** it disables the check; it is for a controlled CI account, not a shared host.
- **When not to add a runtime check:** if a class of bug can be banned at compile time or by the type system, do that first; runtime checks are for boundaries the compiler cannot see.

## Related chapters

- [[repository-discovery-trust]] — the ownership and discovery trust boundary.
- [[path-and-input-security]] — path and input validation.
- [[resource-limits-untrusted-input]] — bounding format-legal but unbounded input.
- [[signatures-and-trust]] — signatures, validity, and trust.
- [[credential-helpers]] — the credential protocol.
- [[evolution-layout-config]] — the config and discovery side of the same history.
