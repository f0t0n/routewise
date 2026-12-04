# Tasks: one command per verb, as ai-library does it (R15), release 0.5.0

Plan: [plan.md](plan.md). Spec: [SPEC.md](../SPEC.md), R15, criterion 20. `make check` green before each commit (the pre-commit hook enforces it). Each task: failing test first, shown red; then the code; a `CHANGELOG.md` line under `## Unreleased` for each user-visible change; one Conventional Commit.

## Task 1: `lib/run.sh`, and `install` and `bin/miss-log` as POSIX `sh` through it

**Description:** Port ai-library's `lib/run.sh`: find `python3 -E -s -B` at 3.11+, else `uv run --no-project --python '>=3.11' python -E -s -B` with the stderr note, else exit 2 with the hint; dispatch `install|uninstall|update` to `lib/install.py <command>`, `miss-log` to `lib/miss_log.py`, anything else exit 2. `install` and `bin/miss-log` become `#!/bin/sh` wrappers (check `lib/run.sh` exists, `exec` it with their name). `lib/install.py` reads the command from `argv[1]` (`main(argv, command)`); only `install` exists yet. Makefile shellcheck covers `lib/run.sh`.

**Acceptance criteria:**
- [x] `install --help`, an install, `--check`, and `bin/miss-log report` work under `dash`, `bash`, `zsh --emulate sh` and `/bin/sh` (a missing shell skips).
- [x] With a `python3` stub older than 3.11 first on `PATH`: a `uv` stub runs the command and the note is on stderr; without `uv`, exit 2 with the hint.
- [x] A missing `lib/run.sh` gives `routewise: … is missing; run this from inside the routewise folder`, exit 2.
- [x] No `__pycache__` appears in `routewise/` after a run; every existing test is green.

**Verification:** `uv run pytest tests/test_entry.py tests/test_install.py tests/test_miss_log.py`; `make check`.

**Dependencies:** none. **Files:** `install`, `bin/miss-log`, `lib/run.sh`, `lib/install.py`, `lib/miss_log.py` (only if its `main` needs the shift), `Makefile`, `tests/test_entry.py` (new). **Scope:** M.

## Task 2: `routewise/uninstall`; `--uninstall` gone; per-command help

