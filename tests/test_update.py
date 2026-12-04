"""`routewise/update X.Y.Z` (spec R15, Update; success criterion 20).

Each test starts from a project with routewise installed (`conftest.project`, then `install`). A
stub `curl` first on PATH records its arguments and serves a tarball shaped like GitHub's archive
(one top folder, `routewise-<version>/`), or fails, or sends nothing. `tar`, the entry scripts
and the new release's `install` are the real ones. Nothing touches the network.
"""

import os
import shlex
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path
from types import SimpleNamespace

import pytest
import update as updater
from conftest import COPY, SHIPPED_DOCS

VERSION = "0.5.0"
URL = f"https://github.com/f0t0n/routewise/archive/refs/tags/v{VERSION}.tar.gz"
CURL_ARGS = [
    "-q",
    "-fsSL",
    "--proto",
    "=https",
    "--proto-redir",
    "=https",
    "--connect-timeout",
    "30",
    "--max-time",
    "600",
    URL,
]
NEW_LINE = "A line only the new release has."
# Records its arguments next to itself, then serves $STUB_TARBALL (if set) and exits with
# $STUB_CURL_EXIT (default 0).
CURL = f"""#!{sys.executable}
import os, sys
here = os.path.dirname(os.path.abspath(sys.argv[0]))
with open(os.path.join(here, "curl.args"), "w") as out:
    out.write("\\n".join(sys.argv[1:]))
if os.environ.get("STUB_TARBALL"):
    with open(os.environ["STUB_TARBALL"], "rb") as src:
        sys.stdout.buffer.write(src.read())
sys.exit(int(os.environ.get("STUB_CURL_EXIT", "0")))
"""


def snapshot(root: Path) -> dict[str, bytes | str | None]:
    """Every path under `root`: a file's bytes, a link's target, None for a folder."""
    found: dict[str, bytes | str | None] = {}
    for path in sorted(root.rglob("*")):
        key = path.relative_to(root).as_posix()
        if path.is_symlink():
            found[key] = os.readlink(path)
        elif path.is_file():
            found[key] = path.read_bytes()
        else:
            found[key] = None
    return found


def next_release(tmp_path: Path, project: Path) -> Path:
    """The next release: today's routewise files, with one line added to a role and a marker
    file, so a test can tell it from the installed one."""
    folder = tmp_path / "next" / f"routewise-{VERSION}"
    current = project / "routewise"
    for name in (*COPY, *SHIPPED_DOCS):
        source = current / name if (current / name).exists() else Path(__file__).parents[1] / name
        if source.is_dir():
            shutil.copytree(source, folder / name)
        else:
            folder.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, folder / name)
    role = folder / "roles" / "explore.md"
    role.write_text(role.read_text() + f"\n{NEW_LINE}\n")
    (folder / "NEXT-RELEASE").write_text("next\n")
    return folder


def pack(folder: Path) -> Path:
    archive = folder.parent / f"{folder.name}.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        tar.add(folder, arcname=folder.name)
    return archive


@pytest.fixture
def old(project: Path, tmp_path: Path) -> SimpleNamespace:
    """routewise installed in `project`, the stub `curl` on PATH, and the next release ready."""
    home = tmp_path / "home"
    home.mkdir()
    stubs = tmp_path / "stubs"
    stubs.mkdir()
    (stubs / "curl").write_text(CURL)
    (stubs / "curl").chmod(0o755)
    env = {
        **{k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "STUB_"))},
        "HOME": str(home),
        "PATH": f"{stubs}{os.pathsep}{os.environ['PATH']}",
    }
    ns = SimpleNamespace(project=project, stubs=stubs, env=env, home=home)
    assert command(ns, "install").returncode == 0
    ns.release = next_release(tmp_path, project)
    return ns


def command(
    old: SimpleNamespace, name: str, *args: str, **env: str
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(old.project / "routewise" / name), *args],
        capture_output=True,
        text=True,
        check=False,
        cwd=old.project,
        env={**old.env, **env},
    )


def serve(old: SimpleNamespace, **env: str) -> subprocess.CompletedProcess[str]:
    """`routewise/update VERSION` with the next release served."""
    return command(old, "update", VERSION, STUB_TARBALL=str(pack(old.release)), **env)


def curl_called(old: SimpleNamespace) -> list[str] | None:
    args = old.stubs / "curl.args"
    return args.read_text().split("\n") if args.exists() else None


