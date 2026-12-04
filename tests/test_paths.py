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
