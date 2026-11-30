---
id: pattern-content-addressed-store
type: pattern
topic: ARCH
genes: [GIT-DATA-001]
label: "Pattern: Content-Addressed Immutable Storage"
description: "Define a record's identity as the hash of \"type + length + canonical content\", make writes lock-free and idempotent, and let anyone verify on read; for this to hold, serialization must be unique, the hash algorithm must be replaceable, and storage location must be decoupled from identity."
---
This is the L0 layer of [[git-inspired-architecture]]. In one sentence: **the name is computed from the content, and the content never changes once written**. Deduplication, integrity verification, cross-replica comparison, and lock-free concurrent writes — four things that usually have to be designed separately — become the same thing under this convention. Git's object database is the most complete industrial sample of this pattern (see [[object-model]]), but the pattern itself is unrelated to version control: artifact repositories, build caches, backup deduplication, and the entry layer of an audit ledger can all use it directly.

## The problem it solves

- **Who assigns the ID?** A centralized auto-increment ID needs an online assigner, and conflicts arise offline and across replicas.
- **How do you know the data you received was not changed?** Trusting the server is not enough; ideally the data proves itself.
- **How many copies of the same content are stored?** Without content-level deduplication, the space cost of snapshot-style history is unacceptable.
- **How do two replicas compare?** Byte-by-byte comparison is too expensive; a cheap "fingerprint" is needed.

## Code map: how Git does it