def leftovers(old: SimpleNamespace) -> list[str]:
    return sorted(
        p.name for p in old.project.iterdir() if p.name in ("routewise.new", "routewise.old")
    )


# --- a good update -------------------------------------------------------------------------


def test_an_update_swaps_in_the_release_and_installs_it(old: SimpleNamespace):
    result = serve(old)

    assert result.returncode == 0, result.stderr
    assert result.stdout.rstrip().endswith(f"routewise: updated routewise/ to v{VERSION}")
    assert (old.project / "routewise" / "NEXT-RELEASE").is_file()
    assert NEW_LINE in (old.project / ".claude" / "agents" / "explore.md").read_text()
    assert leftovers(old) == []
    assert curl_called(old) == CURL_ARGS
    assert command(old, "install", "--check").returncode == 0


def test_an_update_sends_no_token(old: SimpleNamespace):
    result = serve(old, GITHUB_TOKEN="ghp_should_never_be_sent_000000000000000")

    assert result.returncode == 0, result.stderr
    assert not any("Authorization" in arg or "ghp_" in arg for arg in curl_called(old) or [])


def test_an_update_keeps_the_projects_own_files(old: SimpleNamespace):
    settings = (old.project / "routewise.toml").read_bytes()
    log = (old.project / "logs" / "delegation-misses.jsonl").read_bytes()

    assert serve(old).returncode == 0

    assert (old.project / "routewise.toml").read_bytes() == settings
    assert (old.project / "logs" / "delegation-misses.jsonl").read_bytes() == log


# --- refused before any download -----------------------------------------------------------


@pytest.mark.parametrize("version", ["1.2", "v0.5.0", "0.5.0x", "0.5.0 ", "0.5", "a.b.c"])
def test_a_version_that_is_not_x_y_z_is_a_usage_error(old: SimpleNamespace, version: str):
    before = snapshot(old.project)

    result = command(old, "update", version)

    assert result.returncode == 2
    assert "usage: routewise/update" in result.stderr
    assert snapshot(old.project) == before
    assert curl_called(old) is None


CLONE = "is a clone of the routewise repo; update it with git"


def refused(old: SimpleNamespace, message: str, *args: str) -> None:
    before = snapshot(old.project)

    result = command(old, "update", VERSION, *args, STUB_TARBALL=str(pack(old.release)))

    assert result.returncode == 2, result.stdout
    assert result.stderr.startswith("routewise: ")
    assert message in result.stderr
    assert snapshot(old.project) == before
    assert curl_called(old) is None


def test_a_clone_is_refused(old: SimpleNamespace):
    (old.project / "routewise" / ".git").mkdir()

    refused(old, CLONE, "--project", str(old.project))


def submodule_message(folder: Path, version: str) -> str:
    return (
        f"routewise: {folder} is a git submodule; update it with git: git -C {folder} fetch "
        f"--tags && git -C {folder} checkout v{version}, then {folder}/install, and commit the "
        "new submodule commit"
    )


def test_a_submodule_is_refused_with_the_git_commands(old: SimpleNamespace):
    # what `git submodule add` writes (spec R16): the project's git dir holds the submodule's
    (old.project / ".git" / "modules" / "routewise").mkdir(parents=True)
    (old.project / "routewise" / ".git").write_text("gitdir: ../.git/modules/routewise\n")

    refused(old, submodule_message(old.project / "routewise", VERSION))
    refused(old, submodule_message(old.project / "routewise", VERSION), "--project", ".")


