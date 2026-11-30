---
id: object-model
type: storage
topic: DATA
genes: [GIT-DATA-001, GIT-DATA-002]
label: "Object Model and Object Database"
description: "Git stores everything as four kinds of immutable objects, where an object ID is the hash of \"type + length + content\"; writes are naturally idempotent, and both history and directories are built from references between objects."
---
A repository must store every file of every version, cheaply decide "are these two pieces of content the same", and make multiple mutually distrusting clones arrive at the same name for the same stretch of history. Git's answer is a content-addressed object database: there are only four kinds of objects — blob, tree, commit, and tag — and each object's ID is the hash computed over "type name + space + decimal length + NUL + content", and an object never changes once written. Directory structure and history are just references between objects; everything mutable is pushed out to [[refs-and-index]].

## The problem it solves

AOSA summarizes the core needs of version control as three things: store content, track changes to content and the history of merges, and distribute content and history to collaborators (V2-006-017). These three place mutually constraining demands on the storage layer. Distribution requires object names to be identical in every clone, or it is impossible to compare "you have it and I don't"; deduplication requires the same content to be stored once; corruption resistance requires a reader to be able to verify by itself that the bytes it received were not changed (V2-006-008).

Traditional delta storage treats "the difference between two versions" as a first-class citizen, and names are often incrementing numbers assigned by a server, so it depends on a center by nature. Git instead treats the complete snapshot as a first-class citizen, with the name computed from the content itself, so name consistency, deduplication, and integrity verification converge into one mechanism (V2-006-059) (V2-006-061). The space problem is left to [[packfile-and-delta]] to solve at another layer.

## Code map

