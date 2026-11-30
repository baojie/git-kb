---
id: content-filters-streaming
type: sync
topic: DATA
genes: [GIT-DATA-006]
label: "Stored representation and working representation: conversion pipelines, long-running filter processes, and streaming large files"
description: "The object database stores a \"canonical representation\" and the working tree holds a \"local representation\"; Git connects the two with a symmetric conversion pipeline: on the way in it applies filters, encoding, line endings, and ident in that order, and on the way out it runs them back in reverse; an external filter can be one process per invocation, or a process protocol that stays resident after a handshake, can answer late, and has three levels of error semantics; content that can be converted as a stream never enters memory, and files over 512 MiB are streamed into the object database and skipped for delta when packing."
---
The object ID is determined by content (see [[object-model]]), so the same file must have only one representation in the object database; otherwise a Windows user and a Linux user who check out, edit, and commit the same file would produce completely different objects because of different line endings. The working tree's needs are exactly the opposite: Windows wants CRLF, some projects want UTF-16, some teams want `$Id$` expanded on checkout, and some want large files replaced by pointers with the real content stored elsewhere. Git's answer is to distinguish the two explicitly: **the object database holds the canonical representation, the working tree holds the local representation, and between them runs a configurable, symmetric conversion pipeline**. This idea applies to any system where "the storage format differs from the usage format": a ledger's canonical encoding and display format, a data lake's columnar storage and query results, a configuration's canonical form and per-environment rendering.

## The problem it solves

- The same logical content has different byte representations on different platforms (line endings, encoding), yet content addressing requires a unique stored representation.
- A project needs custom conversions (encryption, externalizing large files, format normalization), and the conversion program is supplied by a third party and may be slow, may fail, or may want to process asynchronously.
- Starting an external process per file for conversion is enormously expensive in a checkout of tens of thousands of files.
- A file of several GB cannot be read entirely into memory, then converted, then hashed, then delta-compressed.

## Code map

