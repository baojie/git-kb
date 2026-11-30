---
id: credential-helpers
type: security
topic: SEC
genes: [GIT-SEC-006]
label: "Credential helpers: hand the secret to an external process over a line protocol"
description: "Git does not keep passwords itself: when it needs credentials it calls one or more external helpers in configuration order, exchanging fields such as protocol, host, path, username, and password over a minimal line-oriented \"key=value\" protocol; a helper has the three actions get, store, and erase, called when credentials are needed, after successful authentication, and after failed authentication; configuration is matched by URL, and http does not use the path as a key by default; any value containing a newline is rejected, a carriage return is rejected by default, and a request missing host or protocol is refused; credentials can carry an expiry time, and a helper can ask Git to stop."
---

Any system that needs to access a remote must handle credentials, and credential management is a domain unrelated to the business that is very easy to get wrong: plaintext on disk, leaks in logs, cross-site misuse, stale secrets never cleaned up. Git's approach is **not to manage it at all**: the main program knows only "I need to access this URL and need a credential," and where it actually comes from (the operating system keychain, an in-memory cache, corporate SSO, a hardware token) is entirely up to an external credential helper process, with a line protocol so simple it can be written by hand between the two. This comes from the same source as the extension style in [[hooks]] and [[content-filters-streaming]]: **a stable process protocol plus a replaceable external implementation**.

## The problem it solves