- Object types and in-memory representation: `enum object_type` and `struct object` in `object.h`. Type numbers go straight into the pack format, see [`git@03b4152:object.h#L95-L110`](https://github.com/git/git/blob/03b4152/object.h#L95-L110); an in-memory object has only a parsed flag, a 3-bit type, flag bits, and an OID, see [`git@03b4152:object.h#L156-L164`](https://github.com/git/git/blob/03b4152/object.h#L156-L164).
- Object ID: `struct object_id` allocates space for the longest hash (SHA-256) and carries an algorithm number, see [`git@03b4152:hash.h#L229-L232`](https://github.com/git/git/blob/03b4152/hash.h#L229-L232); the hash algorithm is abstracted into a function table `struct git_hash_algo`, see [`git@03b4152:hash.h#L294-L330`](https://github.com/git/git/blob/03b4152/hash.h#L294-L330).
- Computing an object ID: `format_object_header` produces the `"<type> <size>"` header, and `hash_object_file` feeds the header and content together into the hash, see [`git@03b4152:object-file.c#L102-L111`](https://github.com/git/git/blob/03b4152/object-file.c#L102-L111) and [`git@03b4152:object-file.c#L459-L473`](https://github.com/git/git/blob/03b4152/object-file.c#L459-L473).
- Object database: `struct object_database` holds a chain of `odb_source`; the first is the local store and the rest are alternates, see [`git@03b4152:odb.h#L44-L50`](https://github.com/git/git/blob/03b4152/odb.h#L44-L50). The write entry point `odb_write_object_ext` is at [`git@03b4152:odb.c#L982-L1022`](https://github.com/git/git/blob/03b4152/odb.c#L982-L1022).
- Loose objects: the path uses the first byte of the OID as the directory and the rest as the file name, see [`git@03b4152:object-file.c#L46-L58`](https://github.com/git/git/blob/03b4152/object-file.c#L46-L58); the write flow is at [`git@03b4152:odb/source-loose.c#L771-L831`](https://github.com/git/git/blob/03b4152/odb/source-loose.c#L771-L831).
- Parsing each kind of object: commits in `parse_commit_buffer` in `commit.c`, tree entries in [`git@03b4152:tree-walk.c#L17-L49`](https://github.com/git/git/blob/03b4152/tree-walk.c#L17-L49), tags in [`git@03b4152:tag.c#L151-L175`](https://github.com/git/git/blob/03b4152/tag.c#L151-L175).

## Key design decisions

### 1. The object ID covers the type and length, not just the content

**Approach**: the hash input is `"<type> <size>\0" + content`. The header is built by `format_object_header` with `"%s %"PRIuMAX`, and the return value adds 1, exactly to include the trailing NUL ([`git@03b4152:object-file.c#L102-L111`](https://github.com/git/git/blob/03b4152/object-file.c#L102-L111)). `hash_object_file` feeds the header first, then the content ([`git@03b4152:object-file.c#L459-L473`](https://github.com/git/git/blob/03b4152/object-file.c#L459-L473)). On the read path, `check_object_signature` recomputes with the same function and compares, so a reader can independently verify an object ([`git@03b4152:object-file.c#L113-L124`](https://github.com/git/git/blob/03b4152/object-file.c#L113-L124)).

**Why**: once the type enters the hash, the same bytes as a blob and as a tree get different IDs, and a parser will not read one piece of data as another type. Once the length enters the hash, a streaming reader can get the size first and preallocate a buffer.

**Cost**: the object ID binds the serialization format tightly; any change of field order or whitespace produces a new ID, so the format is effectively frozen. The hash algorithm itself is also written into all history: migrating from SHA-1 to SHA-256 cannot be done in place, and the code can only abstract the algorithm into a `git_hash_algo` function table ([`git@03b4152:hash.h#L294-L330`](https://github.com/git/git/blob/03b4152/hash.h#L294-L330)) and additionally compute a `compat` hash at write time to maintain a two-way mapping ([`git@03b4152:odb.c#L1001-L1018`](https://github.com/git/git/blob/03b4152/odb.c#L1001-L1018)).

### 2. Idempotent writes: if it exists, only "refresh", do not rewrite

**Approach**: `odb_write_object_ext` computes the ID first; if any source already has this object, it only updates its mtime and returns ([`git@03b4152:odb.c#L992-L999`](https://github.com/git/git/blob/03b4152/odb.c#L992-L999)). When writing a loose object, it writes a temporary file first, computes the hash once more along the way during compression, and calls `die` directly if it does not match the expected ID ([`git@03b4152:odb/source-loose.c#L808-L814`](https://github.com/git/git/blob/03b4152/odb/source-loose.c#L808-L814)); finally it uses `link()` to attach the temporary file to the target name, treats `EEXIST` as someone else having written the same content, does a collision check when necessary, and then deletes the temporary file ([`git@03b4152:object-file.c#L392-L457`](https://github.com/git/git/blob/03b4152/object-file.c#L392-L457)).

**Why**: content determines the name, so "a file with the same name already exists" equals "the same content already exists". Concurrent writes of the same object need no lock; the loser just deletes its temporary file. Refreshing mtime is not for correctness but to tell gc: this object was just used, do not treat it as garbage within the grace period ([`git@03b4152:object-file.c#L85-L100`](https://github.com/git/git/blob/03b4152/object-file.c#L85-L100)).

**Cost**: no lock also means no natural boundary for a "write transaction": an object may already be on disk while the ref has not been updated, leaving a temporarily unreachable object to be cleaned up by gc's expiry policy. One file per object crushes the filesystem when there are many objects; Git eases this by splitting into 256 directories by first byte ([`git@03b4152:object-file.c#L46-L58`](https://github.com/git/git/blob/03b4152/object-file.c#L46-L58)), but the fundamental solution is still packing.

### 3. Four object types; all mutability is pushed outside the objects

**Approach**: the only object types are commit=1, tree=2, blob=3, tag=4; 5 is left for extension, and 6 and 7 are the two delta kinds inside a pack; a comment states explicitly that these values are part of the pack format ([`git@03b4152:object.h#L95-L110`](https://github.com/git/git/blob/03b4152/object.h#L95-L110)). The in-memory `struct object` holds only the OID, the 3-bit type, and some flag bits ([`git@03b4152:object.h#L156-L164`](https://github.com/git/git/blob/03b4152/object.h#L156-L164)), and a concrete type (`struct commit`, etc.) embeds it as its first field.

**Why**: objects are immutable, so things that change — branches, HEAD, the staging area — cannot live in objects and can only live outside them in refs and the index (staging area) (see [[refs-and-index]]). This boundary lets objects be copied, cached, packed, and shared across repositories freely without worrying about consistency.

**Cost**: there is no "modify object" operation; changing the message of an old commit means generating new objects for it and all its descendants. The user-level rebase and amend both "create new objects and then move refs" under this constraint.

### 4. Text headers, strict order: the format of commits and tags is the protocol

**Approach**: when generating a commit, it writes `tree`, then zero or more `parent`, then `author`, then `committer` in order ([`git@03b4152:commit.c#L1677-L1698`](https://github.com/git/git/blob/03b4152/commit.c#L1677-L1698)). A source comment specifically reminds that the same tree with a different parent order is a different commit ([`git@03b4152:commit.c#L1692-L1696`](https://github.com/git/git/blob/03b4152/commit.c#L1692-L1696)). When parsing, `parse_commit_buffer` requires the first line to be exactly `tree <hex>\n`, followed by consecutive `parent` lines, and reports `bogus commit object` if not ([`git@03b4152:commit.c#L538-L577`](https://github.com/git/git/blob/03b4152/commit.c#L538-L577)). Tags are the same: `object` first, then `type`, and the annotated object is looked up by type name ([`git@03b4152:tag.c#L151-L175`](https://github.com/git/git/blob/03b4152/tag.c#L151-L175)).

**Why**: the header is human-readable text, so `cat-file -p` makes sense of it when debugging; the fixed order lets a parser skip ahead quickly with fixed-length comparisons, and makes "one commit has only one serialization" possible, so the ID is stable.

**Cost**: extension can only be done by appending new header lines (such as signatures); existing fields cannot be renamed or reordered. Trees made a different trade-off: entries are binary `mode name\0<raw oid>`, and the parser first checks whether the tail can hold a raw hash ([`git@03b4152:tree-walk.c#L17-L49`](https://github.com/git/git/blob/03b4152/tree-walk.c#L17-L49)). It is more compact, but not directly readable.

### 5. The object database is a chain of sources, not one directory

**Approach**: `struct object_database` maintains a source list, with the main directory first and alternates after, and uses a path hash table to prevent the same source from being registered twice ([`git@03b4152:odb.h#L44-L57`](https://github.com/git/git/blob/03b4152/odb.h#L44-L57)). Reads check each source in turn; when not found, they do a "second read" to let each source refresh its cache, and only when still not found and a promisor is configured do they fetch from the remote ([`git@03b4152:odb.c#L559-L596`](https://github.com/git/git/blob/03b4152/odb.c#L559-L596)).

**Why**: content addressing means where an object is stored does not matter, as long as it can be found by ID. So a shared object store (alternates), temporary in-memory objects, and on-demand fetch (partial clone) can all be attached by "adding one more source", transparently to upper-layer code. For details see [[repository-layout]].

**Cost**: lookup cost grows linearly with the number of sources; if any source loses an object, the repositories that reference it break, and they break very quietly, only exposing it when that object is read.

## Reusable conclusions

- **When the key is computed from the content, writes can be made lock-free and idempotent**: write a temporary file first, then land it at the target key with an atomic "create-if-absent" operation (`link`, `O_EXCL`, object storage's `If-None-Match`), treating a conflict as already written. Build caches, artifact repositories, and deduplicating backups all apply.
- **Put the type and length into the hash input**, to avoid the same bytes colliding under different semantics, and to make streaming reads easier.
- **Model the immutable layer and the mutable layer separately**: immutable objects can be copied and cached freely, and the mutable "pointers" are concentrated in a small place with locks.
- **Make storage location a chain of sources**, so that adding a shared store, remote fetch, or in-memory layer later does not change the upper-layer interface.

**When not to copy this**:

- When data must be modified in place, truly deleted (privacy compliance, a key committed by mistake), or retrieved by non-content dimensions, content addressing is awkward. To "delete" a blob in history, you must rewrite every tree and commit that references it and all their descendants, and every clone's IDs change.
- When a large file changes in small ways frequently, the snapshot model stores a new blob every time, and the space cost before packing is large. Binary asset repositories usually move large files out of the object database (this is what Git LFS-style schemes do); such schemes are outside this source tree, and this dossier does not cover them.
- The hash algorithm is frozen together with the history. If a new system uses a content hash as a permanent ID, it must leave an algorithm identifier in the format from the start; Git later paid the price of dual-writing `compat_hash_algo` for this.

**For ledger systems**: immutable, content-named records are well suited to journal entries: anyone can independently verify that "this record is the one from back then". But three things must change: do not use the hash directly as the external record number; set a stable business number separately and use the hash only as a replaceable integrity proof (see [[hash-function-transition]]); do not write fields that may have to be deleted by law in the future into immutable objects, and store only a reference to them in the object (see [[auditability-checklist]]); the "who, when" in a record is only the writer's declaration, and a trustworthy identity and time must be obtained separately (see [[ident-and-time-recording]]).

## Comparison with AOSA

- V2-006-057, V2-006-058: AOSA lists the four object types and their three attributes of "type, size, content". In the source, these three attributes are exactly the hash input of the object ID.
- V2-006-059, V2-006-060, V2-006-061: AOSA says SHA serves both distributed identity and corruption resistance. In the code this corresponds to the second hash check on write and `check_object_signature` on read.
- V2-006-027: AOSA points out that nodes with the same ID necessarily have the same content and can be short-circuited in comparison. merge-ort uses exactly this for trivial three-way merges, see [[dag-and-merge]].
- When AOSA was written there were only 40-hex SHA-1 IDs; v2.56.1 has already abstracted the hash into a replaceable algorithm table, which is an evolution after the book.

## Related chapters

- [[git-inspired-architecture]]: the architecture pattern overview extracted from this chapter; the corresponding pattern chapter is [[pattern-content-addressed-store]].
- [[refs-and-index]]: the mutable layer outside objects.
- [[packfile-and-delta]]: another storage form beyond loose objects.
- [[dag-and-merge]]: how a commit's parent pointers form the history DAG (directed acyclic graph).
- [[repository-layout]]: how alternates, shallow, and partial clone attach to the object database.
- [[hash-function-transition]]: how the hash algorithm used for object names migrates from SHA-1 to SHA-256.
- [[submodules-composition]]: entries in a tree object that point to another repository's commit.
- [[tags-as-release-records]]: the design and rules of the fourth object type (tag) as a release record.
