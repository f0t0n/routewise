"""routewise/update X.Y.Z: replace the routewise folder with release vX.Y.Z and install it (spec
R15, Update), as ai-library's update does, without a token: the routewise repo is public.

The release archive is fetched with `curl -q` (no `~/.curlrc`) and unpacked by `tar` into
`<folder>.new`. The swap keeps the old folder as `<folder>.old` until the new release's own
`install` has run as a child process; any failure puts the old folder back. Standard library only.
"""

import argparse
import os
import re
import shutil
import subprocess
from pathlib import Path

URL = "https://github.com/f0t0n/routewise/archive/refs/tags/v{version}.tar.gz"
VERSION = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+")
CANNOT_RUN = 126  # the shell's code for a program it can't run
INTERRUPTED = 130  # the shell's code for Ctrl-C


class UpdateError(Exception):
    """A clear error for the user: printed on stderr, exit code 2."""


def version_arg(text: str) -> str:
    """`update`'s VERSION: X.Y.Z, digits only, so it can only name a release tag."""
    if not VERSION.fullmatch(text):
        raise argparse.ArgumentTypeError(f"{text!r} is not X.Y.Z (for example 0.5.0)")
    return text


def fetch(url: str, target: Path) -> bool:
    """`curl url | tar -xz --strip-components=1 -C target`; whether both succeeded."""
    curl = subprocess.Popen(
        ["curl", "-q", "-fsSL", "--connect-timeout", "30", "--max-time", "600", url],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
    )
    assert curl.stdout is not None  # a pipe
    try:
        tar = subprocess.Popen(
            ["tar", "-xz", "--strip-components=1", "-C", str(target)], stdin=curl.stdout
        )
    except OSError:  # no tar: stop curl too
        curl.kill()
        curl.wait()
        raise
    curl.stdout.close()  # tar holds its own copy; curl stops if tar does
    return (tar.wait(), curl.wait()) == (0, 0)


def download(version: str, target: Path) -> None:
    """Release `version` unpacked into `target`, a new folder; on any failure, `target` is
    removed and UpdateError raised."""
    url = URL.format(version=version)
    target.mkdir()
    try:
        fetched = fetch(url, target)
    except OSError as err:  # no curl or no tar
        shutil.rmtree(target)
        raise UpdateError(f"cannot run {err.filename}: {err.strerror}; nothing changed") from None
    if not fetched or not (target / "install").is_file():
        shutil.rmtree(target)
        what = "has no install script" if fetched else "could not be downloaded"
        raise UpdateError(f"v{version} {what} ({url}); nothing changed")


def run_install(folder: Path, root: Path) -> int:
    """Run the new release's `install` on `root` as a child; its exit code. A program that
    can't be started, or Ctrl-C, counts as a failure like any other exit."""
    try:
        return subprocess.run(
            [str(folder / "install"), "--project", str(root)], check=False
        ).returncode
    except OSError:
        return CANNOT_RUN
    except KeyboardInterrupt:  # the child got the Ctrl-C too, and may have stopped midway
        return INTERRUPTED


def roll_back(folder: Path, previous: Path, version: str, code: int) -> UpdateError:
    """Put `previous` back as `folder`; the error to raise, which says what is where and the
    install command that finishes the job. The root is always the folder's parent (S9, and
    `refuse` turns away the folder itself), so the command needs no --project."""
    try:
        shutil.rmtree(folder)
        previous.rename(folder)
    except OSError as err:
        return UpdateError(
            f"v{version} did not install (exit {code}), and putting the previous release back "
            f"failed ({err.strerror}): it is in {previous}; move it back to {folder} by hand"
        )
    # Even an exit 2 may follow a write that failed partway (a full disk), so the hint is always
    # given: re-running the old release's install is safe and puts its files back.
    return UpdateError(
        f"v{version} did not install (exit {code}), so the previous release is back in "
        f"{folder.name}/; if the install stopped partway, the project may be half updated: "
        f"run {folder.name}/install"
    )


def swap(folder: Path, fresh: Path, previous: Path, version: str) -> None:
    """`folder` becomes `previous` and `fresh` becomes `folder`; if either move fails, the old
    folder is back where it was, `fresh` is removed and UpdateError raised."""
    try:
        folder.rename(previous)
    except OSError as err:
        shutil.rmtree(fresh)
        raise UpdateError(
            f"cannot move {folder.name}/ aside ({err.strerror}); nothing changed"
        ) from None
    try:
        fresh.rename(folder)
    except OSError as err:
        try:
            previous.rename(folder)
        except OSError:
            raise UpdateError(
                f"cannot move v{version} into place ({err.strerror}), nor the previous release "
                f"back: it is in {previous}; move it back to {folder} by hand"
            ) from None
        shutil.rmtree(fresh)
        raise UpdateError(
            f"cannot move v{version} into place ({err.strerror}); nothing changed"
        ) from None


def refuse(folder: Path, root: Path) -> None:
    """UpdateError when the swap could lose or misplace a folder; runs before any download."""
    if os.path.lexists(folder / ".git"):
        raise UpdateError(f"{folder} is a clone of the routewise repo; update it with git")
    if folder.is_symlink():  # the swap would move the link, not the folder it points to
        raise UpdateError(f"{folder} is a symlink; replace it with a copy of the folder")
    if os.path.samefile(folder, root):
        raise UpdateError(
            f"{root} is the project itself (routewise installed on its own folder): the swap "
            "would move the project's routewise.toml, binding and miss log aside; update it "
            "with git, or unpack the release over it by hand"
        )
    fresh = folder.with_name(f"{folder.name}.new")
    previous = folder.with_name(f"{folder.name}.old")
    if os.path.lexists(fresh):
        raise UpdateError(f"{fresh} is left from an update that stopped; delete it")
    if os.path.lexists(previous):
        raise UpdateError(
            f"{previous} is left from an update that stopped: if {folder.name}/ is missing or "
            f"incomplete, move this folder back to {folder.name}/; otherwise delete it"
        )


def update(folder: Path, version: str, root: Path) -> str:
    """Replace `folder` with release `version` and run its `install` on `root`; return what
    was done. On any failure the old folder comes back and UpdateError is raised."""
    refuse(folder, root)
    fresh = folder.with_name(f"{folder.name}.new")
    previous = folder.with_name(f"{folder.name}.old")
    download(version, fresh)
    swap(folder, fresh, previous, version)
    code = run_install(folder, root)
    if code != 0:
        raise roll_back(folder, previous, version, code)
    try:
        shutil.rmtree(previous)
    except OSError as err:  # installed all the same: say so, and what blocks the next update
        return (
            f"updated {folder.name}/ to v{version}, but cannot delete {previous} "
            f"({err.strerror}): delete it before the next update"
        )
    return f"updated {folder.name}/ to v{version}"
