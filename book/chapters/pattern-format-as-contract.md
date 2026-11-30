---
id: pattern-format-as-contract
type: pattern
topic: ARCH
genes: [GIT-API-001, GIT-EVOL-002]
label: "Pattern: Format as Contract (Evolution, Layered Interfaces, and Trust Boundaries)"
description: "The real interface of a long-lived system is its on-disk format and wire protocol, not some function library: the on-disk format carries a version number and named extensions and is refused when unknown; protocol capabilities are negotiated item by item; the command interface is split into a \"promised stable\" layer and a \"freely changeable\" layer; executable extension points are trusted by owner."
---
This is the L5 layer of [[git-inspired-architecture]]. The longer a system lives, the more its format matters than its code: repository files will be opened by programs ten years later, protocols will connect to peers twenty versions away, and command output will be parsed by thousands of scripts. AOSA judges that Git's "face" is no longer the command line but the repository format and protocol (V2-006-082). This chapter organizes Git's means of managing these contracts into one pattern: **how to evolve, what is promised to whom, and who may execute what**.

## The problem it solves

- A new feature changes the on-disk format; what happens when an old program opens a new repository?
- How do new and old clients and servers interoperate across different feature sets?
- The same tool serves both people and scripts; the interface must improve, yet scripts must not break. What do you do?
- The system allows executing extension code (hooks, plugins); how do you prevent data from bringing code in?
- To let others reimplement it in another language, what is the interface that must be frozen?

## Code map: how Git does it

