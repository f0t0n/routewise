# Implementation Plan: one command per verb, as ai-library does it (R15), release 0.5.0

Spec: [SPEC.md](../SPEC.md), R15, success criterion 20 (approved 2026-12-04 with every proposed answer; assumptions N–Q hold). Tasks: [todo.md](todo.md). Earlier plans: [done/](done/). Reference: ai-library v0.2.0 (`install`, `uninstall`, `update`, `lib/run.sh`, `lib/install.py`, `lib/update.py`, `tests/test_update*.py`, `tests/test_entry.py`), a copy kept outside the repo for the build.

## Overview

routewise gets ai-library's command set and installer UX: `routewise/install` (keeps `--check`), `routewise/uninstall`, `routewise/update X.Y.Z`, all POSIX `sh` wrappers around one `lib/run.sh` that finds Python 3.11+ (falling back to `uv`), and `bin/miss-log` through the same finder. `update` downloads the public release archive with `curl`, swaps it in, runs the new install as a child, and rolls back on failure. The root rule gains ai-library's `.git` refusal and its home-folder detection. Nothing routewise writes into a project changes.

## Architecture decisions

- **One dispatcher, two Python entry points.** `lib/run.sh <command> <args>` maps `install|uninstall|update` to `lib/install.py <command>` and `miss-log` to `lib/miss_log.py`; anything else exits 2. The entry scripts only check `lib/run.sh` exists and `exec` it with their own name. `bin/miss-log` passes `miss-log` and lives one folder deeper, so it reaches `../lib/run.sh`.
- **`lib/install.py` takes the command first**, like ai-library's: `main(argv, command)`, one argparse parser per command with its own description and examples. `--uninstall` simply no longer exists, so argparse refuses it (exit 2). `--check` belongs to `install` only. `build_plan(root, uninstall)` keeps its shape; only the CLI changes, so the generated files and their tests stay as they are.
- **Root rules stay in `lib/paths.py`.** A new `not_a_clone(home, project_given)` sits next to `holds` and `not_a_repo` and runs before them. `is_home_or_above` takes ai-library's three homes (`$HOME`, `pwd`, `$SUDO_USER`) and compares with `os.path.samestat`; an empty or relative `$HOME` raises `PathError`. `bin/miss-log` shares `holds`, so it gets the hardened home check too; the `.git` check is called by `lib/install.py` only.
- **`lib/update.py` is ai-library's minus the token:** `version_arg`, `fetch` (curl piped into tar, no stdin token, `curl -q -fsSL --connect-timeout 30 --max-time 600`), `download`, `swap`, `run_install`, `roll_back`, `update`. Error class `UpdateError`, printed with the `routewise: ` prefix (R6). The self-install root refusal is new in routewise (ai-library has no self-install).
- **Tests fake the network.** A `curl` stub on `PATH` (a small `sh` script in the test's tmp folder) writes a tarball built from the test's routewise copy with `git archive`-like content (a `tarfile` built in Python is enough: the stub `cat`s it), or fails, or writes an empty stream. The new release under test is the same copy with a marker change, so a test can tell old from new.
- **Shell matrix by parametrisation:** `dash`, `bash`, `zsh --emulate sh` and `/bin/sh` run each entry script with `--help` and one real run; a missing shell skips its case (all four exist in the VM; on the macOS host `dash` may be missing).

## Task list

### Phase 1: commands and the Python finder
- [x] Task 1: `lib/run.sh`, and `install` and `bin/miss-log` as POSIX `sh` through it
- [x] Task 2: `routewise/uninstall`; `--uninstall` gone; per-command help
- [x] Task 3: root hardening (`.git` without `--project`; home folder as in ai-library)

### Checkpoint A (after Tasks 1–3)
- [x] `make check` green; `make self` shows no drift
- [x] `reviewer` on Tasks 1–3, `auditor` on Task 3 (S9); stopping rule
- [x] Maintainer reviews before Phase 2

### Phase 2: update
- [x] Task 4: `routewise/update`: argument, refusals and download (failure changes nothing)
- [x] Task 5: `routewise/update`: swap, child install, rollback, success

### Checkpoint B (after Tasks 4–5)
- [ ] `make check` green
- [ ] `reviewer` and `auditor` on Tasks 4–5 (S1, S2, S5: moves and deletes folders in the project); stopping rule
- [ ] Maintainer reviews before Phase 3

### Phase 3: docs
- [x] Task 6: README, ADOPT.md, AGENTS.md, CHANGELOG, SPEC fold-in, R4 test for `update`

### Checkpoint C: complete
- [x] Criterion 20 met item by item; `make check` green; `git archive HEAD` holds `uninstall` and `update`
- [x] `reviewer` on the doc diff
### Phase 4: submodule (decision 7 reversed, 2026-12-04)
- [x] Task 7: `paths.not_a_clone` accepts a submodule of the folder above; tests, including a real `git submodule add`
- [ ] Task 8: README, CHANGELOG, SPEC decision 7 fold-in; release notes mention it

### Checkpoint D
- [ ] `make check` green; `auditor` on Tasks 7–8 (S9); `reviewer` on the doc diff; stopping rule

### Ship
- [ ] Ship: version 0.5.0, dated CHANGELOG, `tasks/release-0.5.0.md` (with the one-time old chain from 0.4.x) checked by `reviewer`, tag on request, publish commands for the maintainer; after the push, a live check by hand: a 0.4.0 project moved to 0.5.0 with the old chain, then `routewise/update 0.5.0` on it

## Risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| `update` deletes the wrong folder (the project's own files in a self-install, a symlink target, a leftover from a stopped run) | High | Every refusal runs before the download, each has a test that checks every file byte-identical; `auditor` at Checkpoint B. |
| A bad release's install leaves the project half updated | Med | Rollback puts the old folder back and the message always names `routewise/install` (with `--project` when needed); a test checks the hint and that re-running it restores the files. |
| `bin/miss-log` changes behaviour through the shared root code | Low | Only the hardened home check reaches it (through `holds`, which S9 wants); the `.git` check is called from `lib/install.py` only, as R15 scopes it. Existing miss-log tests stay green; one new test runs it under `dash`. |
| `sh` portability (dash lacks `pipefail`, `[[ ]]`, `${BASH_SOURCE}`) | Med | Port ai-library's scripts as they are (already checked under dash, bash, zsh, `/bin/sh` on macOS); shellcheck with `#!/bin/sh`; the shell matrix test. |
| macOS host differences (bsdtar, `/bin/sh` is bash in sh mode, `dash` absent) | Low | ai-library already verified its scripts on the host; the shell test skips a missing shell; the maintainer runs `make test` on the host before tagging, as before. |
| Older projects (0.4.x) cannot reach `update` | Low | The release notes give the old chain once; the README note says so. |

## Open questions

- Decision 7 reversal: a submodule below the project root (`deep/routewise`) stays refused without `--project`, as routewise must sit at the root (S9). Decided 2026-12-04: kept out.

None: all six R15 questions were answered on 2026-12-04.