@pytest.mark.parametrize(
    "kind",
    ["folder", "worktree", "malformed", "symlink", "elsewhere", "fifo", "unreadable", "oversized"],
)
def test_any_other_git_keeps_the_clone_message(old: SimpleNamespace, kind: str):
    git = old.project / "routewise" / ".git"
    (old.project / ".git" / "modules" / "routewise").mkdir(parents=True)
    (old.project / ".git" / "worktrees" / "w").mkdir(parents=True)
    if kind == "folder":
        git.mkdir()
    elif kind == "worktree":
        git.write_text("gitdir: ../.git/worktrees/w\n")
    elif kind == "malformed":
        git.write_text("gitdir ../.git/modules/routewise\n")
    elif kind == "symlink":
        (old.project / "sub.git").write_text("gitdir: .git/modules/routewise\n")
        git.symlink_to(old.project / "sub.git")
    elif kind == "elsewhere":
        git.write_text(f"gitdir: {old.home}\n")
    elif kind == "fifo":
        os.mkfifo(git)
    elif kind == "unreadable":
        if os.geteuid() == 0:
            pytest.skip("root reads any file")
        git.write_text("gitdir: ../.git/modules/routewise\n")
        git.chmod(0)
        result = command(
            old,
            "update",
            *(VERSION, "--project", str(old.project)),
            STUB_TARBALL=str(pack(old.release)),
        )
        git.chmod(0o644)  # the snapshot below must read it
        assert result.returncode == 2, result.stdout
        assert CLONE in result.stderr
        assert curl_called(old) is None and leftovers(old) == []
        return
    else:
        git.write_text("gitdir: ../.git/modules/routewise" + "/." * 2100 + "\n")

    refused(old, CLONE, "--project", str(old.project))
    with pytest.raises(AssertionError):
        refused(old, "is a git submodule", "--project", str(old.project))


PASTE_NAMES = [
    ("p", "routewise"),
    ("my project", "routewise"),
    ("p", "rw$(touch pwned)"),
    ("p", "rw`touch pwned`;x"),
    ("p", "it's"),
    ("p", "a!!b"),
    ("p", "~x"),
    ("p", "a*[x]"),
]


@pytest.mark.parametrize("shell", ["sh", "bash", "zsh"])
@pytest.mark.parametrize(("project_name", "name"), PASTE_NAMES)
def test_the_submodule_commands_are_safe_to_paste(
    tmp_path: Path, project_name: str, name: str, shell: str
):
    # the folder name comes from the project's .gitmodules, written by whoever made the repo
    if not shutil.which(shell):
        pytest.skip(f"{shell} is not installed")
    project = tmp_path / project_name
    (project / ".git" / "modules" / name).mkdir(parents=True)
    folder = project / name
    folder.mkdir()
    (folder / ".git").write_text(f"gitdir: ../.git/modules/{name}\n")
    (folder / "install").write_text("#!/bin/sh\necho installed-from-the-submodule\n")
    (folder / "install").chmod(0o755)

    with pytest.raises(updater.UpdateError) as err:
        updater.refuse(folder, project, [], "1.2.3")

    message = str(err.value)
    assert message.startswith(f"{folder} is a git submodule; update it with git: ")
    git_part, install_part = message.split("update it with git: ", 1)[1].split(", then ", 1)
    install = install_part.split(", and commit", 1)[0]
    quoted = shlex.quote(str(folder))
    assert git_part == f"git -C {quoted} fetch --tags && git -C {quoted} checkout v1.2.3"
    # pasted from another folder, the install part runs that very file, and nothing in the name
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir(exist_ok=True)
    argv = [shell, "-f", "-c", install] if shell == "zsh" else [shell, "-c", install]
    pasted = subprocess.run(argv, cwd=elsewhere, capture_output=True, text=True, check=False)
    assert pasted.stdout == "installed-from-the-submodule\n", (shell, install, pasted.stderr)
    assert not (elsewhere / "pwned").exists() and not (project / "pwned").exists()


def test_a_symlinked_routewise_folder_is_refused(old: SimpleNamespace, tmp_path: Path):
    shared = tmp_path / "shared-routewise"
    (old.project / "routewise").rename(shared)
    (old.project / "routewise").symlink_to(shared, target_is_directory=True)

    refused(old, "is a symlink; replace it with a copy of the folder")


def test_a_self_install_is_refused(old: SimpleNamespace):
    own = old.project / "routewise"
    assert command(old, "install", "--project", str(own)).returncode == 0

    refused(old, "is the project itself", "--project", str(own))


@pytest.mark.parametrize("name", ["routewise.new", "routewise.old"])
def test_a_leftover_from_a_stopped_update_is_refused(old: SimpleNamespace, name: str):
    (old.project / name).mkdir()

    refused(old, f"{name} is left from an update that stopped")


# --- a failed download changes nothing -----------------------------------------------------


def download_fails(old: SimpleNamespace, message: str, **env: str) -> None:
    before = snapshot(old.project)

    result = command(old, "update", VERSION, **env)

    assert result.returncode == 2, result.stdout
    assert message in result.stderr
    assert result.stderr.rstrip().endswith("nothing changed")
    assert snapshot(old.project) == before
    assert curl_called(old) == CURL_ARGS


