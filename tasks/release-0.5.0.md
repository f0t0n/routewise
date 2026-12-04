routewise now has one command per job: `routewise/install`, `routewise/uninstall` and `routewise/update`, the same commands as ai-library, so every installable project of ours works the same way. What routewise writes into your project does not change: after the update, your agent files, delegation block and `ROUTING-BINDING.md` are byte for byte what 0.4.0 wrote. Updating to this version needs the by-hand replace in "Update" once; after that, `routewise/update` does it.

## New

- **`routewise/update X.Y.Z`** moves the project to release `vX.Y.Z` in one command:
  - It downloads the release from GitHub over HTTPS only, into `routewise.new/`, moves the current folder aside to `routewise.old/`, puts the new one in place and runs its `install`.
  - If anything fails, or you press Ctrl-C, the previous folder comes back and the message says what happened. A failed download changes nothing. If the new install stopped partway, the message tells you to run `routewise/install`, which puts the old release's files back.
  - It refuses to start, and says why, when `routewise/` is a git clone or submodule (update those with git) or a symlink; when routewise is installed on its own folder; when `routewise.toml` keeps the miss log or an instruction file inside `routewise/`, which the update would delete; when a `routewise.new/` or `routewise.old/` is left from an update that stopped; and when the release is older than 0.5.0 or holds a symlink or a `.git`.
  - No token is read or sent: the repo is public.
- **No `bash` needed, and `uv` as a fallback.** The entry scripts are plain POSIX `sh`. They run Python 3.11 or newer as `python3`; when `python3` is older or missing and [uv](https://docs.astral.sh/uv/) is installed, they run through `uv`, which may download a Python and says so. With neither, they exit 2 with a hint. Python runs isolated (`-E -s -S`), so `PYTHONPATH`, user site-packages or a venv's `.pth` files cannot replace a module routewise uses.

## Changed

- **Breaking: `routewise/install --uninstall` is now `routewise/uninstall`.** The old flag exits 2 as a usage error. Uninstall removes and keeps the same files as before (`routewise.toml` and the miss log stay). Each command has its own `--help` with examples; `--check` stays on `install`.
- **A routewise folder that is a git clone refuses to run `install`, `uninstall` or `bin/miss-log` without `--project`,** because the folder above a clone is not a project. Before, a bare `./install` in a clone wrote into the folder above it. In a clone of this repo, run `./install --project .`.
- **A git submodule works as before.** routewise reads the submodule's `.git` file and accepts it when it points into your project's own git folder (under `modules/`); a worktree or any other `.git` is still refused. Your agents' `routewise/bin/miss-log add …` calls run as usual. Update a submodule with git, not `routewise/update`.
- **The home-folder check is stricter.** It also guards your account's home (from the password database) and, under `sudo`, the invoking user's home, compares folders as files (a symlink or another letter case is still the same folder), and refuses an empty or relative `$HOME`.
- **The README's install line** fetches over HTTPS only, runs `routewise/install` only when the download left one, and has a `git archive` alternative for a machine without GitHub access.

## Update

0.4.x has no `update` command, so replace the folder by hand this once. First check two things the old command does not: `routewise.toml` keeps no miss log or instruction file inside `routewise/` (the `rm -rf` would delete it), and `routewise/` is a plain folder, not a git clone, submodule or symlink (update a submodule with git: `git -C routewise fetch --tags && git -C routewise checkout v0.5.0`, then `routewise/install`, and commit the new submodule commit). Then, from the project root:

```sh
v=0.5.0
mkdir routewise.new && curl -fsSL --proto '=https' --proto-redir '=https' "https://github.com/f0t0n/routewise/archive/refs/tags/v$v.tar.gz" | tar -xz --strip-components=1 -C routewise.new && [ -f routewise.new/install ] && rm -rf routewise && mv routewise.new routewise && routewise/install
```

If the chain stops (a failed download leaves an empty `routewise.new/`), delete `routewise.new/` and run it again. The install should print `routewise: nothing to change`: no generated file differs from 0.4.0's. Commit `routewise/`. No new agent session is needed. If a script or CI job of yours calls `routewise/install --uninstall`, change it to `routewise/uninstall`.

From now on, update with:

```sh
routewise/update X.Y.Z   # the release you want, for example the next one
```

Full list: [CHANGELOG](https://github.com/f0t0n/routewise/blob/v0.5.0/CHANGELOG.md).
