---
id: batch-interfaces-for-machines
type: practice
topic: API
genes: [GIT-API-002]
label: "Batch Interfaces for Machines: One Process, a Stream of Commands, Explicit Transaction Verbs"
description: "When scripts and services call Git, starting a process per operation is too slow and gives no atomicity across several operations. Git's low-level commands therefore offer a batch mode that reads a stream of commands from standard input: on the read side (`cat-file --batch-command`) one line is one request and one stretch of output is one answer, a miss returns one fixed-format missing line instead of failing, and a batch can be queued and answered with flush; on the write side (`update-ref --stdin`) every command carries an expected old value, the whole batch takes effect atomically by default, and start, prepare, commit, and abort put a two-phase commit in the caller's hands, each step answering ok, with an interrupted session aborting automatically; both have NUL-separated modes and dispatch through a command table."
---
[[plumbing-porcelain]] explained that "the interface for machines must be separated from the interface for people". This chapter goes one level down: **what a machine-facing interface must look like to be both fast and able to compose correct transactions**. A hosting platform rendering one page may need to look up thousands of objects; landing one merge request may need to move several refs at once. Starting one process per operation makes both the overhead and the races unacceptable. Git's answer is not to provide a library or a network service, but to turn the command-line program into a **long-running little service that reads a command stream**: one process, reading a stream of commands from standard input and writing a stream of answers to standard output. This interface shape is very plain, yet it contains almost every question a batch interface must answer: how requests and answers correspond, how a miss is represented, when to flush, who controls atomicity, and what to do with odd characters in names. A ledger's batch-posting and batch-query interfaces face the same set of questions.

## The problem it solves

- Calling a command once per item makes process startup and repository initialization cost far more than the operation itself.
- A batch of queries always has a few misses, and one failure must not abort the whole batch.
- The caller sometimes needs the answer to each item immediately (interactive), and sometimes wants only throughput (batch).
- Several updates must either all take effect or none, and the caller may need to insert its own steps between "everything is locked" and "actually commit".
- When the caller process crashes, it must not leave a half-executed batch behind.
- Ref names and paths may contain spaces and newlines, which a line-delimited protocol would be thrown off by.
- The command set grows, and parsing and validation must not be scattered everywhere.

## Code map

