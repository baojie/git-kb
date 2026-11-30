---
id: remote-helpers
type: sync
topic: EXT
genes: [GIT-COMM-001]
label: "remote helper: plug in any remote through a process protocol"
description: "A remote Git does not know (another version-control system, some cloud storage, a custom protocol) is plugged in through an external program git-remote-<name>: a URL written as \"name::address\" or an unknown protocol name is dispatched to it; the two sides first shake hands with capabilities, where a leading * means \"you must understand this or abort\"; capabilities fall into families for native object transfer (fetch/push), exchanging history as a fast-import stream (import/export), and tunneling the native protocol (connect); imported refs are first mapped into the helper's own private namespace; Git's own http(s) transport is also a remote helper."
---
[[fast-import-interop]] handles one-time migration. Many situations need **continuous two-way bridging**: a team works in Git but the authoritative repository is in another version-control system; objects must be stored in some object storage; a company has its own authentication gateway. Git cannot build all of this in. Its answer is the remote helper: **a protocol with a process as its boundary and capability negotiation as its opening**, where anyone who writes a program named `git-remote-<name>` lets Git fetch and push through it. Notably, Git's own http, https, and ftp transports are implemented this way, which means Git itself uses this extension point as a main path, not as a marginal interface.

## The problem it solves

- The remote may not be Git at all: its history model, identifiers, and capabilities differ, and Git cannot assume it speaks Git's wire protocol.
- Different remotes can do very different things: some can only be read, some can accept a native pack, and some can only exchange a "list of changes".
- A newer helper may depend on capabilities that only a newer Git has, and an older Git must fail safely when it meets it.
- Refs imported from an external system must not directly overwrite local remote-tracking branches; otherwise one failed import would mess up the state the user sees.

## Code map

