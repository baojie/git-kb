---
id: GIT-SEC-006
topic: SEC
checklist_row: 25
title: "Credential helpers"
chapters: [credential-helpers]
description: "Keep no secrets in the main program: ask an external helper for what is needed by target, with get, store-after-success, and erase-after-failure, over a line protocol that hard-rejects separators."
born: 2026-11-30
---

## The design question

A client must authenticate to many sites, and every platform and organization stores secrets differently: an OS keychain, an enterprise single sign-on, a hardware token. Implementing all of them in the main program is impossible, but passing secrets between processes risks injection, and a stale secret that is never cleared is a standing liability. Where do credentials live, and what is the smallest protocol that keeps them out of the business code?

## Git's answer

The main program keeps no secrets. It describes what it is accessing (protocol, host, path, and possibly a username) and delegates the rest. Helpers are tried in configuration order: a `!` prefix means a shell command, an absolute path is executed directly, and any other name expands to `git credential-<name>` followed by the action. The lifecycle has three actions. `credential_fill` calls `get`, takes the first complete credential, skips an expired one, honors a helper's `quit=1`, and prompts interactively only if every helper fails. `credential_approve` calls `store` on all helpers after successful authentication and does not store an expired credential. `credential_reject` calls `erase` on all helpers after a failure and clears the password and refresh token from memory.

The protocol is one `key=value` per line, terminated by a blank line, carrying protocol, host, path, username, password, url, capability declarations, `password_expiry_utc`, and `oauth_refresh_token`. Injection is prevented by hard rejection rather than escaping: a value containing a newline aborts, and with `credential.protectProtocol` a carriage return also aborts. Configuration is matched by URL under `credential.<URL>.*`, an empty helper value clears the inherited list, a request lacking host or protocol is refused, and http(s) ignores the path unless `useHttpPath` is set. The reference helpers default conservatively: the in-memory cache holds a credential for 900 seconds, and the file store sets `umask(077)` so the file is owner-only.

## Evidence

- `git@03b4152:credential.c#L504-L545` — `credential_fill` calls helpers' get in order and gives up to an interactive prompt.
- `git@03b4152:credential.c#L547-L563` — a credential is stored only after successful authentication.
- `git@03b4152:credential.c#L565-L581` — a failed credential is erased from helpers and memory.
- `git@03b4152:credential.c#L392-L407` — a value containing a newline aborts the protocol write.
- `git@03b4152:credential.c#L106-L138` — requests without a host or protocol are refused, and configuration matches by URL.
- `git@03b4152:builtin/credential-store.c#L169-L188` — the file store restricts its file to the owner with `umask(077)`.

## Cost

Every credential request starts an external process, and a helper configured to write plaintext cannot be stopped by Git; the security of the whole chain is the weakest helper's. `store` goes to all helpers, including read-only ones that must ignore it, and `erase` can delete a same-named credential that is still valid elsewhere. A legitimate value containing a newline cannot be transmitted. Carriage-return protection can be turned off by configuration, so security can be weakened locally. URL matching with wildcards, subdomains, ports, and paths is complex enough that users cannot easily predict whether a rule takes effect.

## When not to

- Machine-to-machine authentication in CI or backend services: interactive prompts and a local keychain are the wrong model; use the platform's workload identity or short-lived token injection.
- Latency-sensitive, very high-frequency requests: starting a process per request is too slow; use a resident agent or an in-memory cache with a lifetime.
- A general recommendation for end users: the plaintext file store is a last resort, not a default, when no better secret store exists.

## Related genes

- [GIT-SEC-003](GIT-SEC-003-signatures-and-trust.md) — signing keys are the other secret that must not live in configuration or logs.
- [GIT-SEC-004](GIT-SEC-004-untrusted-input-boundaries.md) — the same discipline of rejecting separators and injecting arguments safely.
- [GIT-OBS-001](GIT-OBS-001-privacy-preserving-diagnostics.md) — ensuring credentials never appear in diagnostics or traces.
