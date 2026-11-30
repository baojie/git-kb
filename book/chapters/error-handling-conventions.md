---
id: error-handling-conventions
type: practice
topic: PRAC
genes: [GIT-PRAC-001]
label: "Error-handling conventions: whose fault it is, who decides, what the exit code says"
description: "Git sorts anything that goes wrong into several qualitatively different cases, each with one function, one prefix, and a fixed outcome: BUG is a defect in the program itself (abort and leave a file and line number); die is an application error it cannot continue past (exit code 128); usage is a command-line mistake (129); error is a non-fatal error reported by a library function (print and return -1, the caller decides); warning is an anomaly that can be worked around; advice is a hint that can be turned off one by one. Every report goes out through the same exit point, which filters control characters and also records into trace2, and the handler can be replaced wholesale; library functions are gradually moving to writing the error message into a caller-supplied buffer, leaving the caller to decide whether to print it and whether to exit."
---
A system's way of handling "something went wrong" determines whether it can be called reliably from scripts, whether it can be embedded in another program, and whether an incident can be diagnosed. The usual bad smells are: printing and exiting directly everywhere, arbitrary exit codes, error messages in inconsistent formats, and library functions making the "should we terminate" decision on the caller's behalf. Git's codebase has a written set of conventions for this. The core is to first distinguish **whose fault it is** (a defect in the program, a mistake by the user, a problem in the environment), and then distinguish **who has the authority to decide the consequences** (a library function only reports; the command entry point decides whether to exit). This chapter takes those conventions apart; they can be carried over almost as-is to any command-line tool or server-side program.

## The problem it solves

- When a script calls a command, it needs the exit code to distinguish "the usage was wrong", "it ran and failed", and "the program crashed".
- The same low-level function is called both by commands that "should exit on failure" and by commands that "try another path on failure".
- A defect in the program itself (a state that should never occur) must be distinguished from an error the user can anticipate; the former must leave behind locating information.
- An error message may contain content from untrusted data (file names, text sent by a remote), and printing it straight to a terminal is risky.
- Hints for newcomers are noise for veterans.
- In daemons, child processes, and embedded contexts, an error should not be written to standard error and then exit.

## Code map

