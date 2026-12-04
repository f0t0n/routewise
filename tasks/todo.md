# Tasks: patch 0.5.1 (R16)

Plan: [plan.md](plan.md). Spec: SPEC.md R16, criterion 21.

## Task 1: `update` in a submodule names the git commands

**Description:** `lib/update.refuse` takes the asked version; when the folder holds `.git` and `paths.is_submodule_of_parent(folder)` is true, the message is R16's submodule text with `git -C <folder> fetch --tags && git -C <folder> checkout vX.Y.Z`; otherwise 0.5.0's clone text. Refusal, exit code and timing (before any download) do not change.

**Acceptance criteria:**
- [x] A real `git submodule add` (skipped without `git`) and a hand-made submodule `.git` file: `update 0.5.1` exits 2 with the exact R16 message naming `v0.5.1`, before any curl call, every file byte-identical.
- [x] A folder path with a space is shell-quoted in the message.
- [x] A `.git` folder, a worktree `.git` file, a malformed `.git` file and a `.git` symlink keep 0.5.0's clone message.
- [x] README "Updating" and `CHANGELOG.md` "Unreleased" say a submodule's refusal names the git commands.

**Verification:** failing tests first; `uv run pytest tests/test_update.py tests/test_install.py -k "submodule or clone or git"`; mutation: drop the submodule branch, then always take it; `make check`.

Mutations, all killed: never the submodule branch, always it, no `shlex.quote`, a fixed version.

**Dependencies:** none. **Files:** `lib/update.py`, `tests/test_update.py`, `tests/test_install.py`, `README.md`, `CHANGELOG.md`. **Scope:** S.

## Task 2: the README in the release archive is zsh-safe

**Description:** A test reads `README.md` from `git archive HEAD` and asserts the quoted `--proto '=https' --proto-redir '=https'`, no unquoted `--proto =https`, and that its pasted lines pass the existing shell-matrix check. Passes on HEAD already; it must fail on `v0.5.0`'s archive (checked by hand once, recorded below).

**Acceptance criteria:**
- [x] The test passes on HEAD and fails when pointed at `v0.5.0` (checked 2026-12-04: `--proto =https` found in `v0.5.0:README.md`, and zsh stops with `zsh:1: https not found`).

**Verification:** `uv run pytest tests/test_release.py`; `make check`.

**Dependencies:** none. **Files:** `tests/test_release.py`. **Scope:** XS.

## Task 3: host steps as a script; `/tmp/` ignored

**Description:** `AGENTS.md` Workflow step 6 and "Publishing a release" say the agent writes `tmp/publish-<v>.sh` (POSIX `sh`, `chmod +x`, shellcheck, each command, output and exit code to `tmp/output.txt`, PASS/FAIL and a summary, non-zero on failure, cleanup on exit), says what it does, the maintainer runs it, the agent reads the log; same for any host-only step. The command list stays as what the script runs. Root `.gitignore` gains `/tmp/`.

**Acceptance criteria:**
- [x] `AGENTS.md` says the above; the delegation block (generated) is untouched.
- [x] A test fails when `.gitignore` lacks `/tmp/`.
- [x] `SPEC.md` Ship row matches (the agent hands over the publish script).

**Verification:** `make check` (no `make self` drift).

**Dependencies:** none. **Files:** `AGENTS.md`, `.gitignore`, `SPEC.md`, `tests/test_release.py`. **Scope:** XS.

## Checkpoint A: after Tasks 1–3

- [x] `make check` green; `make self` no drift.
- [x] `reviewer` on the whole change; `auditor` on Task 1. Findings fixed or answered under the stopping rule; record below.
- [x] Maintainer reviews before Ship (approved 2026-12-04).

**Review record, round 1 (2026-12-04).**

`reviewer`: approve, no Critical or Required. Optional and Nits, all done:
- The archive test reads `README.md` out of the `git archive` tar, not `git show`.
- The real-submodule test checks every file byte-identical around the refused update.
- SPEC says how the install command is spelled; AGENTS.md's by-hand publishing keeps the `curl` check; `CLONE` defined before its first use.
- Its mutations (no `not`, no `shlex.quote`, no `v`) are killed.

`auditor` on Task 1: one Required, fixed.
- **R1:** `then {folder.name}/install` was not quoted; a submodule named `rw$(…)` in a project's `.gitmodules` made the pasted line run it. Now the absolute `<folder>/install`, shell-quoted (also answers Optional 1: the line works pasted from any folder). Test: a space in the project, `$(…)` and a backtick in the name, the install part run by `sh` from another folder runs that file and nothing else. Mutations (the bare name; the absolute path unquoted) killed.
- Optional 2, done: a FIFO, an unreadable and an oversized `.git` keep the clone message, exit 2, no curl call.
- Nit 3 (a `gitdir:` target is `stat`ed with `--project`, as `not_a_clone` does without it) and Nit 4 (the leading folder path printed raw, as in every other `update` message): answered, no change; gaps 0.5.0 also had.


**Review record, round 2 (2026-12-04).** `auditor` on the fix: no Critical or Required; every part of the line checked safe to paste in sh, bash and zsh (zsh `=`, `~`, globs, `rc_quotes`, `magic_equal_subst`; history expansion in interactive bash and zsh). Optional and Nit, done: the paste test runs under sh, bash and `zsh -f` with names holding `'`, `!!`, `~`, `*[x]` and a plain name, the install echoes a token so the test proves that very file ran, and the git part is compared with `shlex.quote` (both branches). Nit (C1 controls and bidi characters in a `.gitmodules` name reach the terminal raw): answered, no change; the same class as the raw folder path, and the pasted text stays quoted. Review closed under the stopping rule.

## Ship

- [x] `pyproject.toml`, `uv.lock` and README install block at 0.5.1; `CHANGELOG.md` "Unreleased" becomes `## 0.5.1 (date)`.
- [x] `tasks/release-0.5.1.md` (for users: what changed, `routewise/update 0.5.1`), checked by `reviewer`; archive contents checked (R1).
- [x] Commit `build: release 0.5.1`; tag `v0.5.1`.
- [x] `tmp/publish-0.5.1.sh`: push main and tag, `gh release create`, then a live check in a throwaway project in zsh: 0.5.0 → `routewise/update 0.5.1`, the submodule refusal message, the archive README quoted; logs to `tmp/output.txt`.

**Release notes check (2026-12-04).** `reviewer`: approve, no Critical or Required. Optional: the claim that the 0.5.0 notes on GitHub were fixed is confirmed by the zsh-fix publish run (8/8, release body holds the quoted line); "nothing to change" narrowed to an up-to-date 0.5.0 project. Nit: the CHANGELOG uses the message's "commit the new submodule commit". Archive top level checked: `ADOPT.md CHANGELOG.md LICENSE README.md bin harness.toml install lib roles spec templates uninstall update`.
