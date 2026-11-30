# Topic Codes for Per-Project Knowledge Entries

This page reproduces the shared specification that defines the **topic segment** of per-project knowledge entry IDs. It is the single authoritative definition: the `CDX` methods keep their own numbering, and this specification governs only entries organized by software.

## 1. ID format

```
<software>-<topic>-<three-digit sequence>
```

| Segment | Rule | Example |
|---|---|---|
| Software | Uppercase short name of the software, `A-Z0-9` only, no hyphen | `GIT`, `REDIS`, `K8S` |
| Topic | One code from the table in section 3, 3-4 uppercase letters | `ARCH`, `STOR`, `PRAC` |
| Sequence | Three digits, zero-padded, starting at `001`; counted independently per `(software, topic)` | `001`, `047` |

- Examples: `GIT-ARCH-001`, `REDIS-STOR-003`, `K8S-DIST-002`.
- Sequence numbers are allocated in **creation order**, not reordered by reading order. A published number is never reused; a gap left by a deletion stays.
- **One knowledge entry has exactly one primary code.** Cross-topic material is linked, not duplicated and not given a second code. The one exception is `GUID`: each software knowledge base has exactly one overview entry.

## 2. Software segment

**How to choose it:** the community's usual uppercase short name. If there is no established short name, take the repository name, drop the organization prefix, and drop implementation suffixes such as `-project` or `lib`. When names collide or an abbreviation is ambiguous, the table below decides; do not invent a new abbreviation on the spot.

| Software | Representative repository | Note |
|---|---|---|
| `GIT` | `git/git` | |
| `SQLITE` | `sqlite/sqlite` | |
| `REDIS` | `redis/redis` | |
| `NGINX` | `nginx/nginx` | |
| `LLVM` | `llvm/llvm-project` | Drop `-project` |
| `K8S` | `kubernetes/kubernetes` | Community short name, not `KUBERNETES` |
| `REACT` | `facebook/react` | |
| `PYTORCH` | `pytorch/pytorch` | |
| `ZMQ` | `zeromq/libzmq` | Community short name for ZeroMQ, not `LIBZMQ` |
| `SQLALCHEMY` | `sqlalchemy/sqlalchemy` | |

When a new software is added, add a row here. The table is a register of known values, not a closed enumeration; once a new segment has two or more entries, it must be registered so that one software never appears under two spellings.

## 3. Topic codes

There are 22 codes, each at most four uppercase letters. Each code is defined by **the design question it answers**, not by a source directory or a navigation group.

| Code | Name | Design question it answers | What it does not take |
|---|---|---|---|
| `GUID` | Overview and reading guide | What is this software's overall architecture, terminology, and reading order? | Specific mechanisms; those go to their own topics |
| `ARCH` | Architecture and layering | What are the system's parts, and which way do dependencies point? | Public commitments to callers (→ `API`); plugin protocols at replaceable points (→ `EXT`) |
| `DATA` | Data model and representation | What is a record or a value, how is it represented, and what invariants hold? | On-disk or on-wire formats and recovery (→ `STOR`); encodings added for speed (→ `PERF`) |
| `STOR` | Storage and persistence | In what format does data land on a medium, how is it read back, how is it recovered? | In-memory abstract models (→ `DATA`); multi-component failure handling (→ `RELY`) |
| `TXN` | Transactions and consistency | How do multi-step modifications commit atomically, roll back, and isolate? | History and ordering of committed versions (→ `VER`); cross-node replication (→ `DIST`) |
| `VER` | Versions and change history | How does the system record, identify, and compare its own versions and history? | Migration and deprecation across releases (→ `EVOL`) |
| `QRY` | Query and indexing | How are data or symbols located, filtered, and traversed? | The computation that executes a query (→ `EXEC`); the persistent format of an index (→ `STOR`) |
| `EXEC` | Execution engine and compilation | How are requests or programs turned into actual computation (VM, interpreter, code generation, renderer)? | Query plans and index selection (→ `QRY`); concurrent scheduling (→ `CONC`) |
| `CONC` | Concurrency and scheduling | Who runs when, and how is simultaneous work coordinated? | Cross-node coordination (→ `DIST`); pure throughput optimization (→ `PERF`) |
| `MEM` | Memory management | How is memory allocated, reused, and reclaimed, and who owns the lifetime? | Overall strategies that trade cache for speed (→ `PERF`) |
| `COMM` | Protocols and communication | What is the byte or message format, handshake, negotiation, and state machine on one connection? | Replication and coordination among nodes (→ `DIST`); in-process function interfaces (→ `API`) |
| `DIST` | Distribution and coordination | How do independent nodes replicate, elect leaders, partition, and detect failure? | The wire format of a single connection (→ `COMM`); thread coordination within one machine (→ `CONC`) |
| `PERF` | Performance and scale | How are throughput and latency maintained as data and concurrency grow? | Memory ownership and allocators (→ `MEM`); concurrent correctness (→ `CONC`) |
| `RELY` | Reliability and fault tolerance | How does the system continue or recover when components fail, crash, or the network partitions? | The normal-path persistence format (→ `STOR`); adversarial threats (→ `SEC`) |
| `SEC` | Security and trust | Where is the trust boundary when facing malicious input and untrusted parties? | Non-adversarial failures (→ `RELY`) |
| `API` | Interface design and layering | What does the caller depend on, and how are interfaces layered and kept stable? | Internal module decomposition (→ `ARCH`); wire formats (→ `COMM`) |
| `EXT` | Extension and plugins | At which points does external code attach, and what is the attach protocol? | Changing behavior through configuration (→ `CFG`) |
| `CFG` | Configuration and policy | Without writing code, which configuration or policy decides behavior? | Plugin code (→ `EXT`); build and release processes (→ `PRAC`) |
| `OBS` | Observability and debugging | How is internal state made visible at runtime (logs, metrics, tracing, debug interfaces)? | Pre-release verification (→ `TEST`) |
| `TEST` | Testing and verification | How is correct behavior demonstrated before release (test frameworks, fuzzing, conformance tests)? | Runtime diagnostics (→ `OBS`) |
| `EVOL` | Evolution and compatibility | How does the system migrate, deprecate, and stay compatible across releases? | The history the system records internally (→ `VER`) |
| `PRAC` | Engineering practice | Cross-cutting conventions: coding rules, error handling, portability, build, and governance. | Do not use it as a fallback when a dedicated code fits |