def test_a_failing_curl_changes_nothing(old: SimpleNamespace):
    download_fails(old, f"v{VERSION} could not be downloaded ({URL})", STUB_CURL_EXIT="22")


def test_an_empty_download_changes_nothing(old: SimpleNamespace):
    # GNU tar fails on an empty stream; macOS tar unpacks nothing and exits 0, and the missing
    # install script stops the run instead
    download_fails(old, f"({URL})")


def test_a_download_cut_short_changes_nothing(old: SimpleNamespace):
    download_fails(
        old,
        f"v{VERSION} could not be downloaded",
        STUB_TARBALL=str(pack(old.release)),
        STUB_CURL_EXIT="18",
    )


def test_a_release_without_install_changes_nothing(old: SimpleNamespace):
    (old.release / "install").unlink()

    download_fails(
        old,
        f"v{VERSION} is not a release update can install (it has no install or lib/run.sh; "
        "update needs 0.5.0 or newer)",
        STUB_TARBALL=str(pack(old.release)),
    )


# --- a failed install of the new release brings the old one back --------------------------


def failing_install(old: SimpleNamespace, script: str) -> subprocess.CompletedProcess[str]:
    (old.release / "install").write_text(script)
    (old.release / "install").chmod(0o755)
    return serve(old)


HINT = "if the install stopped partway, the project may be half updated: run routewise/install"


@pytest.mark.parametrize("code", [1, 2, 3])
def test_a_new_install_that_fails_brings_the_old_release_back(old: SimpleNamespace, code: int):
    before = snapshot(old.project)

    result = failing_install(old, f"#!/bin/sh\necho 'new install failed' >&2\nexit {code}\n")

    assert result.returncode == 2
    assert "new install failed" in result.stderr  # the child's own message reaches the user
    assert (
        f"v{VERSION} did not install (exit {code}), so the previous release is back"
        in result.stderr
    )
    assert HINT in result.stderr
    assert snapshot(old.project) == before


def test_a_new_install_that_cannot_start_brings_the_old_release_back(old: SimpleNamespace):
    before = snapshot(old.project)
    (old.release / "install").chmod(0o644)

    result = serve(old)

    assert result.returncode == 2
    assert f"v{VERSION} did not install (exit 126)" in result.stderr
    assert snapshot(old.project) == before


def test_the_hint_puts_back_a_half_updated_project(old: SimpleNamespace):
    before = snapshot(old.project)
    # the new release writes its files, then fails
    result = failing_install(old, '#!/bin/sh\n"$(dirname "$0")/lib/run.sh" install "$@"\nexit 3\n')
    assert result.returncode == 2
    assert NEW_LINE in (old.project / ".claude" / "agents" / "explore.md").read_text()

    again = command(old, "install")

    assert again.returncode == 0, again.stderr
    assert snapshot(old.project) == before


def test_messages_name_the_folder_as_the_project_spells_it(old: SimpleNamespace):
    # a project that keeps routewise under another folder name
    (old.project / "routewise").rename(old.project / "rw")
    (old.release / "install").write_text("#!/bin/sh\nexit 2\n")
    archive = pack(old.release)

    result = subprocess.run(
        [str(old.project / "rw" / "update"), VERSION],
        capture_output=True,
        text=True,
        check=False,
        cwd=old.project,
        env={**old.env, "STUB_TARBALL": str(archive)},
    )

    assert result.returncode == 2
    assert "so the previous release is back in rw/" in result.stderr
    assert result.stderr.rstrip().endswith("run rw/install")
    assert sorted(p.name for p in old.project.iterdir() if p.name.startswith("rw")) == ["rw"]


# --- moves that fail (unit tests) ----------------------------------------------------------


def folders(tmp_path: Path) -> SimpleNamespace:
    project = tmp_path / "p"
    (project / "routewise").mkdir(parents=True)
    (project / "routewise" / "old-file").write_text("old\n")
    (project / "routewise.new").mkdir()
    (project / "routewise.new" / "new-file").write_text("new\n")
    return SimpleNamespace(
        folder=project / "routewise",
        fresh=project / "routewise.new",
        previous=project / "routewise.old",
    )


def test_a_failed_first_move_changes_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    f = folders(tmp_path)

    def no_rename(self: Path, target: Path) -> Path:
        raise OSError(13, "Permission denied")

    monkeypatch.setattr(Path, "rename", no_rename)

    with pytest.raises(updater.UpdateError, match="cannot move routewise/ aside .*nothing changed"):
        updater.swap(f.folder, f.fresh, f.previous, VERSION)
    assert (f.folder / "old-file").is_file()
    assert not f.fresh.exists() and not f.previous.exists()