- Inbound pipeline: `convert_to_git` applies, in order, the clean filter, conversion of the working-tree encoding back to UTF-8, CRLF to LF, and ident contraction ([`git@03b4152:convert.c#L1431-L1463`](https://github.com/git/git/blob/03b4152/convert.c#L1431-L1463)).
- Outbound pipeline: `convert_to_working_tree_ca_internal` applies, in reverse order, ident expansion, LF to CRLF, encoding conversion, and the smudge filter ([`git@03b4152:convert.c#L1482-L1521`](https://github.com/git/git/blob/03b4152/convert.c#L1482-L1521)).
- Filter dispatch: if a one-shot `clean`/`smudge` command is configured, one process is started per file; if `process` is configured, the long-running process is used ([`git@03b4152:convert.c#L996-L1022`](https://github.com/git/git/blob/03b4152/convert.c#L996-L1022)); a `required` filter that fails aborts immediately ([`git@03b4152:convert.c#L1440-L1442`](https://github.com/git/git/blob/03b4152/convert.c#L1440-L1442), [`git@03b4152:convert.c#L1515-L1518`](https://github.com/git/git/blob/03b4152/convert.c#L1515-L1518)).
- Long-running process protocol: the handshake exchanges the protocol name, version, and capabilities, the capabilities being `clean`, `smudge`, and `delay` ([`git@03b4152:convert.c#L745-L770`](https://github.com/git/git/blob/03b4152/convert.c#L745-L770), [`git@03b4152:sub-process.c#L209-L228`](https://github.com/git/git/blob/03b4152/sub-process.c#L209-L228)); three levels of error semantics ([`git@03b4152:convert.c#L772-L794`](https://github.com/git/git/blob/03b4152/convert.c#L772-L794)); delayed response: Git sends `can-delay=1`, the filter may answer `delayed`, and the blobs are later retrieved with `list_available_blobs` ([`git@03b4152:convert.c#L876-L910`](https://github.com/git/git/blob/03b4152/convert.c#L876-L910), [`git@03b4152:entry.c#L175-L190`](https://github.com/git/git/blob/03b4152/entry.c#L175-L190)).
- Streaming conversion: only attribute combinations that can be streamed return a stream filter; otherwise the content must be read in full ([`git@03b4152:convert.c#L1976-L1999`](https://github.com/git/git/blob/03b4152/convert.c#L1976-L1999)).
- Large files: `core.bigFileThreshold` defaults to 512 MiB ([`git@03b4152:repo-settings.c#L167-L173`](https://github.com/git/git/blob/03b4152/repo-settings.c#L167-L173)); a file above the threshold that needs no conversion is streamed into the object database ([`git@03b4152:object-file.c#L948-L975`](https://github.com/git/git/blob/03b4152/object-file.c#L948-L975)); when packing, an object above the threshold is not considered for delta ([`git@03b4152:builtin/pack-objects.c#L2622-L2632`](https://github.com/git/git/blob/03b4152/builtin/pack-objects.c#L2622-L2632)).

## Key design decisions

### 1. A symmetric conversion pipeline, with the steps in reverse order of each other

**Approach**: The inbound order is: external clean filter → working-tree encoding (such as UTF-16) to UTF-8 → CRLF to LF → `$Id$` contraction ([`git@03b4152:convert.c#L1431-L1463`](https://github.com/git/git/blob/03b4152/convert.c#L1431-L1463)). The outbound order is exactly the reverse: `$Id$` expansion → LF to CRLF → UTF-8 back to the working-tree encoding → external smudge filter ([`git@03b4152:convert.c#L1482-L1521`](https://github.com/git/git/blob/03b4152/convert.c#L1482-L1521)). Each step rewrites the buffer only when needed and passes the result to the next step.

**Why**: Each conversion step is a pair of inverse operations, and only when composed in reverse order does the whole pipeline satisfy "check out and then check in yields the same object". The external filter sits at the end closest to the working tree, meaning it sees and produces "the file as the user sees it", while Git's internal line-ending and encoding normalization happens after it (inbound) or before it (outbound). A source comment also points out a detail: in the "normalize only" case, the CRLF conversion can be skipped, but it cannot be skipped when a smudge or long-running filter exists, because the filter may expect to see CRLF (same piece of code).

**Cost**: The pipeline's correctness depends on each step really being invertible; an external filter written by a user that does not satisfy "clean(smudge(x)) = x" produces the phenomenon "nothing was changed after checkout, yet `status` shows modified".

### 2. External filters: one process per invocation, or a resident process after a handshake

**Approach**: When `filter.<name>.clean`/`smudge` is configured, one process is started per file and content is passed through standard input and output; when `filter.<name>.process` is configured, a long-running process is started instead and every subsequent file is handled through it ([`git@03b4152:convert.c#L996-L1022`](https://github.com/git/git/blob/03b4152/convert.c#L996-L1022)). The long-running process first performs a handshake: it exchanges the protocol name `git-filter` and the version, then negotiates the capabilities `clean`, `smudge`, and `delay`, using only those both sides support ([`git@03b4152:convert.c#L745-L770`](https://github.com/git/git/blob/03b4152/convert.c#L745-L770), [`git@03b4152:sub-process.c#L209-L228`](https://github.com/git/git/blob/03b4152/sub-process.c#L209-L228)). After that, each file is one pkt-line request and response (for the framing, see [[transport-protocol]]).

**Why**: The one-process-per-invocation interface is the simplest, and any script can implement it; but tens of thousands of files mean tens of thousands of process starts. A long-running process amortizes the startup cost into one, and the handshake with capability negotiation lets the filter and Git upgrade independently, the same design as capability negotiation in the wire protocol (see [[pattern-format-as-contract]]).

**Cost**: The long-running process protocol is much more complex than one process per invocation, and third-party implementations get it wrong easily; the process's state (for example its own cache) is opaque to Git.

### 3. Three levels of error semantics, and a "required" switch

**Approach**: A long-running filter can answer three kinds of failure for a single file: `error` means something went wrong with this file and only this file is affected; `abort` means a permanent problem, and Git stops using this capability for any file for the rest of the process's life; any other protocol-level error means the filter itself is broken, so Git stops the process and restarts it the next time it is needed ([`git@03b4152:convert.c#L772-L794`](https://github.com/git/git/blob/03b4152/convert.c#L772-L794)). Whether a filter is "required" is decided by configuration: a `required` filter aborts on failure, otherwise the content passes through unchanged ([`git@03b4152:convert.c#L1440-L1442`](https://github.com/git/git/blob/03b4152/convert.c#L1440-L1442), [`git@03b4152:convert.c#L1515-L1518`](https://github.com/git/git/blob/03b4152/convert.c#L1515-L1518)).

**Why**: Different failures need different recovery actions: retrying a file-level failure is pointless, a capability-level failure should trip the breaker, and a process-level failure should restart. Distinguishing these three clearly keeps a long-running batch checkout from failing entirely because of one file, and from sending repeated requests to a filter that is already broken. The `required` switch solves a different problem: for filters such as encryption, "pass through unchanged on failure" would write plaintext into the object database, so failure must be a hard error.

**Cost**: When a non-required filter fails, the content passes through silently unchanged, and the user may never realize the conversion did not happen.

### 4. A filter can respond late, and checkout need not wait for it

**Approach**: If the filter declares the `delay` capability and the current checkout allows delay, Git attaches `can-delay=1` to the request; the filter may answer `delayed`, meaning "I will give it later", and Git records the file and continues with the others ([`git@03b4152:convert.c#L876-L910`](https://github.com/git/git/blob/03b4152/convert.c#L876-L910)). After all files have been submitted, `finish_delayed_checkout` asks with the `list_available_blobs` command which ones are ready, retrieves them one by one, and writes them to the working tree ([`git@03b4152:entry.c#L175-L190`](https://github.com/git/git/blob/03b4152/entry.c#L175-L190), [`git@03b4152:convert.c#L956-L956`](https://github.com/git/git/blob/03b4152/convert.c#L956-L956)).

**Why**: The typical case is a large-file externalization scheme: smudge needs to download the real content from the network. If every file waited synchronously for a download, checkout time would be the sum of all download times; with delay allowed, the filter can download in batches and in parallel while Git writes other files.

**Cost**: Checkout becomes two-phase, and the meaning of "checkout complete" becomes more complicated; the delay queue is incompatible with parallel checkout, so files that use a long-running filter do not take part in parallel checkout (see [[parallelism-model]]).

### 5. What can be streamed does not enter memory, and large files bypass delta

**Approach**: `get_stream_filter_ca` returns a stream filter only when the attribute combination can be streamed (only ident and line-ending conversion, no external filter), and returns null otherwise, so the caller must read the content in full; the comment says outright that configuring line endings, a filter, or ident for a large binary file is "insane" ([`git@03b4152:convert.c#L1976-L1999`](https://github.com/git/git/blob/03b4152/convert.c#L1976-L1999)). `core.bigFileThreshold` defaults to 512 MiB ([`git@03b4152:repo-settings.c#L167-L173`](https://github.com/git/git/blob/03b4152/repo-settings.c#L167-L173)): a file above the threshold that needs no conversion is streamed directly into the object database on the way in instead of being read into memory ([`git@03b4152:object-file.c#L948-L975`](https://github.com/git/git/blob/03b4152/object-file.c#L948-L975)); when packing, an object above the threshold is marked as not considered for delta ([`git@03b4152:builtin/pack-objects.c#L2622-L2632`](https://github.com/git/git/blob/03b4152/builtin/pack-objects.c#L2622-L2632)).

**Why**: Memory use must be decoupled from file size; otherwise one large file can crash Git. Delta searching on large files is both memory-hungry and usually futile (large files are mostly compressed binaries), so skipping it outright is the best value for the cost. Making "can be streamed" an explicit classification lets the caller choose the right path from the start.

**Cost**: Files above the threshold get no delta compression, so the repository grows; the threshold is a single global number that cannot be tuned per file type (it can be combined with the `-delta` attribute, see [[packfile-and-delta]]).

## Reusable conclusions

- **Distinguish the canonical representation from the local representation**: the storage layer recognizes only one canonical encoding, and the various representations at the user layer enter and leave through a configurable conversion pipeline.
- **Design the conversion pipeline in pairs and compose it in reverse order**, and test the round-trip property "check out then check in yields the same object".
- **Give external converters two interface tiers**: one process per invocation (simple) and a resident process after a handshake (efficient), with the resident protocol carrying version and capability negotiation.
- **Grade errors**: three levels of recovery, a single-item failure, a capability breaker, and a process restart; a conversion that is security-relevant must be settable as "required", aborting on failure.
- **Allow slow converters to respond late**, so the main flow can make progress in batches.
- **Decouple memory from data size**: explicitly distinguish streamable from non-streamable; very large objects skip expensive optimizations (such as delta).

**When not to copy this**:

- When the canonical representation is hard to define (for example, the same data has several equally reasonable, semantically equivalent spellings and the system must preserve the original), forcing normalization loses information; such systems should store the original and normalize only when comparing.
- When a conversion is irreversible (lossy compression, one-way hashing, redaction), it cannot go into a pipeline that demands "check out then check in yields the same object", and should be handled as a separate derived artifact.
- If a conversion is security-critical (encryption), do not rely on the default behavior "non-required, pass through on failure".

## Comparison with AOSA

- V2-006-019, V2-006-020: AOSA explains that Git stores content snapshots represented as a DAG. This chapter adds: the snapshot stores the "normalized" content, so the bytes seen in the working tree may differ from those in the object database.
- V2-006-048, V2-006-050: AOSA describes the flow among the working tree, the index (staging area), and the repository. The conversion pipeline happens exactly at the step between the working tree and the index (staging area).
- The long-running filter process protocol, delayed checkout, and working-tree encoding did not exist when AOSA was written.

## Related chapters

- [[git-inspired-architecture]]: the conversion pipeline sits between the working tree and the L0 content layer; the corresponding pattern chapter is [[pattern-content-addressed-store]] (canonical serialization).
- [[object-model]]: why the stored representation must be unique.
- [[parallelism-model]]: why files with filters do not take part in parallel checkout.
- [[packfile-and-delta]]: the `-delta` attribute and large objects skipping delta.
- [[index-and-worktree]]: the checkout flow and the finish of delayed checkout.
- [[transport-protocol]]: the pkt-line framing reused by the long-running process.
