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
- [ ] `AGENTS.md` says the above; the delegation block (generated) is untouched.
- [ ] A test fails when `.gitignore` lacks `/tmp/`.
- [ ] `SPEC.md` Ship row matches (the agent hands over the publish script).

**Verification:** `make check` (no `make self` drift).

**Dependencies:** none. **Files:** `AGENTS.md`, `.gitignore`, `SPEC.md`, `tests/test_release.py`. **Scope:** XS.

## Checkpoint A: after Tasks 1–3

- [ ] `make check` green; `make self` no drift.
- [ ] `reviewer` on the whole change; `auditor` on Task 1. Findings fixed or answered under the stopping rule; record below.
- [ ] Maintainer reviews before Ship.

## Ship

- [ ] `pyproject.toml`, `uv.lock` and README install block at 0.5.1; `CHANGELOG.md` "Unreleased" becomes `## 0.5.1 (date)`.
- [ ] `tasks/release-0.5.1.md` (for users: what changed, `routewise/update 0.5.1`), checked by `reviewer`; archive contents checked (R1).
- [ ] Commit `build: release 0.5.1`; tag `v0.5.1` on request.
- [ ] `tmp/publish-0.5.1.sh`: push main and tag, `gh release create`, then a live check in a throwaway project in zsh: 0.5.0 → `routewise/update 0.5.1`, the submodule refusal message, the archive README quoted; logs to `tmp/output.txt`.