**Description:** New `uninstall` wrapper. `lib/install.py` builds one parser per command (description and examples, as ai-library's `COMMANDS`); `uninstall` runs today's `build_plan(root, True)`; `--check` is `install`'s only. Existing `--uninstall` tests move to `uninstall`. R1: `uninstall` is runtime (`.gitattributes` comment, `tests/conftest.py` `COPY`, `tests/test_release.py`).

**Acceptance criteria:**
- [x] `routewise/uninstall` leaves exactly what `--uninstall` left (the moved tests, unchanged expectations).
- [x] `routewise/install --uninstall` and `routewise/uninstall --check` exit 2 as usage errors, writing nothing.
- [x] Each command's `--help` names its own prog and ends with its examples; the release archive holds `uninstall`.

**Verification:** `uv run pytest tests/test_install.py tests/test_release.py tests/test_entry.py`; `make check`.

**Dependencies:** Task 1. **Files:** `uninstall`, `lib/install.py`, `tests/test_install.py`, `tests/conftest.py`, `tests/test_release.py`, `.gitattributes`. **Scope:** M.

## Task 3: root hardening (`.git` without `--project`; home folder as in ai-library)

**Description:** `lib/paths.py`: `not_a_clone(home, project_given)` refuses a routewise folder holding `.git` when no `--project` was given, with R15's message; called by `lib/install.py` first. `is_home_or_above` checks `$HOME`, the `pwd` home and `$SUDO_USER`'s home, compared with `os.path.samestat`; an empty or relative `$HOME` raises `PathError`. Tests named under S9. The `AGENTS.md` "never run a bare `./install`" line says it is refused now (hand edit above the generated block).

**Acceptance criteria:**
- [x] A copy with `.git` refuses `install`, `--check` and `uninstall` without `--project` (exit 2, every file byte-identical); `./install --project .` on it still self-installs.
- [x] `$HOME` given through a symlink, or with a trailing `/.`, is still the home folder; `HOME=""` and `HOME=rel` are refused; a `$SUDO_USER` home is guarded (unit test with a faked `pwd` lookup).
- [x] Every existing S9 and R12 test is green; `bin/miss-log` tests green.

**Verification:** `uv run pytest tests/test_install.py -k "s9 or clone or home"`; `make check`.

**Dependencies:** Task 2. **Files:** `lib/paths.py`, `lib/install.py`, `tests/test_install.py`, `AGENTS.md`. **Scope:** S.

## Checkpoint A: after Tasks 1–3

- [x] `make check` green; `make self` writes nothing.
- [x] `reviewer` on Tasks 1–3; `auditor` on Task 3 (S9). Findings fixed or answered under the stopping rule; record below.
- [x] Maintainer reviews before Phase 2 (2026-12-04: submodule call left to the agent, kept; ai-library gap written up for its backlog).

**Review record, round 1 (2026-12-04).**

`reviewer`: approved, with no Critical or Required findings.
- Mutations: M1 (no `shift` for miss-log), M2 (inverted clone check) and M3 (no parents walk) are killed.
- M2b (`exists` for `lexists`) and M3b (`==` for `samestat`) survived. Two tests were added and both mutants are now killed: a dangling `.git` link, and the home folder reached through a symlink.
- Optional 2 (`set_defaults(check=False)`), Optional 3 (a comment on the `shift` in `run.sh`) and the Nit (rename `command` to `cmd`) are done.
- Optional 1 is answered: an `OSError` from `os.stat` is already caught by `main` in both `install.py` and `miss_log.py` (`routewise: cannot read or write a file`, exit 2).

`auditor`: no Critical or Required findings. Fixed, each with a test:
- **1:** `bin/miss-log` without `--project` in a clone wrote to the clone's parent. It now refuses the same way, as R15 "Root" states without a limit.
- **2:** the launch gains `-S`, so no `.pth` file or `sitecustomize` of an active venv runs, and `uv` gains `--no-config`.
- **3:** the folders above `$HOME` as written are guarded too, not only those above its real target.

Answered as known limits (the 0.4.0 release had them too, and the spec names `sudo` only):
- **4:** `doas`, `su -c` and `pkexec` leave the invoking user's home unguarded.
- **5:** a routewise folder placed at `~/.claude/routewise` makes `~/.claude` the project.

Raised with the maintainer: a git submodule (`.git` file) now needs `--project .`.

## Task 4: `routewise/update`: argument, refusals and download

**Description:** New `update` wrapper and `lib/update.py` (ported from ai-library, no token): `version_arg`; the refusals before any download (`.git` in the folder, a symlinked folder, a self-install root, leftover `routewise.new` / `routewise.old`); `fetch` and `download` into `routewise.new` from `https://github.com/f0t0n/routewise/archive/refs/tags/vX.Y.Z.tar.gz`. A test helper puts a `curl` stub on `PATH` that serves a prepared tarball, fails, or writes nothing. R1: `update` is runtime.

**Acceptance criteria:**
- [x] `update 1.2` / `update v0.5.0` / `update 0.5.0x` exit 2 as usage errors.
- [x] Each refusal exits 2 with its R15 message before `curl` runs (the stub logs calls), every file byte-identical.
- [x] A failing `curl`, an empty stream and a tarball without `install` each remove `routewise.new`, exit 2 with `nothing changed`, every file byte-identical; the stub saw exactly the R15 `curl` arguments and no `Authorization` header.

**Verification:** `uv run pytest tests/test_update.py tests/test_release.py`; `make check`.

**Dependencies:** Task 3. **Files:** `update`, `lib/update.py`, `lib/install.py`, `tests/test_update.py` (new), `tests/conftest.py`, `tests/test_release.py`, `.gitattributes`. **Scope:** M.

## Task 5: `routewise/update`: swap, child install, rollback, success

*Built and committed together with Task 4:* a successful update cannot be tested without the swap, and "a failure changes nothing" needs the rollback. The `--project` hint in the rollback message is replaced by the folder's own name, because S9 makes the root always the routewise folder's parent: it holds routewise, and `update` refuses the folder itself. A test checks a project that keeps routewise as `rw/`.

**Description:** `swap`, `run_install` (the new `routewise/install --project <root>` as a child; 126 if it cannot start, 130 on Ctrl-C), `roll_back` (with the `routewise/install` hint, `--project` when the root is not the folder's parent), deleting `routewise.old` on success (a failed delete still succeeds, with a note).

**Acceptance criteria:**
- [x] Success: `routewise/` holds the new release, no `.new` / `.old` left, the project equals a fresh install of the new release, output `routewise: updated routewise/ to vX.Y.Z` after the child's own output.
- [x] A new install that exits 2, one that exits 1, and one that cannot start each bring the old folder back byte-identical, exit 2, and print the hint; running the hint restores the old release's files.
- [x] A failing move (a read-only parent, by a monkeypatched `rename` in a unit test) puts the old folder back, or names `routewise.old` when that fails too.

**Verification:** `uv run pytest tests/test_update.py`; `make check`.

**Dependencies:** Task 4. **Files:** `lib/update.py`, `tests/test_update.py`. **Scope:** S.

## Checkpoint B: after Tasks 4–5

- [x] `make check` green.
- [x] `reviewer` and `auditor` on Tasks 4–5 (S1, S2, S5). Findings fixed or answered under the stopping rule; record below.
- [ ] Maintainer reviews before Phase 3.

**Review record, round 1 (2026-12-04).**

`reviewer`: two Required findings, both missing tests.
- **R1:** `roll_back`'s own failure branch had no test. A test was added: when the old release cannot come back, the message names where it is.
- **R2:** a missing `curl` or `tar` had no test. A test was added, parametrized for each program.
- Optional findings, all done:
  - Ctrl-C during the download removes `routewise.new`.
  - The cleanup `rmtree(fresh)` calls use `ignore_errors`, so they cannot mask the `UpdateError`.
  - A release must hold `lib/run.sh` as well as `install`.
- Optional, answered: the Ctrl-C window between the two moves is now closed (see `auditor` 1).
- Nit, answered: the `assert` on `curl.stdout` is a type narrowing, not a check.
- Mutations: M1 (`curl` exit ignored), M2 (`code > 2`, `code == 1`) and M3 (no `rmtree` of `.new`) are killed. Killed as well: no self-install refusal, and no Ctrl-C cleanup.

`auditor`: one Required finding. A successful update deleted a miss log or instruction file that `routewise.toml` keeps inside `routewise/`: the file moved into `.old`, and `.old` was deleted.
- Fix: `update` now refuses before any download, naming the file and the fix (move it out and change `routewise.toml`). Tested for `miss_log` and `instructions`; the mutant is killed.

`auditor` Optional findings, all done:
- **1:** Ctrl-C is held back (`pthread_sigmask`) during the swap and the rollback. A Ctrl-C held back during the swap counts as an interrupted install (130) and rolls back. A test sends a real SIGINT between the two moves.
- **3:** when the rollback's delete fails partway, the message says to delete the folder first, then move `.old` back. Tested.
- **4:** `curl --proto =https`.
- **5:** a release holding a symlink is refused before the swap (S5). Tested with a crafted tarball; the mutant is killed.

`auditor` 2, answered: committing the code and its test together was already the plan; they are in one commit.

Under the stopping rule, the Required fixes get one more round, scoped to the fix diff.

**Review record, round 2 (2026-12-04, `auditor`, scoped to c6d06c3).**

Required: the `kept` check compared `realpath` strings, so on a case-insensitive disk (macOS) `miss_log = "Routewise/misses.jsonl"` got past it, and so did another Unicode form.
- Fix: `within()` compares as files, using `samefile` on each existing folder on the way, the way the home-folder check does.
- Tests: a symlinked alias inside the project, always run; another letter case, which runs only on a case-insensitive file system (macOS host). The mutant `step == folder` is killed.

Optional 2–5: the `pthread_sigmask` design still had windows where a `KeyboardInterrupt` escaped: in the mask call itself, inside `except`, and in `Popen`. Following the auditor's proposal, these are fixed by design:
- For the whole update, a SIGINT handler only records the press. A child program gets the default handler back, so Ctrl-C still stops `curl`, `tar` or the new install, and their failure leads to "nothing changed" or a rollback.
- A press recorded during the download ends in "interrupted …; nothing changed". A press recorded during the swap counts as an interrupted install (130) and rolls back.
- No `KeyboardInterrupt` is raised anywhere in update, so `no_interrupt` and `swap_and_install` are gone. Tests use a real SIGINT during the download and during the swap.

Nit 6: the release check refuses anything that is not a plain file or folder (a symlink, a pipe, a device), and an unreadable folder stops the run. Tested with a FIFO.

Mutants killed: no press check after the download, no press check after the swap, a symlink-only check, and a path comparison instead of `samefile`.

The Required fix gets one more round, scoped to this fix.

**Review record, round 3 (2026-12-04, `auditor`, scoped to a54983a).**

Required: round 2's `within()` compared each step as written, so a symlink into a *subfolder* of `routewise/` got past it (`AGENTS.md -> routewise/AGENTS.md`, `logs -> routewise/logs`). This was a regression from round 1's `realpath` check.
- Fix: resolve the path first, then compare each existing step with `samefile`. That keeps letter case and Unicode form (round 2) as well as links into subfolders (round 1), and a dangling link no longer raises (Optional 4).
- Tests: a file link and a folder link into the folder, and a dangling link. The mutant without `realpath` is killed.

Optional, all done:
- **2:** an error inside the release check (an unreadable folder) removes `routewise.new` before saying "nothing changed". Tested.
- **3:** a SIGINT the caller ignores (a background job) stays ignored. Tested.

Nit 5, answered: a Ctrl-C before the recording block starts (during `refuse`) or after it ends (while "updated …" prints) gives a traceback, but nothing moves in either window.

The Required fix gets one more round, scoped to `within()`.

**Review record, round 4 (2026-12-04, `auditor`, scoped to `within()`).** No Critical or Required findings, so the review ends here under the stopping rule.

Optional, done:
- `os.path.exists` instead of `Path.exists`, which raises on EACCES in 3.11 but not in 3.14.
- Tests for a dangling link into the folder (refused) and a link loop (neither refused nor an error).
- The whole suite passes on Python 3.11.17 too (`uv run --isolated --python 3.11 --with pytest pytest`: 1368 passed).

Nits, answered as known limits; nothing moves in any of them:
- On Python 3.14, a link into `routewise/` under a folder the user cannot search is not resolved. The user cannot reach that file either.
- A chain of about 500 links gives a `RecursionError` on 3.11, before anything moves; the kernel stops at 40.
- Links can change between `refuse` and the swap. It is the user's own project.

**Follow-up (2026-12-04, from ai-library's review of its backlog B15):** the claim was that `--proto =https` does not cover redirects. Checked against `curl -M` on curl 8.18.0 and by a live run against a local HTTP server that redirects to `ftp://`:
- with no flags, curl follows the redirect to ftp;
- with `--proto =http` alone, with `--proto-redir =http` alone, or with both, curl refuses: `Protocol "ftp" disabled (in redirect)`.

The manual says the same: "Protocols denied by --proto are not overridden by [--proto-redir]". So routewise's `--proto` alone was not a bug. `--proto-redir =https` is added anyway, to make the intent visible and match ai-library; both flags date from curl 7.20.2. The test pins both flags.


## Task 6: docs

**Description:** README: the guarded install line (its `curl` gains `--proto =https --proto-redir =https`, as `update`'s does), failure notes (`rmdir`, `rm -r`, `File exists`), the `git archive` local-clone line, the `uv` fallback, "Updating" as `routewise/update <version>` with rollback notes and the one-time note for 0.4.x and older, the command table with `uninstall`, the stand-ins section and "Safety" (`.git` refusal). ADOPT.md step 1 (uv). CHANGELOG `## Unreleased` lines. SPEC fold-in: Objective item 5, Tech Stack (POSIX `sh`), Commands, Project Structure, Safety rule S9's home check. `tests/test_release.py`: every `routewise/update X.Y.Z` in the README equals `version`, and the install line holds the `[ -f routewise/install ]` guard.

**Acceptance criteria:**
- [x] No `--uninstall` and no `rm -rf routewise` chain left outside CHANGELOG history and the one-time 0.4.x note.
- [x] The R4 test checks the update example's version and the guard.
- [x] `make check` green; `make self` writes nothing.

**Verification:** `uv run pytest tests/test_release.py`; `rg -n -- '--uninstall' README.md ADOPT.md SPEC.md lib`; `make check`.

**Done:** README, ADOPT.md, CHANGELOG and the SPEC fold-in edited; three tests in `tests/test_release.py` (https-only flags and guard, update example at the current version, no `--uninstall` in shipped docs). SPEC.md keeps `--uninstall` only in the records of earlier releases (R4–R14, their criteria, R15's own text). `make check`: 1371 passed, 1 skipped; self-install no drift.

**Dependencies:** Task 5. **Files:** `README.md`, `ADOPT.md`, `CHANGELOG.md`, `SPEC.md`, `tests/test_release.py`. **Scope:** M.

## Checkpoint C: complete

- [x] Criterion 20 met item by item:
  - shells: `test_entry.py::test_help_works_under_each_posix_shell`, `test_install_check_miss_log_and_uninstall_run_under_each_posix_shell`; `update` under each shell via its `--help` row.
  - old python3 → uv / hint: `test_an_old_python3_falls_back_to_uv`, `test_without_python_3_11_or_uv_it_exits_2_with_a_hint`.
  - `--uninstall` usage error: `test_install_no_longer_takes_uninstall`; uninstall bytes = 0.4.0: `test_release.py::test_install_and_uninstall_write_exactly_what_0_4_0_wrote` (added at this checkpoint; killed by a one-line template mutant).
  - clone / self-install / home: `test_s9_a_clone_refuses_the_default_root`, `test_self_install_*`, `test_s9_home_given_another_way_is_still_the_home_folder`, `test_s9_the_home_folder_reached_through_a_symlink_is_refused`.
  - update success and failures: `test_update.py` (swap, no token, kept files; failing/empty/cut-short download, no install, failed and unstartable install, leftovers, clone, symlink, self-install, bad version).
  - archive: `test_a_release_archive_ships_exactly_the_runtime_files`; README versions: `test_the_readme_installs_the_current_version`, `test_the_readme_updates_with_the_update_command_at_the_current_version`.
  - generated files = 0.4.0: the parity test above.
- [x] `git archive HEAD` holds `install`, `uninstall`, `update`, `lib/run.sh`; nothing else new.
- [x] `reviewer` on the doc diff. Round 1 (d594381): Required 1, submodule: agents' generated `miss-log add` has no `--project`, so a submodule refuses it (decision 7). Answered in README and CHANGELOG (prefer the release archive); relaxing the rule for submodules is left to the maintainer. Required 2, SPEC R15 prose out of step with the code (`-S`, `--no-config`, `--proto` flags, `lib/run.sh` and S5 checks, the kept-file refusal, rollback hint without `--project`): fixed. Required 3, `AGENTS.md` "bash wrappers": fixed. Optional 4 (self-install refusal, `.git` refuses `update` even with `--project`), 5 (update needs a 0.5.0+ target), 6 (one-time chain has no checks), 7 (`File exists` wording): fixed in README. Nit 8 (SPEC test strategy): fixed. Mutation: the one-time chain had no test; `test_the_one_time_update_from_0_4_fetches_over_https_and_checks_before_deleting` added and killed by removing its guard.
- [x] Round 2 (9247884, scoped to the round-1 fixes): no Critical or Required; approved. Optional 1, a 0.4.x target got "has no install script": the message now says `is not a release update can install (it has no install or lib/run.sh; update needs 0.5.0 or newer)` (tests first; SPEC and CHANGELOG say so). Optional 2: the 0.4.0 parity test skips in a clone without the tag. Optional 4: README names both fragments. Optional 3 and the Nit (parity test scope, text-level chain test): answered, kept as they are. Mutations 2 and 3 (guard, `--proto-redir` dropped from the one-time chain) both fail the chain test. Checkpoint C closed.

## Task 7: a submodule runs with the default root

**Description:** `paths.not_a_clone(home)` keeps refusing any `.git` except a submodule of `home.parent`: `home/.git` a regular file (lstat), at most 4 KiB, exactly one line `gitdir: <path>` (UTF-8, trailing newline allowed); `<path>` resolved from `home` (relative or absolute) with `os.path.realpath`; the root's git dir is `home.parent/.git` if a folder, else the `gitdir:` of that file read by the same parser (no further hops); accept only when the resolved gitdir is strictly inside `realpath(rootgit)/modules`, compared by path parts after realpath (not by string prefix). Any read or parse error refuses with the clone message. `update.refuse` is unchanged.

**Acceptance criteria:**
- [x] A real `git submodule add` of a routewise copy at a project root: `routewise/install`, `routewise/bin/miss-log add`, `routewise/install --check` and `routewise/uninstall` run with no `--project` (skipped when `git` is missing); `routewise/update` still refuses.
- [x] Hand-made cases refused with the clone message and nothing written: worktree gitdir, gitdir outside `modules/`, gitdir equal to `modules/`, `modules/../x` escape, symlinked `.git`, empty, two-line, oversized, non-UTF-8 and unreadable `.git` file, root without `.git`, `.git` folder (as before). Accepted: root `.git` as a file whose gitdir holds `modules/routewise`.
- [x] Mutants: drop the `modules` part, compare with string `startswith`, follow a `.git` symlink: each fails a test.

**Verification:** `uv run pytest tests/test_paths.py tests/test_install.py -k "clone or submodule"`; `make check`.

**Done:** `paths.gitdir_of` and `paths.is_submodule_of_parent`; 26 unit cases in `tests/test_paths.py` (every refused gitdir names an existing folder, so only the `modules/` rule refuses it) and a real `git submodule add` end to end in `tests/test_install.py`. Mutants killed: no `modules` part, string prefix, `os.stat` (follows a link), `modules/` itself accepted, `normpath` for `realpath`, no size limit, several lines. `make check`: 1400 passed, 1 skipped.

**Dependencies:** Checkpoint C. **Files:** `lib/paths.py`, `tests/test_paths.py`, `tests/test_install.py`. **Scope:** S.

## Task 8: submodule docs

**Description:** README: the submodule note says it runs as usual (update with git); Safety's `.git` bullet names the submodule exception. CHANGELOG: replace the submodule sentence and the "agents' miss-log calls are refused" limit. SPEC: decision 7 fold-in already written in Define; `(draft, awaiting approval)` dropped once approved. ai-library backlog text for the maintainer.

**Acceptance criteria:**
- [x] No doc says a submodule needs `--project` or that its miss-log calls are refused.
- [x] `make check` green.

**Done:** README (install step 1, Safety), CHANGELOG, SPEC S9; `test_no_doc_says_a_submodule_needs_project_or_loses_its_miss_log`. `make check`: 1401 passed, 1 skipped.

**Dependencies:** Task 7. **Files:** `README.md`, `CHANGELOG.md`, `SPEC.md`. **Scope:** XS.

## Checkpoint D

- [x] `auditor` on Tasks 7–8 (S9); `reviewer` on the doc diff; stopping rule.
  - `reviewer` (10d35aa + dd9a6e8 SPEC): approve, no Critical or Required. Optional 1 (SPEC: gitdir must exist; a `.git` symlink at the root), 2 (criterion 20 lists every tested case), 3 (decision 7's original paragraph marked superseded): fixed. Nit 4: Ship step now says the release notes carry the submodule line. Nit 5 (the stale-phrase test matches three exact strings): answered, kept; the docs were rewritten, not reworded.
  - `auditor` (f09d39f): goal met: the gitdir only accepts or refuses, the root is always the folder's parent, and `holds`, the home check and `inside` still run after acceptance. Required 1 (no test for a symlinked superproject `.git`) and 2 (no test for a gitdir naming a missing folder): tests added; mutants `os.stat` for `os.lstat` and no `isdir` now fail. Optional 1 (lstat/getsize/read race, `/dev/zero` or FIFO): `read_gitfile` reads through one `O_NOFOLLOW|O_NONBLOCK` descriptor, `fstat` then a bounded `read`; tests for an empty and a filled FIFO; mutants no `O_NOFOLLOW`, no `S_ISREG` (killed by the filled FIFO), no size limit all fail. Optional 2 (a worktree of the submodule is accepted): kept, documented in SPEC and docstring, tested. Nit 3 (`Path.is_dir` raises on 3.11; `lstat` race): `os.path.isdir`, every `OSError` refuses; tested, mutant fails. Nit 4 (`.git` in a downloaded release): `download` refuses it, tests for a file and a folder. Brief correction noted: miss-log runs no R12 check, as before. `make check`: 1409 passed, 1 skipped.
  - `auditor` round 2 (f74e279, scoped): no Critical or Required; rounds end. Optional 1 (a short read let a file over the limit through): `fstat` size checked against the limit and the read must return the whole file; tests for a short read and a file of exactly 4096 bytes; mutants `>=` and the old length check fail. Optional 3: a `.git` symlink in a release gets the `.git` message, tested. Nit 4 (NUL byte made `realpath` raise ValueError): caught, tested, mutant fails. Nit 5: the monkeypatched `isdir` test replaced by the NUL-byte case. Optional 2 (dropping `O_NONBLOCK` would hang the FIFO test, no per-test timeout): answered, kept; a timeout plugin is a new dev dependency. Pre-existing `os.path.lexists` returning False on EACCES in `not_a_clone`: known limit, answered (running the folder's own scripts needs search permission on it, which lets `lstat` work).

- [x] Ship (on the maintainer's go) The release notes carry the submodule line (decision 7).: 0.5.0 in `pyproject.toml` and the README, dated CHANGELOG, `tasks/release-0.5.0.md` checked by `reviewer`, local tag on request, publish commands; then the live check after the push.
  - Maintainer's go 2026-12-04 ("ship, and tag it locally, then let's release"). 0.5.0 in `pyproject.toml`, `uv.lock` and the README; CHANGELOG dated 2026-12-04; `tasks/release-0.5.0.md` written. Live check: a v0.4.0 project with a miss-log entry, the one-time chain run with this tree (`git archive`), `routewise/install` printed `routewise: nothing to change`; `uninstall` kept `routewise.toml` and the log.
  - `reviewer` on the notes: approve, no Critical or Required. Optional 1 (opening line said "the old update command"), 2 (README one-time precheck missed submodules), 3 ("install line" same as ai-library not checkable here): fixed. Nit 1 (a leftover `routewise.new/` stops the chain on retry): a line added. Nit 2 (`--no-config`, `-B`, ADOPT's `uv` left to the CHANGELOG): kept; the notes link it.
  - Annotated tag `v0.5.0` made locally; the maintainer pushes and publishes. After the push: `curl -fsSI` on the archive, then a live `routewise/update 0.5.0` on a 0.5.0 project.