- The read side: three batch modes (contents, info, queue-then-dispatch) ([`git@03b4152:builtin/cat-file.c#L49-L53`](https://github.com/git/git/blob/03b4152/builtin/cat-file.c#L49-L53)); the command table: `contents`, `info`, `flush`, `mailmap`, `remote-object-info` ([`git@03b4152:builtin/cat-file.c#L912-L922`](https://github.com/git/git/blob/03b4152/builtin/cat-file.c#L912-L922)); the command loop: read line by line, match against the table, queue in buffered mode, and dispatch only on `flush` ([`git@03b4152:builtin/cat-file.c#L924-L987`](https://github.com/git/git/blob/03b4152/builtin/cat-file.c#L924-L987), [`git@03b4152:builtin/cat-file.c#L888-L901`](https://github.com/git/git/blob/03b4152/builtin/cat-file.c#L888-L901)).
- Documentation: the meaning and purpose of buffered mode ([`git@03b4152:Documentation/git-cat-file.adoc#L201-L206`](https://github.com/git/git/blob/03b4152/Documentation/git-cat-file.adoc#L201-L206)); the output format and "a fixed one-line missing on a miss" ([`git@03b4152:Documentation/git-cat-file.adoc#L358-L379`](https://github.com/git/git/blob/03b4152/Documentation/git-cat-file.adoc#L358-L379)); NUL separation, and why the old option that separated only the input was deprecated ([`git@03b4152:Documentation/git-cat-file.adoc#L273-L282`](https://github.com/git/git/blob/03b4152/Documentation/git-cat-file.adoc#L273-L282)).
- The write side: the command table, each command with its argument count and the state it belongs to ([`git@03b4152:builtin/update-ref.c#L662-L693`](https://github.com/git/git/blob/03b4152/builtin/update-ref.c#L662-L693)); the command loop and state machine: open, started, prepared, closed ([`git@03b4152:builtin/update-ref.c#L695-L808`](https://github.com/git/git/blob/03b4152/builtin/update-ref.c#L695-L808)); each transaction verb answers one line of ok on success and flushes immediately ([`git@03b4152:builtin/update-ref.c#L595-L599`](https://github.com/git/git/blob/03b4152/builtin/update-ref.c#L595-L599), [`git@03b4152:builtin/update-ref.c#L612-L659`](https://github.com/git/git/blob/03b4152/builtin/update-ref.c#L612-L659)).
- Documentation: the command format, executing the whole batch together, the mode that allows partial failure and its rejection report ([`git@03b4152:Documentation/git-update-ref.adoc#L42-L68`](https://github.com/git/git/blob/03b4152/Documentation/git-update-ref.adoc#L42-L68)); the semantics of the transaction verbs ([`git@03b4152:Documentation/git-update-ref.adoc#L139-L160`](https://github.com/git/git/blob/03b4152/Documentation/git-update-ref.adoc#L139-L160)).

## Key design decisions

### 1. One long-running process reads a command stream, instead of one process per call

**Approach**: `cat-file --batch-command` and `update-ref --stdin` are both started once and then, in a loop, read commands one at a time from standard input and process them until the input ends ([`git@03b4152:builtin/cat-file.c#L924-L987`](https://github.com/git/git/blob/03b4152/builtin/cat-file.c#L924-L987), [`git@03b4152:builtin/update-ref.c#L695-L808`](https://github.com/git/git/blob/03b4152/builtin/update-ref.c#L695-L808)). The caller needs only a pair of pipes.

**Why**: The fixed costs of starting a process, finding the repository, reading configuration, and opening the object store are paid once; after that the cost of each command is the operation itself. Compared with making a library, this shape keeps process isolation between the caller and Git: the caller may use any language, and Git's internal global state and its "exit on error" habit (see [[error-handling-conventions]]) do not spill over into the caller. Compared with making a network service, it has no port, no authentication, and no lifecycle management: when the other end of the pipe closes, the process ends.

**Cost**: One process handles commands serially; parallelism requires several processes. The caller must handle pipe reads, writes, and buffering correctly on its own, and getting it wrong causes deadlock.

### 2. Requests and answers correspond strictly in order, and "absent" is a normal answer

**Approach**: Each query command produces one stretch of output, in the same order as the requests. The default format is one line of "object name, type, size", followed, when content is requested, by exactly that many bytes and then a newline; the caller knows how much to read from the size field. An object that cannot be found does not make the process fail; instead it ignores the custom format and returns one fixed line, "name space missing"; an ambiguous name likewise returns one line of ambiguous ([`git@03b4152:Documentation/git-cat-file.adoc#L358-L379`](https://github.com/git/git/blob/03b4152/Documentation/git-cat-file.adoc#L358-L379), [`git@03b4152:builtin/cat-file.c#L616-L641`](https://github.com/git/git/blob/03b4152/builtin/cat-file.c#L616-L641)).

**Why**: A streaming protocol has no request numbers, so correspondence rests entirely on order; therefore each request must produce exactly one stretch of output whose boundary can be determined, even if that output is "absent". Making a miss into data rather than an error is what makes batch queries meaningful: three misses out of ten thousand are normal, and what the caller needs is to know which three. The answer for a miss uses a fixed format rather than the caller's custom one so that it can always be recognized unambiguously. A frame that gives the length before the content lets binary content be transmitted as is, with no escaping.

**Cost**: Without request numbers, answers cannot come back out of order, and processing cannot be parallel and then reassembled; and if the content happens to contain text that looks like an answer header, only a caller that reads strictly by length avoids being misled.

### 3. When to flush is decided by the caller

**Approach**: By default, output is flushed after each request, so the caller can interact question by question. With the buffering option, output uses ordinary buffering, and the documentation says this is much more efficient when handling many objects ([`git@03b4152:Documentation/git-cat-file.adoc#L201-L206`](https://github.com/git/git/blob/03b4152/Documentation/git-cat-file.adoc#L201-L206)). In command mode, buffering also means commands are queued and not executed until the caller sends a `flush` command, at which point they are dispatched together and the output is written; sending `flush` without buffering is refused ([`git@03b4152:builtin/cat-file.c#L888-L901`](https://github.com/git/git/blob/03b4152/builtin/cat-file.c#L888-L901), [`git@03b4152:builtin/cat-file.c#L924-L987`](https://github.com/git/git/blob/03b4152/builtin/cat-file.c#L924-L987)).

**Why**: Interaction and throughput have opposite requirements: question-by-question needs each answer flushed immediately, while batch processing wants to accumulate a batch before writing. The server cannot guess which kind of caller it has, and guessing wrong is serious: not flushing when the caller expects a flush leaves both sides waiting for each other, which is deadlock. Making the flush point an explicit command in the protocol lets the caller choose the batch size: send a hundred commands, `flush`, read a hundred stretches of output. Queueing and then dispatching together also gives the implementation a chance to optimize as a whole.

**Cost**: A caller that forgets to `flush` never gets an answer; queued commands use memory, and with a very large batch the caller must split it up itself.

### 4. Writes are atomic for the whole batch by default, each carrying an expected old value

**Approach**: Each update command of `update-ref --stdin` may carry the old value that the ref is expected to have; a `verify` command only checks the old value without modifying anything. The documentation states that all commands execute together: only if all refs can be locked at the same time with their old values matching do the changes all take effect, and otherwise none are made ([`git@03b4152:Documentation/git-update-ref.adoc#L42-L68`](https://github.com/git/git/blob/03b4152/Documentation/git-update-ref.adoc#L42-L68), [`git@03b4152:Documentation/git-update-ref.adoc#L139-L160`](https://github.com/git/git/blob/03b4152/Documentation/git-update-ref.adoc#L139-L160)). There is also an explicitly chosen mode that allows individual successes and failures: entries that fail because of invalid input are skipped and the reason for each rejection is reported, but system-level errors (input/output failure, out of memory) still fail the whole batch.

**Why**: The most valuable thing about batch writes is not speed but atomicity: put "move the branch" and "create the tag" in the same batch, and the outside world either sees both happen or neither. Carrying an old value per item is compare-and-swap (see [[refs-and-index]]) handed to the caller for batch use; `verify` lets the caller fold "the things I depend on but do not modify have not changed" into the same atomic decision. The partial-failure mode draws the line between "problems with the input" and "problems with the system" well: the former are expected and can be handled item by item, while the latter mean the result cannot be trusted and partial success should not be pretended.

**Cost**: Whole-batch atomicity means one conflict forces a retry of the whole batch; in partial-failure mode the caller must actually read the rejection report, or it will think everything succeeded.

### 5. Two-phase commit control is handed to the caller

**Approach**: Besides the default "commit when the input is read", the command stream can also use transaction verbs. `start` begins a transaction; `prepare` creates lock files for all queued updates and aborts if any of them cannot be locked; `commit` commits; `abort` gives up and releases the locks. The implementation is a four-state state machine (open, started, prepared, closed), and each command in the table states which state it moves to; an illegal transition is an immediate error, for example a prepared transaction can only be committed or aborted, not extended with more updates ([`git@03b4152:builtin/update-ref.c#L662-L693`](https://github.com/git/git/blob/03b4152/builtin/update-ref.c#L662-L693), [`git@03b4152:builtin/update-ref.c#L695-L808`](https://github.com/git/git/blob/03b4152/builtin/update-ref.c#L695-L808)). Each transaction verb answers one line of "verb: ok" immediately on success ([`git@03b4152:builtin/update-ref.c#L595-L599`](https://github.com/git/git/blob/03b4152/builtin/update-ref.c#L595-L599), [`git@03b4152:builtin/update-ref.c#L612-L659`](https://github.com/git/git/blob/03b4152/builtin/update-ref.c#L612-L659)). One session can carry several transactions in sequence.

**Why**: The caller often needs ref updates to succeed or fail together with something else: a record in a database, a ref in another repository, an external notification. With only "commit when the input is read", the caller cannot insert its own work between "Git has determined this will succeed" and "it actually takes effect". Exposing `prepare` turns Git into a resource that can take part in two-phase commit: the caller first gets every party ready, and once all have answered ok, commits them one by one. An immediate ok receipt is necessary, or the caller has no way to know whether preparation is complete. This is the same state machine as the three phases of the reference-transaction hook (see [[hooks]]), exposed in two ways: one for an external coordinator, one for an internal observer.

**Cost**: A prepared but uncommitted transaction holds locks, and if the caller delays its decision it blocks other writers; the inherent problem of two-phase commit (partial failure in the commit phase) does not disappear, it is simply handed to the caller.

### 6. When the session breaks, abort; never commit a half transaction by default

**Approach**: When the input ends, the current state decides what happens: in the open state (no transaction verb was used) it commits by default; in the started or prepared state it aborts the transaction ([`git@03b4152:builtin/update-ref.c#L695-L808`](https://github.com/git/git/blob/03b4152/builtin/update-ref.c#L695-L808)). The documentation states explicitly that, unlike a non-transactional session, a transaction is aborted automatically when the session ends without an explicit commit ([`git@03b4152:Documentation/git-update-ref.adoc#L139-L160`](https://github.com/git/git/blob/03b4152/Documentation/git-update-ref.adoc#L139-L160)).

**Why**: A caller crash and a broken pipe are normal conditions a batch interface must consider. Once the caller has declared "I will control the transaction myself", nothing may commit unless it says so: the most likely reason the input ended early is that something went wrong on the caller's side, and applying the half of the commands already received is exactly what atomicity is there to prevent. A simple caller that has not used transaction verbs keeps the least troublesome behavior. Each default matches an intent the caller has expressed.

**Cost**: For the same command, "the input ended" means opposite things in the two usages, so the caller must be clear about which mode it is in.

### 7. Separators: names can contain anything, so a NUL mode is provided

**Approach**: Both commands support using the NUL byte instead of newline as the separator ([`git@03b4152:builtin/update-ref.c#L22-L22`](https://github.com/git/git/blob/03b4152/builtin/update-ref.c#L22-L22), [`git@03b4152:Documentation/git-cat-file.adoc#L273-L282`](https://github.com/git/git/blob/03b4152/Documentation/git-cat-file.adoc#L273-L282)). The `cat-file` documentation also records a correction: an earlier option made only the input NUL-separated while the output still used newlines, and it was later deprecated in favor of a new option that uses NUL for both, on the grounds that otherwise the output could be ambiguous. In line mode, fields containing whitespace must be quoted the way C string literals are ([`git@03b4152:Documentation/git-update-ref.adoc#L42-L68`](https://github.com/git/git/blob/03b4152/Documentation/git-update-ref.adoc#L42-L68)).

**Why**: File names and ref names can contain spaces, newlines, and almost any byte, with NUL the sole exception. A line-based protocol is easy for people to read and write by hand but unsafe for arbitrary input; a NUL-separated protocol is unambiguous for machines and needs no escaping rules. Both are provided, and the lesson "use the same separator for input and output" is fixed in place by deprecating the old option (see [[evolution-and-deprecation]]).

**Cost**: Two sets of separator rules plus the quoting rules mean the parsing code must branch everywhere; and a NUL-separated stream is hard for human eyes to debug.

### 8. The command set is a table

**Approach**: Both commands describe their commands with a static table: name, handler, and whether or how many arguments; on the write side it also includes the transaction state the command corresponds to ([`git@03b4152:builtin/cat-file.c#L912-L922`](https://github.com/git/git/blob/03b4152/builtin/cat-file.c#L912-L922), [`git@03b4152:builtin/update-ref.c#L662-L693`](https://github.com/git/git/blob/03b4152/builtin/update-ref.c#L662-L693)). The loop does matching and validation uniformly: whitespace before the command, an empty command, an unknown command, a command with arguments not followed by a space, and a command without arguments followed by something, are all explicit errors.

**Why**: A command stream is a small language, and a table makes its grammar obvious at a glance: adding a command is adding a row, and the validation rules do not drift as commands are added. Reporting malformed input strictly rather than guessing is right because this interface is for programs: a caller that gets it wrong should know at once, not receive a plausible-looking result.

**Cost**: Commands are matched by prefix, so when adding a command one must be careful that it does not become a prefix of, or share a prefix with, an existing command and create ambiguity (the code distinguishes them by checking the character after the command name).

## Reusable conclusions

- **A batch interface for machines can be just a process that reads a command stream**: the fixed cost is paid once, the process boundary is the failure boundary, and no library bindings or network service are needed.
- **Requests and answers correspond one to one in order, and a miss is a normal answer with a fixed format**; binary content uses a "length first, then content" frame.
- **The flush point is controlled by the caller through an explicit command**, so interaction and batch processing each get what they need.
- **Batch writes are all-or-nothing by default, each carrying an expected old value**, and a "check only, do not modify" command is provided; allowing partial failure must be an explicit choice, and only input-level failures are tolerated.
- **Expose preparation and commit separately**, with an immediate receipt for each step, so the system can take part in the caller's larger transaction.
- **A session that declared a transaction is aborted when it breaks**.
- **Provide an unambiguous separator mode for names containing arbitrary bytes**, using the same one for input and output.
- **Describe the command set with a table, and report malformed input strictly**.

**When not to copy this**:

- When high concurrency, multiplexing, or out-of-order answers are needed, a pipe protocol with in-order correspondence is not enough; use a protocol that carries request identifiers.
- When the caller and the callee are not on the same machine, or authentication and rate limiting are needed, standard input and output are not enough, and a real service interface is required (though the design of commands and answers can still be reused).
- Exposing the "prepared" state to an untrusted caller, or one that may lose contact for a long time, is dangerous: it will hold the locks. In that case the server should control the whole transaction, or the prepared state should have a timeout.

**For ledger systems**: A batch posting interface can borrow this shape directly: submit a batch of entries as one transaction, each carrying the prior state it depends on (the expected balance version, the expected previous record), and let the whole batch take effect only if all are satisfied; offer "check only, do not modify" entries, to declare that the other accounts this batch depends on have not changed. Two things must be tightened: a ledger should not offer a "partial failure allowed" mode; if any entry in a batch is rejected, the whole batch should fail and leave a record (see [[ledger-design-playbook]]); and every batch and its result (including rejected ones) should go into the audit log, whereas this interface leaves no trace of a failed batch (see [[auditability-checklist]]).

## Comparison with AOSA

- V2-006-080: AOSA mentions Git's toolbox-style design, in which commands can be composed by scripts. Batch mode is this design extended to scale: still commands and pipes, but one process serves a whole batch of requests.
- The AOSA chapter on Git does not discuss these batch interfaces (an outside-the-codebase view).

## Related chapters

- [[git-inspired-architecture]]: batch interfaces are the program-facing half of the L4 interface layer.
- [[plumbing-porcelain]]: why a stable machine-facing interface is needed.
- [[refs-and-index]], [[refs-reftable-transactions]]: the ref transactions behind batch updates.
- [[push-concurrency-control]]: the same "carry an old value, may be atomic" rule as it appears in push.
- [[hooks]]: the notification to internal observers at the prepare, commit, and abort phases of a ref transaction.
- [[fast-import-interop]]: another interface that reads a command stream, aimed at bulk import.
- [[lockfile-discipline]]: the lock files created during the prepare phase.
- [[error-handling-conventions]]: how the process boundary isolates "exit on error".
- [[evolution-and-deprecation]]: deprecating the old option that separated only the input.