- Dispatch: when the URL looks like `name::address`, "name" is taken as the helper; otherwise file, git, ssh, and local bundle are handled built in, and every other unknown protocol goes to an external helper ([`git@03b4152:transport.c#L1247-L1291`](https://github.com/git/git/blob/03b4152/transport.c#L1247-L1291)).
- Startup and handshake: the child process is started as `git remote-<name> <remote-name> <URL>` with `GIT_DIR` passed in; `capabilities` is sent, and capabilities are read line by line until a blank line; a leading `*` means the capability must be understood, and an unknown one aborts with a hint that a newer Git may be needed, while unknown capabilities without a star are ignored ([`git@03b4152:transport-helper.c#L129-L244`](https://github.com/git/git/blob/03b4152/transport-helper.c#L129-L244)).
- Capability families: `fetch`/`push` (in units of Git objects and packs), `import`/`export`/`bidi-import` (in units of fast-import streams), `connect`/`stateless-connect` (tunneling the native Git protocol), `refspec`, `option`, `check-connectivity`, `signed-tags`, `object-format`, and others ([`git@03b4152:transport-helper.c#L200-L234`](https://github.com/git/git/blob/03b4152/transport-helper.c#L200-L234)); the protocol documentation states the rules for the `capabilities` command and the star ([`git@03b4152:Documentation/gitremote-helpers.adoc#L254-L261`](https://github.com/git/git/blob/03b4152/Documentation/gitremote-helpers.adoc#L254-L261)).
- Importing with fast-import: `fetch_with_import` starts fast-import, sends `import <ref>` to the helper one by one, and feeds the stream the helper outputs directly into fast-import ([`git@03b4152:transport-helper.c#L508-L578`](https://github.com/git/git/blob/03b4152/transport-helper.c#L508-L578)).
- Private namespace: the helper declares mapping rules through the `refspec` capability, and import results are first written into its own private refs, from which Git reads and decides how to update remote-tracking branches ([`git@03b4152:transport-helper.c#L508-L578`](https://github.com/git/git/blob/03b4152/transport-helper.c#L508-L578)); it warns when import/export is declared without a refspec ([`git@03b4152:transport-helper.c#L236-L238`](https://github.com/git/git/blob/03b4152/transport-helper.c#L236-L238)).
- Design notes: a helper is a separate process, and adding a helper does not require relinking Git; the http/https/ftp/ftps that ship with Git are a set of remote helpers implementing fetch, option, and push ([`git@03b4152:Documentation/gitremote-helpers.adoc#L1-L35`](https://github.com/git/git/blob/03b4152/Documentation/gitremote-helpers.adoc#L1-L35)).

## Key design decisions

### 1. Dispatch to an external program through URL syntax

**Approach**: When parsing a remote address, if `::` immediately follows the protocol-name characters, the part before it is taken as the helper name (for example `hg::https://...` goes to `git-remote-hg`); otherwise Git first recognizes built-in local paths, `file://`, `git://`, `ssh://`, and local bundle files, and every remaining unknown protocol name goes to an external helper ([`git@03b4152:transport.c#L1247-L1291`](https://github.com/git/git/blob/03b4152/transport.c#L1247-L1291)). The helper is started as `git remote-<name> <remote-name> <URL>`, with the current repository's `GIT_DIR` in the environment ([`git@03b4152:transport-helper.c#L129-L161`](https://github.com/git/git/blob/03b4152/transport-helper.c#L129-L161)).

**Why**: A new remote type needs only one installed program named by convention, and the user can use it by writing a prefix in the URL, with no registry to configure and no change to Git. This is the same kind of name-based extension as "if `git foo` cannot find a built-in command, it executes `git-foo`" in [[plumbing-porcelain]].

**Cost**: Any unknown protocol name causes an attempt to execute an external program, which is exactly why a protocol allowlist is needed in [[path-and-input-security]]: repository content (for example a submodule URL) must not be able to trigger an arbitrary helper this way.

### 2. Capability negotiation with a "must understand" marker

**Approach**: Git sends `capabilities` to the helper, and the helper answers line by line with the capabilities it supports, ending with a blank line. A leading `*` means "the Git using me must understand this item"; when Git meets an unknown starred capability it aborts and hints that a newer Git may be needed; an unknown capability without a star is simply ignored ([`git@03b4152:transport-helper.c#L178-L234`](https://github.com/git/git/blob/03b4152/transport-helper.c#L178-L234), [`git@03b4152:Documentation/gitremote-helpers.adoc#L254-L261`](https://github.com/git/git/blob/03b4152/Documentation/gitremote-helpers.adoc#L254-L261)).

**Why**: This combines "capability advertisement and selection" in the wire protocol (see [[transport-protocol]]) with the "must understand" bits in the index (staging area) extensions (see [[index-and-worktree]]): most new capabilities are optional enhancements, and older versions that ignore them still work correctly; a few capabilities change the semantics of the interaction (for example the object format), and an older version that ignores one would go wrong, so the helper explicitly marks it as mandatory. The side that declares a capability decides "whether it can be safely degraded", because only it knows whether the capability can be ignored.

**Cost**: The helper author must judge whether each capability is "mandatory"; a wrong judgment either needlessly rejects old versions or lets old versions run under the wrong semantics.

### 3. Three capability families for different shapes of remote

**Approach**: Capabilities fall into several families ([`git@03b4152:transport-helper.c#L200-L234`](https://github.com/git/git/blob/03b4152/transport-helper.c#L200-L234)). `fetch`/`push` work in units of Git objects, suiting a remote that itself stores Git objects (such as the http transport). `import`/`export` work in units of fast-import streams: on fetch, Git starts fast-import, sends `import <ref>` to the helper, and the helper translates the external system's history into a stream and outputs it, fed directly into fast-import ([`git@03b4152:transport-helper.c#L508-L578`](https://github.com/git/git/blob/03b4152/transport-helper.c#L508-L578)). `connect`/`stateless-connect` let the helper do nothing but establish a connection, after which the native Git protocol runs directly over it. There are also `option` (passing options such as redundancy and depth), `check-connectivity`, `signed-tags`, `object-format`, and others.

**Why**: The shape of the remote determines the most natural interface: cloud storage that stores Git objects only needs to move bytes; another version-control system has no Git objects at all and can only exchange "history"; a special network channel only needs to get a connection through. With capability families rather than a single interface, each helper implements only the family it is good at. import/export directly reuse the fast-import stream format (see [[fast-import-interop]]), so a helper bridging an external system does not have to understand the Git object format.

**Cost**: Git has to maintain a separate calling path for each family; the more capability combinations, the larger the test matrix.

### 4. Imported refs land first in the helper's private namespace

**Approach**: The helper can use the `refspec` capability to declare mapping rules that map the remote's refs under a prefix reserved for the helper (the helper itself decides the prefix). When import is done, Git reads the values of the private refs according to the mapping, then decides according to the user's configuration how to update remote-tracking branches, write FETCH_HEAD, and judge fast-forwards ([`git@03b4152:transport-helper.c#L508-L578`](https://github.com/git/git/blob/03b4152/transport-helper.c#L508-L578)). When the helper declares import/export but does not provide a refspec, Git issues a warning ([`git@03b4152:transport-helper.c#L236-L238`](https://github.com/git/git/blob/03b4152/transport-helper.c#L236-L238)).

**Why**: An import from an external system may fail halfway, or may produce a result different from what the user expects. Writing first into a namespace that belongs only to the helper separates "the helper's workspace" from "the remote-tracking branches the user sees": updates to the latter are still handled uniformly by Git and obey the same rules as an ordinary fetch (for example whether non-fast-forwards are allowed). This is the same idea as the quarantine area for pushes in [[transport-protocol]]: data from outside enters quarantine first, and the main system then publishes it by its own rules.

**Cost**: There is an extra layer of refs, and the user may be confused by the extra refs under the helper-specific prefix; if the helper does not declare a refspec, it loses this layer of isolation.

### 5. Use its own extension point for itself

**Approach**: The documentation states that the `git-remote-http`, `git-remote-https`, `git-remote-ftp`, and `git-remote-ftps` shipped with Git are remote helpers implementing the three capabilities fetch, option, and push; a helper runs as a separate process, and adding a helper requires neither relinking Git nor linking against Git's implementation ([`git@03b4152:Documentation/gitremote-helpers.adoc#L1-L35`](https://github.com/git/git/blob/03b4152/Documentation/gitremote-helpers.adoc#L1-L35)).

**Why**: An extension interface used only by third parties tends to decay from lack of real traffic; by making the most commonly used http(s) transport itself a remote helper, the interface stays on the main path, and any defect is found by the largest user base. Process isolation also brings dependency isolation: the network library the http transport depends on does not have to be linked into the main program.

**Cost**: Every http(s) fetch and push pays an extra layer of process and protocol conversion.

## Reusable conclusions

- **Dispatch unknown targets to external programs by naming convention**; adding a target type needs only an installed program.
- **Open a process protocol with capability negotiation**, and let the declaring side mark the capabilities that "must be understood": optional capabilities are ignored by old versions, mandatory ones are rejected.
- **Provide several interface families according to the shape of the remote** (move objects, exchange a history stream, tunnel the native protocol), reusing an existing stream format.
- **Write import results from an external system first into the extension's own private namespace**, and let the main system publish them to users under uniform rules.
- **Run mainline features through the extension point too**, so the extension interface always sits under real traffic.

**When not to copy this**:

- With only one or two kinds of remote and no intention of allowing third-party extensions, the complexity and overhead of a process protocol are unnecessary, and a direct built-in implementation is simpler.
- In scenarios sensitive to per-request latency (frequent small synchronizations), the cost of starting an external process and negotiating capabilities line by line each time may be too high; a resident helper process or an in-process plugin is needed.
- When the external system's semantics differ greatly from this system's and cannot be mapped losslessly, "continuous two-way bridging" easily produces inconsistency; consider one-way synchronization only, or a one-time migration.

**For ledger systems**: When connecting to external systems (bank statements, exports from upstream systems, another set of books), it is worth copying "the main program speaks only one internal protocol, and all external differences are confined to a separate bridge process": if the bridge process crashes or is compromised, it does not directly endanger the ledger process. Data fetched by the bridge should first land in a private namespace and enter the official records only after the same validation as other booking paths (see [[path-and-input-security]]); the external system's original identifiers must be stored with the records for later item-by-item reconciliation (see [[fast-import-interop]]).

## Comparison with AOSA

- V2-006-043: AOSA mentions that Git can communicate with other kinds of version-control repositories. The remote helper is the general mechanism for this communication: an external system is plugged in through a program named by convention.
- V2-006-079, V2-006-080: AOSA describes experimental implementations backed by other stores. The remote helper is another path: it does not change the local object database and bridges only at the transport layer.

## Related chapters

- [[git-inspired-architecture]]: the remote helper is an extension point of the L4 synchronization layer; the corresponding pattern chapters are [[pattern-set-reconciliation-sync]] and [[pattern-format-as-contract]].
- [[fast-import-interop]]: the stream format used by import/export.
- [[transport-protocol]]: the native protocol, capability negotiation, and the push quarantine area.
- [[path-and-input-security]]: why a protocol allowlist is needed.
- [[credential-helpers]], [[hooks]]: other Git interfaces extended the same way, with "external process + simple protocol".
