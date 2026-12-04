"""routewise/update X.Y.Z: replace the routewise folder with release vX.Y.Z and install it (spec
R15, Update), as ai-library's update does, without a token: the routewise repo is public.

The release archive is fetched with `curl -q` (no `~/.curlrc`) and unpacked by `tar` into
`<folder>.new`. The swap keeps the old folder as `<folder>.old` until the new release's own
`install` has run as a child process; any failure puts the old folder back. Ctrl-C is held
back during the moves (swap and rollback), so it cannot stop the run between two of them: after
the swap it counts as a failed install, and the old folder comes back. Standard library only.
"""

import argparse
import contextlib
import os
import re
import shutil
import signal
import subprocess
from collections.abc import Iterator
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
        [
            "curl",
            "-q",
            "-fsSL",
            "--proto",
            "=https",
            "--connect-timeout",
            "30",
            "--max-time",
            "600",
            url,
        ],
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
        shutil.rmtree(target, ignore_errors=True)
        raise UpdateError(f"cannot run {err.filename}: {err.strerror}; nothing changed") from None
    except KeyboardInterrupt:  # nothing has moved yet: leave no half-unpacked folder behind
        shutil.rmtree(target, ignore_errors=True)
        raise
    shipped = (target / "install").is_file() and (target / "lib" / "run.sh").is_file()
    if not fetched or not shipped:
        shutil.rmtree(target, ignore_errors=True)
        what = "has no install script" if fetched else "could not be downloaded"
        raise UpdateError(f"v{version} {what} ({url}); nothing changed")
    link = first_symlink(target)
    if link:
        shutil.rmtree(target, ignore_errors=True)
        raise UpdateError(
            f"v{version} holds a symlink ({link}), and routewise never installs one; "
            "nothing changed"
        )


def first_symlink(folder: Path) -> str:
    """The first symlink under `folder`, relative to it, or "" (S5: a release holds none)."""
    for here, dirs, files in os.walk(folder):
        for name in sorted([*dirs, *files]):
            path = Path(here) / name
            if path.is_symlink():
                return path.relative_to(folder).as_posix()
    return ""


@contextlib.contextmanager
def no_interrupt() -> Iterator[None]:
    """Hold Ctrl-C (SIGINT) back while folders move, so a run never stops between two moves;
    a Ctrl-C that came meanwhile is raised when the block ends."""
    held = signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGINT})
    try:
        yield
    finally:
        signal.pthread_sigmask(signal.SIG_SETMASK, held)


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
    except OSError as err:  # part of the new release may be left in `folder`
        return UpdateError(
            f"v{version} did not install (exit {code}), and putting the previous release back "
            f"failed ({err.strerror}): it is in {previous}; delete {folder}, then move "
            f"{previous} back to {folder}"
        )
    try:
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
        shutil.rmtree(fresh, ignore_errors=True)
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
        shutil.rmtree(fresh, ignore_errors=True)
        raise UpdateError(
            f"cannot move v{version} into place ({err.strerror}); nothing changed"
        ) from None


def swap_and_install(folder: Path, fresh: Path, previous: Path, version: str, root: Path) -> int:
    """Swap the new release in and run its install; the install's exit code. A Ctrl-C held
    back during the swap counts as an interrupted install (130), so the caller rolls back."""
    swapped = False
    try:
        with no_interrupt():
            swap(folder, fresh, previous, version)
            swapped = True
        return run_install(folder, root)
    except KeyboardInterrupt:
        if not swapped:  # the swap itself failed and put everything back
            raise
        return INTERRUPTED


def refuse(folder: Path, root: Path, kept: list[str]) -> None:
    """UpdateError when the swap could lose or misplace a folder, or a project file in `kept`
    (paths from routewise.toml) that lives inside `folder`; runs before any download."""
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
    inside = Path(os.path.realpath(folder))
    for name in kept:
        target = Path(os.path.realpath(root / name))
        if inside == target or inside in target.parents:
            raise UpdateError(
                f"routewise.toml keeps {name} inside {folder.name}/, which update replaces; move "
                f"it out of {folder.name}/ and change routewise.toml, then update"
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


def update(folder: Path, version: str, root: Path, kept: list[str]) -> str:
    """Replace `folder` with release `version` and run its `install` on `root`; return what
    was done. On any failure the old folder comes back and UpdateError is raised. `kept` are
    the project's own paths from routewise.toml, which must not live inside `folder`."""
    refuse(folder, root, kept)
    fresh = folder.with_name(f"{folder.name}.new")
    previous = folder.with_name(f"{folder.name}.old")
    download(version, fresh)
    code = swap_and_install(folder, fresh, previous, version, root)
    if code != 0:
        error = UpdateError(f"v{version} did not install (exit {code})")
        try:
            with no_interrupt():
                error = roll_back(folder, previous, version, code)
        except KeyboardInterrupt:  # held back during the rollback: the message matters more
            pass
        raise error
    try:
        shutil.rmtree(previous)
    except OSError as err:  # installed all the same: say so, and what blocks the next update
        return (
            f"updated {folder.name}/ to v{version}, but cannot delete {previous} "
            f"({err.strerror}): delete it before the next update"
        )
    return f"updated {folder.name}/ to v{version}"