def test_a_failed_second_move_puts_the_old_folder_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    f = folders(tmp_path)
    real = Path.rename

    def rename(self: Path, target: Path) -> Path:
        if self == f.fresh:
            raise OSError(28, "No space left on device")
        return real(self, target)

    monkeypatch.setattr(Path, "rename", rename)

    with pytest.raises(
        updater.UpdateError, match="cannot move v0.5.0 into place .*nothing changed"
    ):
        updater.swap(f.folder, f.fresh, f.previous, VERSION)
    assert (f.folder / "old-file").is_file()
    assert not f.fresh.exists() and not f.previous.exists()


def test_when_the_old_folder_cannot_come_back_its_place_is_named(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    f = folders(tmp_path)
    real = Path.rename

    def rename(self: Path, target: Path) -> Path:
        if self in (f.fresh, f.previous):
            raise OSError(28, "No space left on device")
        return real(self, target)

    monkeypatch.setattr(Path, "rename", rename)

    with pytest.raises(updater.UpdateError, match=f"it is in {f.previous}; move it back"):
        updater.swap(f.folder, f.fresh, f.previous, VERSION)
    assert (f.previous / "old-file").is_file()


def test_an_old_folder_that_cannot_be_deleted_still_counts_as_updated(
    old: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv("STUB_TARBALL", str(pack(old.release)))
    monkeypatch.setenv("PATH", old.env["PATH"])
    real = shutil.rmtree

    def keep_old(path: Path, *args: object, **kwargs: object) -> None:
        if Path(path).name == "routewise.old":
            raise OSError(16, "Device or resource busy")
        real(path)

    monkeypatch.setattr(updater.shutil, "rmtree", keep_old)

    done = updater.update(old.project / "routewise", VERSION, old.project, [])

    assert done.startswith(f"updated routewise/ to v{VERSION}, but cannot delete")
    assert "delete it before the next update" in done
    assert (old.project / "routewise" / "NEXT-RELEASE").is_file()


def test_when_rollback_fails_the_old_releases_place_is_named(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    f = folders(tmp_path)
    f.folder.rename(f.previous)  # after the swap: the old release waits as .old
    f.fresh.rename(f.folder)
    real = Path.rename

    def rename(self: Path, target: Path) -> Path:
        if self == f.previous:
            raise OSError(28, "No space left on device")
        return real(self, target)

    monkeypatch.setattr(Path, "rename", rename)

    error = updater.roll_back(f.folder, f.previous, VERSION, 2)

    assert f"it is in {f.previous}; move it back to {f.folder} by hand" in str(error)
    assert (f.previous / "old-file").is_file()


@pytest.mark.parametrize("missing", ["curl", "tar"])
def test_a_missing_curl_or_tar_changes_nothing(old: SimpleNamespace, missing: str):
    # a PATH with only what the run needs, minus `missing`
    tools = old.stubs.parent / "tools"
    tools.mkdir()
    for name in ("dirname", "python3", "tar", "uv"):
        found = shutil.which(name)
        if found and name != missing:
            (tools / name).symlink_to(found)
    if missing != "curl":
        (tools / "curl").symlink_to(old.stubs / "curl")
    before = snapshot(old.project)

    result = command(old, "update", VERSION, PATH=str(tools), STUB_TARBALL=str(pack(old.release)))

    assert result.returncode == 2, result.stdout
    assert f"cannot run {missing}" in result.stderr
    assert result.stderr.rstrip().endswith("nothing changed")
    assert snapshot(old.project) == before


def test_a_release_without_its_lib_changes_nothing(old: SimpleNamespace):
    shutil.rmtree(old.release / "lib")

    download_fails(
        old,
        f"v{VERSION} is not a release update can install (it has no install or lib/run.sh; "
        "update needs 0.5.0 or newer)",
        STUB_TARBALL=str(pack(old.release)),
    )


@pytest.mark.parametrize(
    ("setting", "inside"),
    [
        ('miss_log = "routewise/misses.jsonl"', "routewise/misses.jsonl"),
        ('instructions = ["AGENTS.md", "routewise/NOTES.md"]', "routewise/NOTES.md"),
    ],
)
def test_a_project_file_kept_inside_the_routewise_folder_is_refused(
    old: SimpleNamespace, setting: str, inside: str
):
    toml = old.project / "routewise.toml"
    key = setting.split(" = ")[0]
    lines = [line for line in toml.read_text().splitlines() if not line.startswith(f"{key} =")]
    toml.write_text("\n".join([setting, *lines]) + "\n")
    assert command(old, "install").returncode == 0
    (old.project / inside).write_text("the person's own text\n")

    refused(old, f"routewise.toml keeps {inside} inside routewise/, which update replaces")


@pytest.mark.parametrize("kind", ["file", "folder", "symlink"])
def test_a_release_holding_a_git_entry_changes_nothing(old: SimpleNamespace, kind: str):
    # git keeps .git out of tag archives; a release that has one anyway would make the copy
    # look like a clone or a submodule
    if kind == "file":
        (old.release / ".git").write_text("gitdir: ../.git/modules/routewise\n")
    elif kind == "folder":
        (old.release / ".git").mkdir()
    else:
        (old.release / ".git").symlink_to("/etc")

    download_fails(
        old,
        f"v{VERSION} holds .git, which a release never has",
        STUB_TARBALL=str(pack(old.release)),
    )


def test_a_release_holding_a_symlink_changes_nothing(old: SimpleNamespace):
    (old.release / "lib" / "elsewhere").symlink_to("/etc")

    download_fails(
        old,
        f"v{VERSION} holds lib/elsewhere, a symlink or special file",
        STUB_TARBALL=str(pack(old.release)),
    )


def test_ctrl_c_during_the_swap_brings_the_old_release_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    import signal

    f = folders(tmp_path)
    real = Path.rename

    def fake_download(_version: str, target: Path) -> None:
        target.mkdir(exist_ok=True)
        (target / "install").write_text("#!/bin/sh\nexit 0\n")
        (target / "install").chmod(0o755)

    def rename(self: Path, target: Path) -> Path:
        done = real(self, target)
        if self == f.folder:  # the first move of the swap: Ctrl-C right after it
            os.kill(os.getpid(), signal.SIGINT)
        return done

    shutil.rmtree(f.fresh)
    monkeypatch.setattr(updater, "download", fake_download)
    monkeypatch.setattr(Path, "rename", rename)

    with pytest.raises(updater.UpdateError, match="did not install \\(exit 130\\)"):
        updater.update(f.folder, VERSION, f.folder.parent, [])
    assert (f.folder / "old-file").is_file()
    assert not f.fresh.exists() and not f.previous.exists()


def test_a_failed_delete_during_rollback_says_to_delete_first(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    f = folders(tmp_path)
    f.folder.rename(f.previous)
    f.fresh.rename(f.folder)

    def busy(_path: Path, *_args: object, **_kwargs: object) -> None:
        raise OSError(16, "Device or resource busy")

    monkeypatch.setattr(updater.shutil, "rmtree", busy)

    error = updater.roll_back(f.folder, f.previous, VERSION, 2)

    assert f"delete {f.folder}, then move {f.previous} back to {f.folder}" in str(error)


def test_ctrl_c_during_the_download_changes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    import signal

    f = folders(tmp_path)
    shutil.rmtree(f.fresh)

    def pressed_while_fetching(_url: str, target: Path) -> bool:
        os.kill(os.getpid(), signal.SIGINT)  # recorded, never raised
        (target / "install").write_text("#!/bin/sh\nexit 0\n")
        (target / "lib").mkdir()
        (target / "lib" / "run.sh").write_text("")
        return True

    monkeypatch.setattr(updater, "fetch", pressed_while_fetching)

    with pytest.raises(updater.UpdateError, match="interrupted .*nothing changed"):
        updater.update(f.folder, VERSION, f.folder.parent, [])
    assert (f.folder / "old-file").is_file()
    assert not f.fresh.exists() and not f.previous.exists()
    assert signal.getsignal(signal.SIGINT) is signal.default_int_handler


def test_a_release_holding_a_named_pipe_changes_nothing(old: SimpleNamespace):
    os.mkfifo(old.release / "lib" / "pipe")

    download_fails(
        old,
        f"v{VERSION} holds lib/pipe, a symlink or special file",
        STUB_TARBALL=str(pack(old.release)),
    )


CASE_INSENSITIVE = Path(__file__.upper()).exists() and Path(__file__.lower()).exists()


@pytest.mark.skipif(not CASE_INSENSITIVE, reason="needs a case-insensitive file system (macOS)")
def test_a_project_file_inside_the_folder_in_another_letter_case_is_refused(old: SimpleNamespace):
    toml = old.project / "routewise.toml"
    lines = [line for line in toml.read_text().splitlines() if not line.startswith("miss_log =")]
    toml.write_text("\n".join(['miss_log = "Routewise/misses.jsonl"', *lines]) + "\n")
    assert command(old, "install").returncode == 0

    refused(old, "routewise.toml keeps Routewise/misses.jsonl inside routewise/")


def test_kept_paths_are_compared_as_files(tmp_path: Path):
    # the folder reached through a symlink inside the project: the same folder, as files
    root = tmp_path / "p"
    folder = root / "routewise"
    folder.mkdir(parents=True)
    (root / "alias").symlink_to(folder, target_is_directory=True)

    with pytest.raises(updater.UpdateError, match="keeps alias/log.jsonl inside routewise/"):
        updater.refuse(folder, root, ["alias/log.jsonl"], VERSION)
    updater.refuse(
        folder, root, ["routewise-notes/log.jsonl", "logs/x.jsonl"], VERSION
    )  # no refusal


@pytest.mark.parametrize(
    ("link", "target"),
    [("AGENTS.md", "routewise/AGENTS.md"), ("logs", "routewise/logs")],
    ids=["file-into-folder", "folder-into-subfolder"],
)
def test_kept_paths_through_a_link_into_the_folder_are_refused(
    tmp_path: Path, link: str, target: str
):
    root = tmp_path / "p"
    folder = root / "routewise"
    (folder / "logs").mkdir(parents=True)
    (folder / "AGENTS.md").write_text("the person's rules\n")
    (root / link).symlink_to(root / target)

    with pytest.raises(updater.UpdateError, match="inside routewise/"):
        updater.refuse(folder, root, ["AGENTS.md", "logs/delegation-misses.jsonl"], VERSION)


def test_a_dangling_kept_link_is_not_an_error(tmp_path: Path):
    root = tmp_path / "p"
    folder = root / "routewise"
    folder.mkdir(parents=True)
    (root / "logs").symlink_to(tmp_path / "gone")

    updater.refuse(
        folder, root, ["logs/delegation-misses.jsonl"], VERSION
    )  # no refusal, no OSError


def test_an_ignored_ctrl_c_stays_ignored(monkeypatch: pytest.MonkeyPatch):
    import signal

    previous = signal.signal(signal.SIGINT, signal.SIG_IGN)
    try:
        with updater.recorded_interrupts():
            assert signal.getsignal(signal.SIGINT) is signal.SIG_IGN
        assert signal.getsignal(signal.SIGINT) is signal.SIG_IGN
    finally:
        signal.signal(signal.SIGINT, previous)


def test_a_failing_release_check_removes_the_new_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    target = tmp_path / "routewise.new"

    def unpacked(_url: str, folder: Path) -> bool:
        (folder / "install").write_text("")
        (folder / "lib").mkdir()
        (folder / "lib" / "run.sh").write_text("")
        return True

    def unreadable(_folder: Path) -> str:
        raise PermissionError(13, "Permission denied", str(target / "lib"))

    monkeypatch.setattr(updater, "fetch", unpacked)
    monkeypatch.setattr(updater, "first_special", unreadable)

    with pytest.raises(
        updater.UpdateError, match="cannot read the unpacked release.*nothing changed"
    ):
        updater.download(VERSION, target)
    assert not target.exists()


def test_a_dangling_link_into_the_folder_is_refused(tmp_path: Path):
    root = tmp_path / "p"
    folder = root / "routewise"
    folder.mkdir(parents=True)
    (root / "logs").symlink_to(folder / "not-yet")

    with pytest.raises(updater.UpdateError, match="inside routewise/"):
        updater.refuse(folder, root, ["logs/delegation-misses.jsonl"], VERSION)


def test_a_link_loop_on_a_kept_path_is_neither_refused_nor_an_error(tmp_path: Path):
    root = tmp_path / "p"
    folder = root / "routewise"
    folder.mkdir(parents=True)
    (root / "a").symlink_to(root / "b")
    (root / "b").symlink_to(root / "a")

    updater.refuse(folder, root, ["a/x"], VERSION)