| Design point | Git's implementation |
|---|---|
| Identity formula | Hash of `"<type> <size>\0" + content` ([`git@03b4152:object-file.c#L102-L111`](https://github.com/git/git/blob/03b4152/object-file.c#L102-L111), [`git@03b4152:object-file.c#L459-L473`](https://github.com/git/git/blob/03b4152/object-file.c#L459-L473)) |
| Verify on read | Recompute and compare ([`git@03b4152:object-file.c#L113-L124`](https://github.com/git/git/blob/03b4152/object-file.c#L113-L124)) |
| Idempotent writes | If it exists, only refresh mtime ([`git@03b4152:odb.c#L992-L999`](https://github.com/git/git/blob/03b4152/odb.c#L992-L999)) |
| Atomic landing on disk | Temporary file → `link()`, `EEXIST` counts as success ([`git@03b4152:object-file.c#L392-L457`](https://github.com/git/git/blob/03b4152/object-file.c#L392-L457)) |
| Self-check on write | Recompute the hash during compression and abort on mismatch ([`git@03b4152:odb/source-loose.c#L808-L814`](https://github.com/git/git/blob/03b4152/odb/source-loose.c#L808-L814)) |
| Canonicalization constraints | fsck reports a tree with unsorted or duplicate entries ([`git@03b4152:fsck.c#L797-L804`](https://github.com/git/git/blob/03b4152/fsck.c#L797-L804)); commit header order is fixed ([`git@03b4152:commit.c#L1677-L1698`](https://github.com/git/git/blob/03b4152/commit.c#L1677-L1698)) |
| Algorithm replaceable | The OID carries an algorithm number ([`git@03b4152:hash.h#L229-L232`](https://github.com/git/git/blob/03b4152/hash.h#L229-L232)); the algorithm is a function table ([`git@03b4152:hash.h#L294-L330`](https://github.com/git/git/blob/03b4152/hash.h#L294-L330)) |
| Location decoupled from identity | The object store is a chain of sources: the local store, alternates, the in-memory layer ([`git@03b4152:odb.h#L44-L57`](https://github.com/git/git/blob/03b4152/odb.h#L44-L57)) |

## Key design decisions

### 1. The hash input must include "type" and "length"

If you hash only the content, the same bytes as two different record types collide, and a parser may read one as the other. Putting the type into the hash input makes the type part of the identity; the length lets a reader know how much to read and preallocate a buffer while streaming.

### 2. Serialization must be unique, or "content addressing" is a misnomer

One logical piece of content may have only one byte representation. Git's commit header order is fixed, and a source comment explicitly notes that a different parent order is a different commit ([`git@03b4152:commit.c#L1692-L1696`](https://github.com/git/git/blob/03b4152/commit.c#L1692-L1696)); tree entries must be sorted by name and must not be duplicated, or fsck reports an error ([`git@03b4152:fsck.c#L797-L804`](https://github.com/git/git/blob/03b4152/fsck.c#L797-L804)). When designing your own format, JSON key order, floating-point representation, Unicode normalization, time zones, and whitespace are common traps; you must have an explicit canonicalization function, and a validator that rejects non-canonical encodings when reading external data.

### 3. Make writes an atomic "create-if-absent" operation

Because the same name means the same content, concurrent writers need no lock: they all try to create the same target name, and whoever succeeds first is fine; a later arrival treats "already exists" as success ([`git@03b4152:object-file.c#L392-L457`](https://github.com/git/git/blob/03b4152/object-file.c#L392-L457)). An existing object only gets its timestamp refreshed ([`git@03b4152:odb.c#L992-L999`](https://github.com/git/git/blob/03b4152/odb.c#L992-L999)); the timestamp is not for correctness but to tell garbage collection "it was just used" (working together with the gc grace period in [[pattern-derived-indexes]]).

### 4. The hash algorithm must be replaceable from day one

Git's early formats had no algorithm identifier, so migrating to SHA-256 required adding an algorithm function table ([`git@03b4152:hash.h#L294-L330`](https://github.com/git/git/blob/03b4152/hash.h#L294-L330)), adding an algorithm number to the OID structure ([`git@03b4152:hash.h#L229-L232`](https://github.com/git/git/blob/03b4152/hash.h#L229-L232)), and computing a compat hash at write time while maintaining a mapping ([`git@03b4152:odb.c#L1001-L1018`](https://github.com/git/git/blob/03b4152/odb.c#L1001-L1018)). A new system should carry an algorithm prefix in the ID's external representation (of the form `sha256:abcd…`) and ensure the code has no hard-coded assumption that "a hash is always 20 bytes".

### 5. Decouple identity from location

An object ID says nothing about where the object is stored; it only has to be findable by ID. So the local store, a shared store (alternates), an in-memory temporary layer, and remote on-demand fetch can all hang on the same lookup chain ([`git@03b4152:odb.h#L44-L57`](https://github.com/git/git/blob/03b4152/odb.h#L44-L57), [`git@03b4152:odb.c#L559-L596`](https://github.com/git/git/blob/03b4152/odb.c#L559-L596)). When designing, make "look up by ID" an interface; the backend can be a filesystem, object storage, a database, or a remote service.

## Implementation recipe

Below is a language-independent minimal write flow (pseudocode, not Git source):

```
put(type, value):
    body   = canonical_encode(value)              # unique encoding
    header = f"{type} {len(body)}\0"
    oid    = ALGO.name + ":" + ALGO.hash(header + body)
    if store.exists(oid):
        store.touch(oid)                          # refresh the timestamp for gc
        return oid
    tmp = store.write_temp(compress(header + body))
    assert ALGO.hash(decompress(tmp)) == oid      # self-check on write
    store.create_exclusive(tmp, path_of(oid))     # existing counts as success
    return oid

get(oid):
    raw = decompress(store.read(path_of(oid)))
    if ALGO_OF(oid).hash(raw) != digest_of(oid): raise Corrupt(oid)
    return parse(raw)
```

**Storage layout advice**: bucket by ID prefix (Git uses the first byte to divide into 256 directories, see [`git@03b4152:object-file.c#L46-L58`](https://github.com/git/git/blob/03b4152/object-file.c#L46-L58)) to avoid too many files in one directory; once there are many entries, use a packed format (see packing and indexes in [[pattern-derived-indexes]]).

## Tests and checks you must write

Good engineering practice is to write invariants as executable checks rather than in documentation:

1. **Determinism test**: the same logical value, built through different construction paths (different key orders, different insertion orders), must yield the same ID.
2. **Canonicalization-rejection test**: hand-construct non-canonical encodings (unsorted, duplicate keys); the validator must reject them. Git's fsck is this validator, and it can be turned on when receiving external data ([`git@03b4152:builtin/receive-pack.c#L178-L181`](https://github.com/git/git/blob/03b4152/builtin/receive-pack.c#L178-L181)).
3. **Corruption-detection test**: flip any single byte in storage; reading must raise an error rather than return wrong data.
4. **Concurrent-write test**: several processes write the same value at once; only one copy results, and all calls return success.
5. **Algorithm-switch test**: run the whole test suite switched to a second hash algorithm in the test environment, to expose hard-coded length assumptions.

## Reusable conclusions

- Suitable for: artifact repositories and build caches (the key is the hash of the input), backup deduplication, the entry layer of an audit ledger, and multi-replica systems that must generate IDs offline.
- type + length + canonical content → hash is the minimal reliable formula.
- Write path: self-check, atomic creation, existing-means-success — all three are indispensable.

**When not to copy this**:

- When content must be modified in place or truly deleted (private data, a key committed by mistake): content addressing means every upper-layer record that references it must be rewritten, and every replica's ID changes. Put sensitive content in external storage that can be deleted and crypto-shredded, and store only a non-sensitive reference in the content-addressed layer.
- When records naturally have a business primary key and there is only one writer, the canonicalization cost of a content hash is not worth it.
- When content is very small but has many query dimensions (search by time, by user), a hash ID is of no help to queries, and another index must be built, so the benefit is limited.

## Comparison with AOSA

- V2-006-057, V2-006-059, V2-006-060, V2-006-061: AOSA introduces the four object types and SHA's three properties (same content, same ID; different content, different ID; verifiable). This chapter generalizes it into a domain-independent storage pattern and adds the two preconditions AOSA does not develop: canonical serialization and a replaceable algorithm.

## Related chapters

- [[git-inspired-architecture]]: where this pattern sits in the six-layer architecture.
- [[object-model]]: the concrete implementation in Git.
- [[pattern-immutable-core-mutable-pointers]]: the mutable pointers above the immutable layer.
- [[pattern-derived-indexes]]: packing, indexes, and gc.
- [[pattern-format-as-contract]]: the evolution of format versions and algorithm identifiers.
- [[hash-function-transition]]: migration design for when the hash algorithm must be changed.
- [[design-question-index]]: choose a reading path by the type of system you are designing.

## See also in other codebases

- [LLVM: Pattern: The Program Is a Typed Graph Under a Verifier](https://llvm.memify.wiki/#/wiki/pattern-typed-graph-as-contract) — LLVM makes a program self-checking through a typed def-use graph plus a verifier, a different route to the integrity that content hashes give Git's records.