- The reporting functions at each level, with their definitions and exit codes: `BUG`, `bug`, `die` (128), `usage` (129), `error` (returns -1), `warning`; all are recorded into trace2 ([`git@03b4152:Documentation/technical/api-error-handling.adoc#L1-L49`](https://github.com/git/git/blob/03b4152/Documentation/technical/api-error-handling.adoc#L1-L49)).
- The unified exit point: format inside a fixed buffer, replace control characters with `?`, and output with a single `write` ([`git@03b4152:usage.c#L12-L38`](https://github.com/git/git/blob/03b4152/usage.c#L12-L38)); the built-in handlers at each level first record to trace2 and then output, and `die` exits with 128 ([`git@03b4152:usage.c#L69-L95`](https://github.com/git/git/blob/03b4152/usage.c#L69-L95)).
- Recursion protection: when `die` is called again while a `die` is being handled, detect it and exit directly ([`git@03b4152:usage.c#L104-L124`](https://github.com/git/git/blob/03b4152/usage.c#L104-L124), [`git@03b4152:usage.c#L201-L213`](https://github.com/git/git/blob/03b4152/usage.c#L201-L213)).
- `error` prints and returns -1 ([`git@03b4152:usage.c#L279-L299`](https://github.com/git/git/blob/03b4152/usage.c#L279-L299)); `BUG` carries the file name and line number, records to trace2, then aborts ([`git@03b4152:usage.c#L334-L351`](https://github.com/git/git/blob/03b4152/usage.c#L334-L351)); the lowercase `bug` can accumulate several and abort them together later ([`git@03b4152:usage.c#L365-L378`](https://github.com/git/git/blob/03b4152/usage.c#L365-L378)).
- Replaceable handlers: the documentation explains this ([`git@03b4152:Documentation/technical/api-error-handling.adoc#L51-L58`](https://github.com/git/git/blob/03b4152/Documentation/technical/api-error-handling.adoc#L51-L58)); the handlers for `die` and `error` are replaced in child processes and asynchronous tasks ([`git@03b4152:run-command.c#L791-L797`](https://github.com/git/git/blob/03b4152/run-command.c#L791-L797), [`git@03b4152:run-command.c#L1245-L1246`](https://github.com/git/git/blob/03b4152/run-command.c#L1245-L1246)).
- Error conventions for library functions: return a negative number, whether to print varies by function, and `errno` is generally meaningless ([`git@03b4152:Documentation/technical/api-error-handling.adoc#L60-L76`](https://github.com/git/git/blob/03b4152/Documentation/technical/api-error-handling.adoc#L60-L76)); for errors the caller handles: the `struct strbuf *err` parameter ([`git@03b4152:Documentation/technical/api-error-handling.adoc#L78-L103`](https://github.com/git/git/blob/03b4152/Documentation/technical/api-error-handling.adoc#L78-L103)).
- Hints: each hint has its own configuration key, the output carries a `hint:` prefix, and by default it appends the command that turns it off; an environment variable can turn them all off ([`git@03b4152:advice.c#L96-L161`](https://github.com/git/git/blob/03b4152/advice.c#L96-L161)).
- How to write error messages: no period, no capital first letter, say what went wrong first, put the object in single quotes; human-facing commands are translated, machine-facing plumbing is not, and `BUG` is not ([`git@03b4152:Documentation/CodingGuidelines#L768-L793`](https://github.com/git/git/blob/03b4152/Documentation/CodingGuidelines#L768-L793)).

## Key design decisions

### 1. Classify by "whose fault it is", with a fixed prefix and outcome for each level

**Approach**: `BUG` is for internal assertion failures that "should never happen", that is, defects in Git itself; `die` is for fatal application errors, prints `fatal:`, and exits with 128; `usage` is for command-line usage errors and exits with 129; `error` is for non-fatal library errors, prints `error:`, and returns -1; `warning` is for cases that should not occur but can be worked around and continued ([`git@03b4152:Documentation/technical/api-error-handling.adoc#L1-L49`](https://github.com/git/git/blob/03b4152/Documentation/technical/api-error-handling.adoc#L1-L49), [`git@03b4152:usage.c#L69-L95`](https://github.com/git/git/blob/03b4152/usage.c#L69-L95)). A `BUG` message carries the source file name and line number, then aborts the process ([`git@03b4152:usage.c#L334-L351`](https://github.com/git/git/blob/03b4152/usage.c#L334-L351)).

**Why**: These cases have completely different audiences and follow-up actions. A usage error must tell the user how to fix the command line; an application error must tell the user what is wrong with the environment or the data; a program defect must tell the developer where to look, and should produce a core dump rather than an ordinary failure. Fixed exit codes let a calling script distinguish "I used it wrong" from "it failed"; fixed prefixes let logs be filtered mechanically. Listing "defect" as its own level keeps assertion failures from being disguised as user errors, and keeps users from seeing a message that looks like something they could fix themselves when in fact all they can do is file a bug.

**Cost**: Every error site has to be classified; a wrong classification (writing an environment problem as `BUG`, or a defect as `die`) misleads the audience.

### 2. Libraries report, the command entry point decides

**Approach**: `error()` prints the message and returns -1, so one can write `return error(...)` directly, combining "report" and "propagate the failure upward" into a single statement ([`git@03b4152:usage.c#L279-L299`](https://github.com/git/git/blob/03b4152/usage.c#L279-L299)). The documentation specifies that library functions return a negative integer on error; it also notes that more and more functions accept a `struct strbuf *err` parameter and append the complete error message to it on failure, leaving the caller to decide whether to pass it to `die`, pass it to `error`, or clear it and ignore it ([`git@03b4152:Documentation/technical/api-error-handling.adoc#L60-L103`](https://github.com/git/git/blob/03b4152/Documentation/technical/api-error-handling.adoc#L60-L103)). The code also contains many function variants with a `_gently` suffix that return instead of exiting on failure.

**Why**: Only the caller knows what to do after a given operation fails: one command should terminate immediately, another should retry a different way, and another is only probing, where failure is entirely normal. If a library function calls `die` itself, it makes that decision for every caller, and it also makes the function unusable in a long-running process (see [[c-api-hygiene]]). Writing the error message into a caller-supplied buffer goes one step further than "print first, then return": the caller can even decide whether to let the user see it, and several calls can be chained and handled together only at the end.

**Cost**: The documentation admits the status quo is not uniform: some functions return -1, others return a more specific value; some print themselves, others leave it to the caller; `errno` is meaningless after most functions return. You must read each function's documentation before using it. This is an intermediate state in a gradual migration away from "`die` everywhere".

### 3. Every report goes through the same exit point

**Approach**: The reporting functions at every level ultimately call the same function: assemble the prefix and message in a fixed-size buffer, replace every control character except tab and newline with `?`, then flush the stream and output with a single write ([`git@03b4152:usage.c#L12-L38`](https://github.com/git/git/blob/03b4152/usage.c#L12-L38)). Each level first records the same content into trace2 before outputting ([`git@03b4152:usage.c#L69-L95`](https://github.com/git/git/blob/03b4152/usage.c#L69-L95)).

**Why**: Error messages often carry file names, ref names, and text returned by a remote, all of which may be controlled by someone else; terminal control sequences in them can rewrite what is on the user's screen and fake the appearance of "success". Filtering centrally at the single exit point is far more reliable than requiring every call site to escape for itself. A single write keeps messages from several processes or threads from interleaving on the terminal. Recording into trace2 at the same time lets operators count errors without parsing standard error (see [[observability-trace2]]).

**Cost**: Over-long messages are truncated at the buffer size; handling of non-ASCII control characters is coarse.

### 4. The handler can be replaced wholesale

**Approach**: The actual behavior of `die`, `error`, and `warning` is determined by replaceable function pointers ([`git@03b4152:Documentation/technical/api-error-handling.adoc#L51-L58`](https://github.com/git/git/blob/03b4152/Documentation/technical/api-error-handling.adoc#L51-L58)). In the code between starting a child process and executing the new program, the error handler is swapped for a version suited to that environment; in asynchronous tasks, `die` is swapped for a version that ends only that task ([`git@03b4152:run-command.c#L791-L797`](https://github.com/git/git/blob/03b4152/run-command.c#L791-L797), [`git@03b4152:run-command.c#L1245-L1246`](https://github.com/git/git/blob/03b4152/run-command.c#L1245-L1246)). The example the documentation gives is a daemon writing the reason for `die` into the system log.

**Why**: "Print to standard error and exit the process" is only correct in an ordinary command-line setting. A daemon has no terminal; a child process between fork and exec must not use the standard library freely; a fatal error in a thread should not kill the whole process. The call site does not need to know which environment it runs in; it just calls the same function, and the environment swaps the implementation at the entry point.

**Cost**: The handler is process-wide global state, which sits badly with multithreading and with being embedded as a library.

### 5. The error path itself must be failure-proof

**Approach**: When `die` is called it first checks whether it is already recursing: if a fatal error is triggered while a fatal error is being handled, it prints one fixed message and exits directly; the counter's upper bound accounts for several threads calling `die` at once ([`git@03b4152:usage.c#L104-L124`](https://github.com/git/git/blob/03b4152/usage.c#L104-L124), [`git@03b4152:usage.c#L201-L213`](https://github.com/git/git/blob/03b4152/usage.c#L201-L213)). `BUG` has the same protection: re-entering while a `BUG` is being handled aborts immediately ([`git@03b4152:usage.c#L334-L351`](https://github.com/git/git/blob/03b4152/usage.c#L334-L351)).

**Why**: Exit handling runs cleanup code (for example, deleting lock files; see [[lockfile-discipline]]) and custom handlers, and those can fail too. Without protection, one error turns into infinite recursion and ends in a stack overflow, which is much harder to diagnose. The error path is the least-tested code, so it must have a fallback that depends on no other mechanism.

**Cost**: The message produced on recursion is very terse, and the original error may be masked.

### 6. Hints are separate from errors, and each hint can be turned off

**Approach**: Supplementary explanations for newcomers are not mixed into error messages; they are output separately as "hints" with a `hint:` prefix. Each hint corresponds to a configuration key, and by default the command that turns it off is appended at the end; a hint the user has set explicitly no longer carries that sentence; an environment variable can turn them all off ([`git@03b4152:advice.c#L96-L161`](https://github.com/git/git/blob/03b4152/advice.c#L96-L161)).

**Why**: The same explanation is help the first time, noise the hundredth time, and an obstruction to a script parsing the output. Keeping it separate from the error proper lets the error message stay short and stable; making each one individually turn-off-able lets users trim them to their own level of familiarity; telling users directly how to turn one off saves them from digging through documentation just to get rid of a hint.

**Cost**: The list of hints keeps growing, and the configuration keys grow with it; the hint text is not a stable interface, and scripts must not depend on it.

### 7. Even how error messages are written is written down

**Approach**: The coding guidelines specify: a single-sentence error message takes no period; the first word is not capitalized just because it starts the sentence; say what went wrong first, then the object; the object being operated on is enclosed in single quotes; messages for human-facing commands must be marked translatable, messages for machine-read low-level commands are not translated, and `BUG` messages are not translated ([`git@03b4152:Documentation/CodingGuidelines#L768-L793`](https://github.com/git/git/blob/03b4152/Documentation/CodingGuidelines#L768-L793)).

**Why**: A uniform format lets messages be assembled (`fatal: ` followed by a lowercase, period-free phrase), searched, and matched by scripts. The line between translated and not matches the porcelain/plumbing split in [[pattern-format-as-contract]]: output meant for machines is an interface and must be stable; output meant for people can be localized.

**Cost**: The guidelines are enforced by review, and inconsistencies remain in old code.

## Reusable conclusions

- **First distinguish whose fault it is**: a program defect, a usage error, a runtime error, and a workable-around anomaly each have their own reporting method, prefix, and exit code; a defect must carry locating information and abort.
- **Libraries only report; the entry point decides**: a library function returns an error, ideally writing the full message into a caller-supplied buffer; whether to print and whether to exit is decided at the outermost layer.
- **Every report goes through one exit point**, where control characters are filtered, a single write is guaranteed, and telemetry is recorded at the same time.
- **The error handler can be replaced per runtime environment**, so call sites do not care whether they are in a command line, a daemon, or a child process.
- **The error path needs recursion protection that depends on no other mechanism.**
- **Hints are separate from errors, can be turned off individually, and tell the user how to turn them off.**
- **The format of error messages and whether they are translated are written into the guidelines**, and machine-read output stays stable.

**When not to copy this**:

- A newly written library should not start from "global handler + exit directly"; have every function return an error value with context from the start, and treat global replacement only as a transitional device for old code.
- In a long-running service, "fatal error means exit the process" turns one request's problem into an outage for everyone; scope fatality to a single request or task.
- In a ledger system, an error on the write path cannot just "print and return -1": it must be explicit whether this write took effect, and the result must be recorded in the audit log (see [[auditability-checklist]]).

## Comparison with AOSA

- V2-006-087: AOSA notes that Git's error messages are unfriendly to new users. The individually turn-off-able hint mechanism is how the project later improved this without changing the error proper.
- AOSA's Git chapter does not discuss the internal conventions of error handling (an outside-the-codebase view).

## Related chapters

- [[git-inspired-architecture]]: error handling is an engineering convention that cuts across every layer.
- [[c-api-hygiene]]: the library-ification requirement of "do not exit inside a library".
- [[observability-trace2]]: error events also enter structured telemetry.
- [[diagnostics-supportability]]: how a user reports a problem to support.
- [[lockfile-discipline]]: automatic cleanup on exit and its relation to the error path.
- [[pattern-format-as-contract]]: machine-facing output is an interface.
- [[path-and-input-security]]: filtering untrusted content before it reaches output.