| Contract | Evolution mechanism | Git's implementation |
|---|---|---|
| On-disk format | Version number + named extensions, refused when unknown | [`git@03b4152:setup.c#L718-L748`](https://github.com/git/git/blob/03b4152/setup.c#L718-L748), [`git@03b4152:setup.c#L888-L925`](https://github.com/git/git/blob/03b4152/setup.c#L888-L925) |
| Key extensions | Object hash and ref storage are both extensions | [`git@03b4152:setup.c#L660-L710`](https://github.com/git/git/blob/03b4152/setup.c#L660-L710) |
| Object type numbers | Hard-coded in the pack format, with one slot left | [`git@03b4152:object.h#L95-L110`](https://github.com/git/git/blob/03b4152/object.h#L95-L110) |
| Wire protocol | Capability advertisement + client selection; v2 is a command-style capability table | [`git@03b4152:upload-pack.c#L1196-L1232`](https://github.com/git/git/blob/03b4152/upload-pack.c#L1196-L1232), [`git@03b4152:serve.c#L110-L190`](https://github.com/git/git/blob/03b4152/serve.c#L110-L190) |
| The strict side of the protocol | Requesting a capability that was not advertised is an error | [`git@03b4152:serve.c#L310-L315`](https://github.com/git/git/blob/03b4152/serve.c#L310-L315) |
| Command interface | plumbing stable, porcelain changeable, written in the manual | [`git@03b4152:Documentation/git.adoc#L304-L309`](https://github.com/git/git/blob/03b4152/Documentation/git.adoc#L304-L309) |
| Machine-readable output | Stable machine-readable mode of porcelain commands | [`git@03b4152:Documentation/git-status.adoc#L39-L46`](https://github.com/git/git/blob/03b4152/Documentation/git-status.adoc#L39-L46) |
| Command classification | List-driven | [`git@03b4152:command-list.txt#L1-L30`](https://github.com/git/git/blob/03b4152/command-list.txt#L1-L30) |
| Trusting extension code | Owner check and protected configuration | [`git@03b4152:setup.c#L1423-L1461`](https://github.com/git/git/blob/03b4152/setup.c#L1423-L1461), [`git@03b4152:Documentation/config/safe.adoc#L28-L35`](https://github.com/git/git/blob/03b4152/Documentation/config/safe.adoc#L28-L35) |
| External input | Quarantine, visible only after hooks | [`git@03b4152:Documentation/git-receive-pack.adoc#L240-L264`](https://github.com/git/git/blob/03b4152/Documentation/git-receive-pack.adoc#L240-L264) |

## Key design decisions

### 1. On-disk format: failing is safe

Starting from repository format version 1, any unrecognized name under `extensions.*` makes Git refuse to open the repository ([`git@03b4152:setup.c#L888-L925`](https://github.com/git/git/blob/03b4152/setup.c#L888-L925)). The SHA-256 object format and reftable ref storage are both introduced as extensions ([`git@03b4152:setup.c#L660-L710`](https://github.com/git/git/blob/03b4152/setup.c#L660-L710)). An old program that sees an unknown extension stops rather than reading and writing according to its own understanding and corrupting the data. **Rule: a format difference that can corrupt data must make old readers fail explicitly.**

### 2. Wire protocol: negotiate first, then degrade

Capabilities are advertised by the server and chosen by the client ([`git@03b4152:upload-pack.c#L1196-L1232`](https://github.com/git/git/blob/03b4152/upload-pack.c#L1196-L1232)). With a new server and an old client, new capabilities simply go unused; but if the client requests a capability the server did not advertise, a v2 server returns an error directly ([`git@03b4152:serve.c#L310-L315`](https://github.com/git/git/blob/03b4152/serve.c#L310-L315)). Degradation is **negotiated**, not guessed. v0's "hide the capability list after a NUL" for compatibility with the oldest clients is the typical price of patching a format that reserved no extension slot.

### 3. Layered interface: promise stability only to those who need it

The manual states explicitly: plumbing's input, output, options, and semantics are much more stable, while porcelain may change to improve the experience ([`git@03b4152:Documentation/git.adoc#L304-L309`](https://github.com/git/git/blob/03b4152/Documentation/git.adoc#L304-L309)). The same feature can also offer stable output through a machine-readable mode; for example `status --porcelain` promises stability across versions and independence from user configuration ([`git@03b4152:Documentation/git-status.adoc#L39-L46`](https://github.com/git/git/blob/03b4152/Documentation/git-status.adoc#L39-L46)). Stability is expensive, so give it only to the small part scripts need; leave the rest free.

### 4. Freeze the format, not the implementation

Git's C core assumes `die()` exits and global state, so it cannot be embedded as a library (see [[plumbing-porcelain]]). But because the format and protocol are public and stable, libgit2, JGit, and others can reimplement it independently (V2-006-077, V2-006-078). **The true external API is the byte format.** A new system should write a format specification document from day one and constrain all implementations with an implementation-independent set of test vectors (input bytes → expected ID / parse result).

### 5. Trust boundary: data must not bring code in

Hooks and configuration are local and are not transferred by sync. Repository discovery checks the directory owner; if the owner is not the current user, it does not read configuration or run hooks, and the only exception can be written in the protected configuration's `safe.directory` ([`git@03b4152:setup.c#L1423-L1461`](https://github.com/git/git/blob/03b4152/setup.c#L1423-L1461), [`git@03b4152:Documentation/config/safe.adoc#L28-L35`](https://github.com/git/git/blob/03b4152/Documentation/config/safe.adoc#L28-L35)). Data from an external push first enters the quarantine and becomes visible only after the hooks ([`git@03b4152:Documentation/git-receive-pack.adoc#L240-L264`](https://github.com/git/git/blob/03b4152/Documentation/git-receive-pack.adoc#L240-L264)). **Rule: a switch that controls "whether code executes" may only come from a trust layer higher than the data.**

## Implementation recipe

When designing a contract for a new system, it is advisable to write the following into the format specification from day one:

1. **File header**: magic number + format version + extension list; a reader refuses an unrecognized required extension.
2. **The ID's external representation carries an algorithm prefix**, for example `sha256:…` (compare the cost of Git adding an algorithm table in [[pattern-content-addressed-store]]).
3. **Leave a slot free in type numbers**, reserved for the future like Git's type 5 ([`git@03b4152:object.h#L95-L110`](https://github.com/git/git/blob/03b4152/object.h#L95-L110)).
4. **Protocol handshake**: both sides exchange capability lists; unknown capabilities are ignored; requesting a capability the other side did not advertise is an error.
5. **Interface grading**: list the "stable interface list" in the documentation (commands, output formats, exit codes); everything else is unstable by default.
6. **Test vectors**: give a canonical encoding sample and expected ID for each record type, for other implementations to compare against.
7. **Trust layering**: configuration is split by scope, and security switches accept only a high-trust layer; extension code is loaded only from a local location whose owner is trusted.

## Tests and checks you must write

1. **Forward-compatibility test**: open a repository carrying a "future extension" with the current version; it must refuse explicitly, not silently read and write.
2. **Version-interop matrix**: pair clients and servers from the last N versions and run sync and basic operations.
3. **Stable-output snapshot test**: snapshot every command output marked stable; any change requires explicit approval.
4. **Cross-implementation consistency test**: all implementations run the same set of test vectors.
5. **Trust-boundary test**: create a repository directory as another user, plant hooks and configuration, and the current user's commands must not execute them.

## Reusable conclusions

- Suitable for: any system whose file format will be kept for a long time, whose protocol will interoperate across versions, whose tool will be called by scripts, or which allows plugin extensions.
- The on-disk format fails safe; the protocol negotiates before degrading; promise stability only to those who need it; freeze the format, not the implementation; the switch that executes code comes only from a high-trust layer.

**When not to copy this**:

- A short-lived internal service with only one deployed version (all clients upgrade together with the service) does not need complex capability negotiation; one version number is enough.
- For an early prototype whose format is still being tried out fast, freezing a stable interface too early locks in the design; mark everything "unstable" explicitly first, and draw the stability line once the shape settles.
- "Refuse unknown extensions" does not apply to purely presentational data (such as optional metadata or UI hints); such fields should be designed to be ignorable, otherwise they needlessly block old versions.

**For ledger systems**: a ledger usually outlives the software that implements it, so "the format and protocol are the contract, and the implementation may be replaced" matters more for a ledger than for version control: ten years from now it must still be possible to read and verify today's records. The specific requirements are: the record format carries a version and algorithm identifiers, and the hash and signature algorithms can be changed (see [[hash-function-transition]]); an extension that changes existing semantics must make old software refuse explicitly; output for machines is a stable interface (see [[plumbing-porcelain]]); the export can be reproduced byte for byte (see [[archive-reproducible-export]]).

## Comparison with AOSA

- V2-006-038, V2-006-039: AOSA introduces the plumbing/porcelain layering and the non-embeddable problem caused by `die()`. This chapter merges the two into one conclusion: what is stable is the format and command contract, not the C functions.
- V2-006-082, V2-006-083: AOSA holds that Git's future is the repository format and protocol, and points out that the reimplementations were not yet stable at the time. v2.56.1's repository format extensions and protocol v2 capability table are the mechanisms that let this contract keep evolving.

## Related chapters

- [[git-inspired-architecture]]: where the L5 layer sits in the whole.
- [[plumbing-porcelain]], [[transport-protocol]], [[repository-layout]], [[hooks]]: the details of each contract in Git.
- [[pattern-content-addressed-store]]: algorithm prefixes and canonical encoding.
- [[pattern-set-reconciliation-sync]]: where capability negotiation sits in the sync protocol.
- Redis code-level dossier: [Pattern: The Stored Format Is a Contract](https://redis.memify.wiki/#/wiki/pattern-format-as-contract) — the same contract pattern applied to RDB, AOF, RESP, and module data.

## See also in other codebases

- [nginx: Configuration Parsing and Inheritance](https://nginx.memify.wiki/#/wiki/config-parsing-and-inheritance) — nginx treats its configuration syntax and inheritance rules as a stable contract that modules and operators both depend on.
- [SQLite: B-tree Page Format and Cursors](https://sqlite.memify.wiki/#/wiki/btree-page-format-and-cursors) — SQLite treats the B-tree page header as a format contract with a versioned header and checksum discipline.
- [SQLite: Dynamic Types and Affinity](https://sqlite.memify.wiki/#/wiki/dynamic-types-and-affinity) — the record serial type is a second contract, one that fixes how values are encoded rather than how they are typed.
- [SQLite: Pattern: Compile to a Register Machine](https://sqlite.memify.wiki/#/wiki/pattern-compile-to-a-register-machine) — VdbeOp applies the same discipline to an internal instruction record.
- [ZeroMQ: Wire Protocol and Handshake](https://zeromq.memify.wiki/#/wiki/wire-protocol-and-handshake) — ZeroMQ freezes a binary framing and handshake so independently versioned peers can interoperate.
- [ZeroMQ: Pattern: Negotiated Wire Protocol](https://zeromq.memify.wiki/#/wiki/pattern-negotiated-wire-protocol) — the generalization: capabilities are negotiated before either side commits to an encoding.
- [SQLAlchemy: SQL Expression Language](https://sqlalchemy.memify.wiki/#/wiki/sql-expression-language) — the expression tree is a contract between application code and many SQL dialects.
- [SQLAlchemy: Schema DDL and Migrations](https://sqlalchemy.memify.wiki/#/wiki/schema-ddl-and-migrations) — DDL and migration metadata form a second contract that outlives a single application version.
- [React: Pattern: Streaming Row Protocol](https://react.memify.wiki/#/wiki/pattern-streaming-row-protocol) — React Flight streams self-describing rows with ids and references, a live wire contract rather than Git's on-disk format.
- [PyTorch: Operator Definitions and Code Generation](https://pytorch.memify.wiki/#/wiki/aten-operator-codegen) — a YAML operator schema is the single source of truth that generated code must obey, a build-time contract between schema and implementation.