- Different platforms and organizations have different secret stores (the macOS keychain, Windows Credential Manager, libsecret, a company's OAuth service), and a main program cannot possibly build them all in.
- Credentials must be distinguished by site: on the same machine, accessing the company server and a personal hosting platform should use different identities.
- Credentials expire: when a password changes or a token expires, the system must be able to clear the stale credential instead of repeatedly trying the old one.
- When credentials pass between processes, a slight format ambiguity can allow injection: a URL with a newline hidden in the username might make a downstream program treat the attacker-specified host as a different host.

## Code map

- Three actions: `credential_fill` calls the helpers' `get` in order and stops once it has a username and password (or token), asking interactively only if all fail ([`git@03b4152:credential.c#L504-L545`](https://github.com/git/git/blob/03b4152/credential.c#L504-L545)); on successful authentication it calls `store` ([`git@03b4152:credential.c#L547-L563`](https://github.com/git/git/blob/03b4152/credential.c#L547-L563)); on failed authentication it calls `erase` and clears the secret from memory ([`git@03b4152:credential.c#L565-L581`](https://github.com/git/git/blob/03b4152/credential.c#L565-L581)).
- How helpers are invoked: a helper name starting with `!` is treated as a shell command, an absolute path is executed directly, and any other name is expanded to `git credential-<name>`, followed by the action name ([`git@03b4152:credential.c#L484-L502`](https://github.com/git/git/blob/03b4152/credential.c#L484-L502)); the request is written to standard input and the result read from standard output ([`git@03b4152:credential.c#L444-L482`](https://github.com/git/git/blob/03b4152/credential.c#L444-L482)).
- Protocol fields: it reads `username`, `password`, `protocol`, `host`, `path`, and `url`, as well as capability declarations, `password_expiry_utc`, `oauth_refresh_token`, `quit`, and so on ([`git@03b4152:credential.c#L314-L390`](https://github.com/git/git/blob/03b4152/credential.c#L314-L390)); when writing, a value containing a newline aborts immediately, and with `protectProtocol` enabled a carriage return also aborts ([`git@03b4152:credential.c#L392-L407`](https://github.com/git/git/blob/03b4152/credential.c#L392-L407)).
- Matching configuration by URL: configuration such as `credential.<URL>.helper` is matched by URL rules; an empty value clears the configured helper list; a request missing host or protocol is refused; http(s) does not use the path as part of the match by default ([`git@03b4152:credential.c#L106-L138`](https://github.com/git/git/blob/03b4152/credential.c#L106-L138), [`git@03b4152:credential.c#L172-L208`](https://github.com/git/git/blob/03b4152/credential.c#L172-L208)).
- Two reference implementations: the in-memory cache helper caches for 900 seconds by default ([`git@03b4152:builtin/credential-cache.c#L140-L156`](https://github.com/git/git/blob/03b4152/builtin/credential-cache.c#L140-L156)); the file storage helper sets `umask(077)` at startup ([`git@03b4152:builtin/credential-store.c#L169-L188`](https://github.com/git/git/blob/03b4152/builtin/credential-store.c#L169-L188)).
- Documentation: multiple helpers are tried in order ([`git@03b4152:Documentation/gitcredentials.adoc#L194-L202`](https://github.com/git/git/blob/03b4152/Documentation/gitcredentials.adoc#L194-L202)).

## Key design decisions

### 1. The main program keeps no secrets; it only says clearly "what is being accessed"

**Approach**: when credentials are needed, Git writes the information it knows (protocol, host, path, and possibly the username) to the helper, which returns a username and password or token ([`git@03b4152:credential.c#L444-L482`](https://github.com/git/git/blob/03b4152/credential.c#L444-L482)). A helper can be any executable: a `!` prefix means a shell command, an absolute path is executed directly, and any other name is expanded to `git credential-<name>` ([`git@03b4152:credential.c#L484-L502`](https://github.com/git/git/blob/03b4152/credential.c#L484-L502)).

**Why**: secret storage is deeply tied to the operating system and organizational policy, and those who understand it best are the platform vendors and enterprise identity teams. Moving credentials entirely out of the main program means Git does not need to implement any kind of secret store and does not bear their security responsibility; anyone can write a new helper to connect to the company's single sign-on system.

**Cost**: every credential request starts an external process; the quality of the helper itself decides security, and a helper configured to write passwords into a plaintext file cannot be stopped by Git.

### 2. Three actions in the lifecycle: get, store, erase

**Approach**: `credential_fill` calls each helper's `get` in configuration order, and the first helper that supplies a complete credential wins; if a credential has expired it is treated as not obtained and the next helper is asked; a helper can return `quit=1` to make Git stop immediately; only if all fail does Git ask the user interactively ([`git@03b4152:credential.c#L504-L545`](https://github.com/git/git/blob/03b4152/credential.c#L504-L545)). After successful authentication with that credential, `credential_approve` calls `store` on all helpers, and expired credentials are not stored ([`git@03b4152:credential.c#L547-L563`](https://github.com/git/git/blob/03b4152/credential.c#L547-L563)); after failed authentication, `credential_reject` calls `erase` on all helpers and clears the password and refresh token from memory ([`git@03b4152:credential.c#L565-L581`](https://github.com/git/git/blob/03b4152/credential.c#L565-L581)).

**Why**: only the user of the credential knows whether it really works: the password a helper supplies may already have been changed. Storing only after successful authentication and deleting immediately after failure makes the stored credentials automatically converge to "the most recent one proven valid." A chain of multiple helpers lets layered policies such as "check the memory cache first, then the system keychain, and finally ask the user" be implemented by configuration alone.

**Cost**: `store` writes to all helpers, so a read-only enterprise helper also receives store requests (it is up to the helper to ignore them); on failure, `erase` also deletes same-named credentials that may still be valid in other helpers.

### 3. The protocol is line-oriented "key=value" text, and injection is strictly prevented

**Approach**: both request and response are one `key=value` per line, terminated by a blank line; fields include `protocol`, `host`, `path`, `username`, `password`, and `url`, plus newer capability declarations, expiry time, refresh token, and so on ([`git@03b4152:credential.c#L314-L390`](https://github.com/git/git/blob/03b4152/credential.c#L314-L390)). When writing, any value containing a newline aborts immediately; with `credential.protectProtocol` (a configuration item) enabled, a carriage return also causes an abort, and the error message even says how to turn the protection off ([`git@03b4152:credential.c#L392-L407`](https://github.com/git/git/blob/03b4152/credential.c#L392-L407)).

**Why**: a protocol simple enough that a helper can be written in a few lines of shell is crucial to the ecosystem. But a "one field per line" protocol is most afraid of a separator hidden in a value: one newline in a username can forge a new `host=` line, making the helper answer a credential request for the attacker's host as though it were another host. So separators are hard-rejected rather than escaped; on some platforms a carriage return is also treated as a line ending, so it is rejected too.

**Cost**: a legitimate value that really contains a newline cannot be passed; the option to turn off carriage-return protection means security can be weakened by configuration.

### 4. Choose configuration by URL, and refuse requests with incomplete information

**Approach**: `credential_apply_config` first checks that the request has a host and a protocol, and refuses to work if either is missing; it then reads `credential.<URL>.*` configuration using URL matching rules, for example to specify a helper or username for one domain; an empty `helper` value means clearing the previously configured helper list; for http(s), the path is dropped by default and credentials are matched by protocol and host alone, unless `useHttpPath` is set ([`git@03b4152:credential.c#L106-L138`](https://github.com/git/git/blob/03b4152/credential.c#L106-L138), [`git@03b4152:credential.c#L172-L208`](https://github.com/git/git/blob/03b4152/credential.c#L172-L208)).

**Why**: credentials are per site, so the same helper chain must give different answers for company and personal sites. Refusing a request without a host is to keep an unparsable URL from becoming a wildcard request that "matches any host." http ignores the path by default because all repositories on the same host usually share one account; some hosting arrangements distinguish permissions by path, so the switch is kept. An empty value clearing the list lets local configuration replace the global helper chain completely rather than only appending to it (the same issue as "the last one wins" in [[config-system]], where multi-valued keys need an explicit reset).

**Cost**: URL matching rules (wildcards, subdomains, ports, paths) are complex, and users find it hard to predict whether a given configuration takes effect.

### 5. Credentials can expire, and the reference implementations default to conservative

**Approach**: a helper can return `password_expiry_utc` along with the credential; Git discards an already-expired credential, continues to the next helper, and does not store an expired credential back ([`git@03b4152:credential.c#L522-L533`](https://github.com/git/git/blob/03b4152/credential.c#L522-L533), [`git@03b4152:credential.c#L553-L554`](https://github.com/git/git/blob/03b4152/credential.c#L553-L554)). The built-in in-memory cache helper caches for only 900 seconds by default ([`git@03b4152:builtin/credential-cache.c#L140-L156`](https://github.com/git/git/blob/03b4152/builtin/credential-cache.c#L140-L156)); the file storage helper sets `umask` to 077 at startup, ensuring the credential file is readable only by its owner ([`git@03b4152:builtin/credential-store.c#L169-L188`](https://github.com/git/git/blob/03b4152/builtin/credential-store.c#L169-L188)).

**Why**: short-lived tokens (OAuth, one-time access tokens) are increasingly common, and the system must know "when this secret can no longer be used." The defaults of the reference implementations reflect the principle of least exposure: short cache time, strict file permissions.

**Cost**: the file storage helper still stores plaintext, only with restricted permissions; its very existence is a compromise between convenience and security.

## Reusable conclusions

- **The main program keeps no secrets**: when a credential is needed, ask an external helper with "what is being accessed"; storing, encrypting, and rotating the secret are the helper's job.
- **The credential lifecycle = get / store after successful authentication / erase after failed authentication**, so storage automatically converges to the most recently proven-valid credential.
- **Multiple helpers form a chain in order**, and the first to give a complete answer wins; a helper can ask to stop.
- **The line protocol hard-rejects separators rather than escaping them**; requests missing a key field (host, protocol) are always refused.
- **Match credential configuration by target, and allow it to fully replace configuration from a higher layer**; credentials carry an expiry time, and the reference implementations default to a short cache and strict permissions.

**When not to copy this**:

- Service-to-service authentication between machines (CI, backend services) should not rely on interactive prompts and a local keychain; use the platform's workload identity or short-term token injection instead.
- In latency-sensitive, extremely high-frequency scenarios, starting an external process for every credential request is too slow; a resident agent process or in-memory cache is needed.
- Do not recommend a file-storage helper to users as the default; it is suitable only as a last resort when there is no better secret store.

**For ledger systems**: the practice of the main program keeping no secrets and delegating to an external helper should be copied: neither the ledger client nor the server should write signing keys or access tokens into its own configuration or logs. Two things should be strengthened: authentication between machines should prefer the platform's workload identity over long-lived static credentials; each use of a credential should be traceable to a principal in the audit log, and diagnostic and telemetry output should be redacted by default (see [[observability-trace2]], [[diagnostics-supportability]]).

## Comparison with AOSA

- V2-006-037, V2-006-038: AOSA describes Git's Unix toolkit philosophy. The credential helper is that philosophy applied to security: Git is responsible only for the protocol, and the concrete implementation is left to an independent small program.
- AOSA does not discuss credential management; the expiry time, refresh token, capability declarations, and other fields of credential helpers are all developments after the book, and this dossier's shallow clone cannot verify their exact dates.

## Related chapters

- [[git-inspired-architecture]]: credentials belong to the trust boundary of the L5 contract layer; the corresponding pattern chapter is [[pattern-format-as-contract]].
- [[hooks]], [[content-filters-streaming]]: the same "process protocol + external implementation" extension style.
- [[path-and-input-security]]: the same kind of defense against separators and injection.
- [[observability-trace2]]: a password in a URL is redacted in trace logs by default.
- [[config-system]]: configuration matched by URL, and resetting multi-valued keys.