### 3.1 Directions that were merged rather than given a code

| Direction | Disposition | Reason |
|---|---|---|
| `SYNC` synchronization | Split into `DIST` + `COMM` | The multi-node/multi-replica coordination side belongs to `DIST`; the wire format and handshake side belongs to `COMM`. A separate code would overlap both. |
| `BUILD` build, dependencies, release | `PRAC` | Transferable design of the build system (for example amalgamation or layered CMake) is still recorded under `PRAC`; no separate code. |
| `GOV` governance and community | `PRAC` | Contribution process and release governance are engineering practice; they are not mixed with code-design topics. |
| `I18N` internationalization | `PRAC` | None of the first ten candidate projects has i18n as a core design topic. |

## 4. Boundary rules

When two codes both seem to fit, decide by **the page's core design question**, not by the navigation group the page happens to sit in.

| Ambiguous pair | Test |
|---|---|
| `DATA` vs `STOR` | Ask "what is this thing and how is it represented?" → `DATA`; ask "how does it land on a medium, how is it read back or recovered?" → `STOR`. In-memory layout and invariants are `DATA`; file formats, logs, snapshots, and replay are `STOR`. |
| `TXN` vs `VER` | Ask "how do multiple writers commit atomically or isolate?" → `TXN`; ask "how are committed versions numbered, ordered, compared, and traced?" → `VER`. |
| `DIST` vs `COMM` | Ask "what are the bytes and state machine on one connection?" → `COMM`; ask "how do multiple nodes or replicas agree, replicate, elect, and partition?" → `DIST`. |
| `ARCH` vs `API` | Ask "how is the inside divided and where do dependencies point?" → `ARCH`; ask "what does the caller depend on and how is it kept stable?" → `API`. |
| `VER` vs `EVOL` | Ask "how does the running system record its own history?" → `VER`; ask "how does it migrate and deprecate across releases?" → `EVOL`. |
| `CONC` vs `PERF` | A problem that still holds with concurrency removed → `PERF`; ask "who runs when and how is it coordinated?" → `CONC`. |
| `RELY` vs `STOR` | Normal-path write, read, and recovery mechanisms → `STOR`; retries, degradation, and failover after component failure → `RELY`. |
| `SEC` vs `RELY` | Adversarial threats and trust boundaries → `SEC`; non-adversarial crashes, timeouts, and partitions → `RELY`. |
| `OBS` vs `TEST` | Seeing internal state at runtime → `OBS`; proving correctness before release → `TEST`. |
| `CFG` vs `EXT` | Changing a value or policy → `CFG`; attaching external code → `EXT`. |
| `PRAC` fallback | Use it only when no dedicated code fits. If a direction keeps recurring, consider adding a code (see section 6). |

## 5. Git's nine navigation groups

Git's `type` field is a **site navigation group**, not a topic code. One group can split across several codes, but each page still takes exactly one primary code under the rules in section 4.

| Git group | Primary code | Pages that split off |
|---|---|---|
| guide | `GUID` | — |
| pattern | `ARCH` | — |
| storage | `STOR` | Data models of objects, refs, and the index → `DATA`; query uses of derived indexes → `QRY`; locks and concurrency → `CONC` |
| history | `VER` | — |
| query | `QRY` | — |
| sync | `DIST` | Wire format, handshake, and capability negotiation → `COMM`; content conversion → `DATA` |
| security | `SEC` | — |
| scale | `PERF` | Allocators and cache ownership → `MEM`; concurrency model → `CONC` |
| practice | `PRAC` | Configuration → `CFG`; extension points → `EXT`; observability → `OBS`; testing → `TEST`; evolution and deprecation → `EVOL`; interface layering → `API` |

## 6. Maintenance

- **Adding a code:** first add a column with the same name to the cross-project matrix, show at least three projects hitting it, and state its boundary against existing codes. Then add a row in section 3, a row in the matrix, and a boundary rule in section 4.
- **Retiring a code:** do not delete the row; mark it "retired → successor code" in section 3. Numbers already issued do not change.
- **Adding software:** register the software segment in section 2, then number under section 1.
- **Single source of truth:** this page is the only declaration point for topic codes. The `CDX` genes reference it; they do not copy the code table.

*Adapted from the shared topic-code specification, 2026-11-30. Licensed CC BY 4.0 with the rest of this repository's text.*
