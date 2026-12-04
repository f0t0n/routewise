"""The home folders S9 guards (spec R15): `$HOME`, the account's home and, under sudo, the
invoking user's home, compared as files."""

import os
import pwd
from pathlib import Path
from types import SimpleNamespace

import pytest

import paths


def account(homes: dict[str, str], uid_home: str):
    """A stand-in for `pwd`: `getpwuid` gives `uid_home`, `getpwnam(name)` gives `homes[name]`."""

    def by_name(name: str) -> SimpleNamespace:
        if name not in homes:
            raise KeyError(name)
        return SimpleNamespace(pw_dir=homes[name])

    return SimpleNamespace(getpwuid=lambda _uid: SimpleNamespace(pw_dir=uid_home), getpwnam=by_name)


def test_the_sudo_users_home_is_guarded(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    mine, theirs = tmp_path / "root-home", tmp_path / "anna"
    (theirs / "project").mkdir(parents=True)
    mine.mkdir()
    monkeypatch.setattr(paths, "pwd", account({"anna": str(theirs)}, str(mine)))
    monkeypatch.setenv("HOME", str(mine))
    monkeypatch.setenv("SUDO_USER", "anna")

    assert paths.is_home_or_above(theirs)
    assert paths.is_home_or_above(tmp_path)
    assert not paths.is_home_or_above(theirs / "project")


def test_the_account_home_is_guarded_when_home_points_elsewhere(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    real, elsewhere = tmp_path / "real", tmp_path / "elsewhere"
    real.mkdir()
    elsewhere.mkdir()
    monkeypatch.setattr(paths, "pwd", account({}, str(real)))
    monkeypatch.setenv("HOME", str(elsewhere))
    monkeypatch.delenv("SUDO_USER", raising=False)

    assert paths.is_home_or_above(real)
    assert paths.is_home_or_above(elsewhere)


def test_an_unknown_sudo_user_still_guards_the_others(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    monkeypatch.setattr(paths, "pwd", account({}, str(tmp_path)))
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("SUDO_USER", "nobody-here")

    assert paths.is_home_or_above(tmp_path)


def test_no_home_at_all_is_refused(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    def missing(_uid: int) -> None:
        raise KeyError(_uid)

    monkeypatch.setattr(paths, "pwd", SimpleNamespace(getpwuid=missing, getpwnam=missing))
    monkeypatch.delenv("HOME", raising=False)
    monkeypatch.delenv("SUDO_USER", raising=False)

    with pytest.raises(paths.PathError, match="cannot find your home folder; set HOME"):
        paths.is_home_or_above(tmp_path)


def test_the_real_pwd_module_is_used_by_default():
    assert paths.pwd is pwd
    assert os.path.isabs(pwd.getpwuid(os.getuid()).pw_dir)


def test_folders_above_home_as_written_are_guarded(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    # HOME=<tmp>/users/me is a link to <tmp>/real/me: <tmp>/users is above HOME as written
    (tmp_path / "real" / "me").mkdir(parents=True)
    (tmp_path / "users").mkdir()
    (tmp_path / "users" / "me").symlink_to(tmp_path / "real" / "me", target_is_directory=True)
    monkeypatch.setattr(paths, "pwd", account({}, str(tmp_path / "real" / "me")))
    monkeypatch.setenv("HOME", str(tmp_path / "users" / "me"))
    monkeypatch.delenv("SUDO_USER", raising=False)

    assert paths.is_home_or_above(tmp_path / "users")
    assert paths.is_home_or_above(tmp_path / "real")


# --- a submodule of the folder above runs with the default root (R15 decision 7) ----------


def checkout(tmp_path: Path, gitfile: str | bytes | None, root_git: str = "dir") -> Path:
    """A project root with `routewise/` inside; `routewise/.git` holds `gitfile`, and the
    root's own `.git` is a folder (`dir`), a `gitdir:` file (`file`) or missing (`none`)."""
    root = tmp_path / "app"
    home = root / "routewise"
    home.mkdir(parents=True)
    if root_git == "dir":
        # every folder a refused gitdir may name exists, so only the modules/ rule refuses it
        for folder in ("modules/routewise", "worktrees/routewise", "modulesx/routewise"):
            (root / ".git" / folder).mkdir(parents=True)
        (root / "routewise-gitdir").mkdir()
    elif root_git == "file":
        (tmp_path / "outer" / "modules" / "app" / "modules" / "routewise").mkdir(parents=True)
        (root / ".git").write_text(f"gitdir: {tmp_path}/outer/modules/app\n")
    if gitfile is not None:
        data = gitfile.encode() if isinstance(gitfile, str) else gitfile
        (home / ".git").write_bytes(data)
    return home


def refused(home: Path) -> bool:
    try:
        paths.not_a_clone(home)
    except paths.PathError as err:
        assert "is a clone of the routewise repo" in str(err)
        return True
    return False


def test_a_submodule_of_the_folder_above_is_accepted(tmp_path: Path):
    assert not refused(checkout(tmp_path, "gitdir: ../.git/modules/routewise\n"))


def test_a_submodule_without_a_trailing_newline_is_accepted(tmp_path: Path):
    assert not refused(checkout(tmp_path, "gitdir: ../.git/modules/routewise"))


def test_an_absolute_submodule_gitdir_is_accepted(tmp_path: Path):
    gitdir = tmp_path / "app" / ".git" / "modules" / "routewise"
    assert not refused(checkout(tmp_path, f"gitdir: {gitdir}\n"))


def test_a_submodule_of_a_root_whose_git_is_a_file_is_accepted(tmp_path: Path):
    gitdir = tmp_path / "outer" / "modules" / "app" / "modules" / "routewise"
    assert not refused(checkout(tmp_path, f"gitdir: {gitdir}\n", root_git="file"))


@pytest.mark.parametrize(
    "text",
    [
        "gitdir: /elsewhere/routewise/.git/worktrees/wt\n",  # a worktree of a clone
        "gitdir: ../.git/worktrees/routewise\n",  # in the root's git dir, not under modules/
        "gitdir: ../.git/modules\n",  # modules/ itself
        "gitdir: ../.git/modules/../routewise\n",  # escapes modules/
        "gitdir: ../.git/modulesx/routewise\n",  # only a string prefix of modules/
        "gitdir: ../.git\n",
        "gitdir: ../routewise-gitdir\n",  # a --separate-git-dir beside the folder
        "gitdir: ../.git/modules/missing\n",  # under modules/, but no such folder
        "",
        "\n",
        "gitdir:\n",
        "gitdir: ../.git/modules/routewise\ngitdir: ../.git/modules/routewise\n",
        "GITDIR: ../.git/modules/routewise\n",
        "../.git/modules/routewise\n",
    ],
)
def test_other_git_files_are_refused(tmp_path: Path, text: str):
    assert refused(checkout(tmp_path, text))


def test_a_non_utf8_git_file_is_refused(tmp_path: Path):
    assert refused(checkout(tmp_path, b"gitdir: ../.git/modules/\xff\n"))


def test_an_oversized_git_file_is_refused(tmp_path: Path):
    padded = "gitdir: ../.git/modules/routewise" + "/." * 2100 + "\n"
    assert refused(checkout(tmp_path, padded))


def test_an_unreadable_git_file_is_refused(tmp_path: Path):
    home = checkout(tmp_path, "gitdir: ../.git/modules/routewise\n")
    (home / ".git").chmod(0)
    try:
        if os.access(home / ".git", os.R_OK):
            pytest.skip("running as root: chmod does not stop reads")
        assert refused(home)
    finally:
        (home / ".git").chmod(0o644)


def test_a_submodule_file_without_a_git_in_the_folder_above_is_refused(tmp_path: Path):
    assert refused(checkout(tmp_path, "gitdir: ../.git/modules/routewise\n", root_git="none"))


def test_a_symlinked_git_file_is_refused(tmp_path: Path):
    home = checkout(tmp_path, None)
    (tmp_path / "real-git").write_text("gitdir: ../.git/modules/routewise\n")
    (home / ".git").symlink_to(tmp_path / "real-git")
    assert refused(home)


def test_a_git_folder_is_still_refused(tmp_path: Path):
    home = checkout(tmp_path, None)
    (home / ".git").mkdir()
    assert refused(home)


def test_a_gitdir_reached_through_a_link_out_of_modules_is_refused(tmp_path: Path):
    # modules/routewise is a link to a folder outside the root's git dir
    home = checkout(tmp_path, "gitdir: ../.git/modules/elsewhere\n")
    (tmp_path / "outside").mkdir()
    (tmp_path / "app" / ".git" / "modules" / "elsewhere").symlink_to(tmp_path / "outside")
    assert refused(home)


def test_a_root_git_file_that_points_nowhere_valid_is_refused(tmp_path: Path):
    home = checkout(tmp_path, "gitdir: ../.git/modules/routewise\n", root_git="none")
    (tmp_path / "app" / ".git").write_text("not a gitdir line\n")
    assert refused(home)


def test_no_git_at_all_is_not_a_clone(tmp_path: Path):
    assert not refused(checkout(tmp_path, None))


def test_a_symlinked_git_in_the_folder_above_is_refused(tmp_path: Path):
    home = checkout(tmp_path, "gitdir: ../.git/modules/routewise\n", root_git="none")
    (tmp_path / "elsewhere" / "modules" / "routewise").mkdir(parents=True)
    (tmp_path / "app" / ".git").symlink_to(tmp_path / "elsewhere", target_is_directory=True)
    assert refused(home)


def test_a_git_file_that_is_a_named_pipe_is_refused_without_blocking(tmp_path: Path):
    home = checkout(tmp_path, None)
    os.mkfifo(home / ".git")
    assert refused(home)


def test_a_gitdir_with_a_nul_byte_is_refused_not_raised(tmp_path: Path):
    assert refused(checkout(tmp_path, "gitdir: ../.git/modules/route\x00wise\n"))


def test_a_git_file_whose_read_comes_back_short_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    # a valid first line, then more: over the limit, though a short read returns only the line
    line = b"gitdir: ../.git/modules/routewise\n"
    home = checkout(tmp_path, line + b"x" * 5000)
    real_read = os.read
    monkeypatch.setattr(paths.os, "read", lambda fd, _n: real_read(fd, len(line)))
    assert refused(home)


def test_a_git_file_of_exactly_the_limit_is_read(tmp_path: Path):
    line = "gitdir: ../.git/modules/routewise"
    padded = line + "/." * ((paths.GITFILE_LIMIT - len(line) - 1) // 2)
    padded += "/" * (paths.GITFILE_LIMIT - len(padded) - 1) + "\n"
    assert len(padded.encode()) == paths.GITFILE_LIMIT
    assert not refused(checkout(tmp_path, padded))


def test_a_worktree_of_the_submodule_counts_as_the_submodule(tmp_path: Path):
    # `git -C app/routewise worktree add` names a gitdir under modules/routewise/worktrees/
    home = checkout(tmp_path, "gitdir: ../.git/modules/routewise/worktrees/rw\n")
    (tmp_path / "app" / ".git" / "modules" / "routewise" / "worktrees" / "rw").mkdir(parents=True)
    assert not refused(home)


def test_a_named_pipe_holding_a_valid_line_is_still_refused(tmp_path: Path):
    home = checkout(tmp_path, None)
    os.mkfifo(home / ".git")
    keep = os.open(home / ".git", os.O_RDONLY | os.O_NONBLOCK)  # lets the writer open
    writer = os.open(home / ".git", os.O_WRONLY)
    try:
        os.write(writer, b"gitdir: ../.git/modules/routewise\n")
        assert refused(home)
    finally:
        os.close(writer)
        os.close(keep)
