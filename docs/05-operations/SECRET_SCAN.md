# Secret scan

Source: the Stage 1 readiness task, T2. Scope: **report only, do not rewrite
history.** Rewriting a shared history is a destructive operation that needs the
owner's explicit decision, and it is not required to make the current tree safe.

## What was scanned

Every blob in every commit reachable from any ref: 56 commits, all files except
binaries (`.png`, `.jpg`, `.pdf`, `.zip`).

Patterns:

| Pattern | What it would catch |
|---|---|
| the full nine-digit UID | an account identifier in a doc, log or test |
| `BYBIT_API_KEY=<value>` | a Bybit key pasted into a file |
| `BYBIT_API_SECRET=<value>` | a Bybit secret pasted into a file |
| `MEXC_API_KEY=<value>` / `MEXC_API_SECRET=<value>` | a second venue's credentials |
| `BYBIT_AI_API_PRIVATE_KEY_PATH=<value>` | a path to key material |

## Result

| Pattern | Files in history | Verdict |
|---|---:|---|
| Bybit key assignment | 0 | clean |
| Bybit secret assignment | 0 | clean |
| MEXC key or secret assignment | 0 | clean |
| Private key path | 0 | clean |
| Full nine-digit UID | 13 | **present in history** |

**No credential has ever been committed.** The `.env` file and its backup are
both matched by `.gitignore` (`.env`, `.env.bak*`) and neither has ever been
tracked.

## The UID in history

The full UID appears in 13 files across history. It is an account identifier,
not a credential: it cannot be used to authenticate, and on its own it does not
grant access to anything. It is still an identifier that should not be in a
shared repository, which is why the current tree masks it.

Current state:

| Location | Full UID | Note |
|---|---|---|
| Working tree, tracked files | **none** | masked to `...6168` |
| `HEAD` blobs | 8 files | the pre-masking versions; superseded by the next commit |
| `.env` and `.env.bak*` | present | gitignored, never tracked, never committed |
| `docs/evidence/lifecycle-evidence.jsonl` | present | gitignored (`*.jsonl`), never tracked |

The 8 `HEAD` files are the versions from before this task. The commit that
follows this document replaces them, so `HEAD` becomes clean. The *history*
still contains them, and that is the part this document reports rather than
fixes.

## What the owner should decide

Rewriting history to remove the UID from the 13 historical blobs would change
every commit hash after the first affected commit. That is safe only if the
repository has never been pushed or shared. The current branch is 14+ commits
ahead of `origin/master`, so it has been pushed at least once.

**Recommendation: do not rewrite.** The UID is not a credential, the current
tree is clean, and a history rewrite on a pushed branch costs more (every
clone, every open PR, every tag) than the identifier is worth. If the owner
wants it gone anyway, that is a separate decision with its own backup and
coordination step, and it is out of scope for this task.

## The guard against recurrence

`tests/test_environment.py::test_no_tracked_document_contains_a_full_account_uid` scans
every Markdown file for a nine-digit run and fails if one appears. It exempts
only the Copilot co-author trailer, which contains a nine-digit number that is
not an account identifier.

That test is why the masking in this task had to be done carefully: it flagged
the test file that was asserting the masking, which is the correct behaviour
for a rule that has no exceptions.
