"""The POSIX `sh` entry scripts and the Python lookup they share in `lib/run.sh` (spec R15).

Each test runs a copy of routewise inside a throwaway project (`conftest.project`), with `HOME`
inside the temp folder, so a broken refusal can never write into the real home folder.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

CLEAR_ERROR = 2
SHELLS = [
    pytest.param(
        shell,
        id=shell[0],
        marks=pytest.mark.skipif(not shutil.which(shell[0]), reason=f"{shell[0]} is not installed"),
    )
    for shell in (["dash"], ["bash"], ["zsh", "--emulate", "sh"], ["/bin/sh"])
]
# Variables that change how Python or the shell behaves; dropped so the tests see the defaults.
OUTER_STATE = ("PYTHON", "UV_", "VIRTUAL_ENV", "ENV", "BASH_ENV", "ZDOTDIR", "CDPATH", "COVERAGE")
CLEAN_ENV = {key: value for key, value in os.environ.items() if not key.startswith(OUTER_STATE)}
# A `python3` or `uv` stub: passes the version check (`python3 -E -s -S -c ...`) and records the
# arguments of any other call.
RECORDING = '#!/bin/sh\n[ "$4" = -c ] && exit 0\nprintf "%s\\n" "$@" > "$0.args"\n'
# entry script (relative to routewise/): its Python module, the arguments run.sh passes on,
# and the name its --help shows
ENTRIES = {
    "install": ("install.py", ["install"], "routewise/install"),
    "uninstall": ("install.py", ["uninstall"], "routewise/uninstall"),
    "update": ("install.py", ["update"], "routewise/update"),
    "bin/miss-log": ("miss_log.py", [], "miss-log"),
}


def python_stub(version: tuple[int, int, int]) -> str:
    """A `python3` that reports `version` to the script's `-c` check, and records other calls."""
    return (
        f"#!{sys.executable}\n"
        "import sys, types\n"
        "if sys.argv[4:5] == ['-c']:\n"
        f"    sys.modules['sys'] = types.SimpleNamespace(version_info={version!r}, exit=sys.exit)\n"
        "    exec(sys.argv[5])\n"
        "with open(sys.argv[0] + '.args', 'w') as out:\n"
        "    out.write(''.join(arg + chr(10) for arg in sys.argv[1:]))\n"
    )


def run(
    entry: Path,
    *args: str,
    home: Path,
    shell: list[str] | None = None,
    path: str | None = None,
    env: dict[str, str] | None = None,
    cwd: Path | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run `entry` (under `shell`, else by its #! line) with HOME, PATH and `env` set."""
    env = {**CLEAN_ENV, "HOME": str(home), "PATH": path or CLEAN_ENV["PATH"], **(env or {})}
    command = [*(shell or []), str(entry), *args]
    return subprocess.run(command, env=env, capture_output=True, text=True, check=False, cwd=cwd)


def stub_path(tmp_path: Path, stubs: dict[str, str]) -> str:
    """A PATH holding only `dirname` (the entry scripts call it) and the given stub programs."""
    bin_dir = tmp_path / "stubs"
    bin_dir.mkdir()
    (bin_dir / "dirname").symlink_to(shutil.which("dirname") or "/usr/bin/dirname")
    for name, text in stubs.items():
        (bin_dir / name).write_text(text, encoding="utf-8")
        (bin_dir / name).chmod(0o755)
    return str(bin_dir)


@pytest.mark.parametrize("entry", ENTRIES)
@pytest.mark.parametrize("shell", SHELLS)
def test_help_works_under_each_posix_shell(
    shell: list[str], entry: str, project: Path, tmp_path: Path
) -> None:
    done = run(project / "routewise" / entry, "--help", home=tmp_path / "home", shell=shell)

    assert done.returncode == 0, done.stderr
    assert f"usage: {ENTRIES[entry][2]}" in done.stdout


@pytest.mark.parametrize("shell", SHELLS)
def test_install_check_miss_log_and_uninstall_run_under_each_posix_shell(
    shell: list[str], project: Path, tmp_path: Path
) -> None:
    home = tmp_path / "home"
    folder = project / "routewise"

    installed = run(folder / "install", home=home, shell=shell, cwd=project)
    checked = run(folder / "install", "--check", home=home, shell=shell, cwd=project)
    report = run(folder / "bin/miss-log", "report", home=home, shell=shell, cwd=project)
    removed = run(folder / "uninstall", home=home, shell=shell, cwd=project)

    assert installed.returncode == 0, installed.stderr
    assert (project / "routewise.toml").is_file()
    assert checked.returncode == 0, checked.stdout + checked.stderr
    assert report.returncode == 0, report.stderr
    assert "misses: 0" in report.stdout
    assert removed.returncode == 0, removed.stderr
    assert not (project / "AGENTS.md").exists()
    assert (project / "routewise.toml").is_file()


@pytest.mark.parametrize("entry", ENTRIES)
def test_a_missing_shared_script_exits_2(entry: str, project: Path, tmp_path: Path) -> None:
    (project / "routewise" / "lib" / "run.sh").unlink()

    done = run(project / "routewise" / entry, "--help", home=tmp_path / "home")

    assert done.returncode == CLEAR_ERROR
    assert done.stderr.startswith("routewise: ")
    assert "lib/run.sh is missing; run this from inside the routewise folder" in done.stderr


@pytest.mark.parametrize("entry", ENTRIES)
def test_a_missing_python_module_exits_2(entry: str, project: Path, tmp_path: Path) -> None:
    module, _, _ = ENTRIES[entry]
    (project / "routewise" / "lib" / module).unlink()

    done = run(project / "routewise" / entry, "--help", home=tmp_path / "home")

    assert done.returncode == CLEAR_ERROR
    assert f"lib/{module} is missing" in done.stderr


def test_an_unknown_command_is_refused_by_the_finder(project: Path, tmp_path: Path) -> None:
    done = run(project / "routewise" / "lib" / "run.sh", "bogus", home=tmp_path / "home")

    assert done.returncode == CLEAR_ERROR
    assert done.stderr.startswith("routewise: ")
    assert "bogus" in done.stderr


@pytest.mark.parametrize("entry", ENTRIES)
def test_python3_runs_the_module_isolated_and_without_bytecode(
    entry: str, project: Path, tmp_path: Path
) -> None:
    module, passed, _ = ENTRIES[entry]
    path = stub_path(tmp_path, {"python3": RECORDING})

    done = run(project / "routewise" / entry, "--help", home=tmp_path / "home", path=path)

    assert done.returncode == 0, done.stderr
    args = (tmp_path / "stubs" / "python3.args").read_text(encoding="utf-8").splitlines()
    script = str(project / "routewise" / "lib" / module)
    assert args == ["-E", "-s", "-S", "-B", script, *passed, "--help"]


@pytest.mark.parametrize("entry", ENTRIES)
def test_an_old_python3_falls_back_to_uv(entry: str, project: Path, tmp_path: Path) -> None:
    module, passed, _ = ENTRIES[entry]
    path = stub_path(tmp_path, {"python3": python_stub((3, 10, 14)), "uv": RECORDING})

    done = run(project / "routewise" / entry, "--help", home=tmp_path / "home", path=path)

    assert done.returncode == 0, done.stderr
    args = (tmp_path / "stubs" / "uv.args").read_text(encoding="utf-8").splitlines()
    script = str(project / "routewise" / "lib" / module)
    assert args == [
        *("run", "--no-project", "--no-config", "--python", ">=3.11"),
        *("python", "-E", "-s", "-S", "-B"),
        *(script, *passed, "--help"),
    ]
    assert "routewise: no python3 3.11+; running with uv (it may download a Python)" in done.stderr


def test_without_python_3_11_or_uv_it_exits_2_with_a_hint(project: Path, tmp_path: Path) -> None:
    path = stub_path(tmp_path, {"python3": python_stub((3, 10, 14))})

    done = run(project / "routewise" / "install", "--help", home=tmp_path / "home", path=path)

    assert done.returncode == CLEAR_ERROR
    assert done.stderr == (
        "routewise: needs Python 3.11 or newer as python3, or uv to fetch one "
        "(https://docs.astral.sh/uv/)\n"
    )


def test_python_3_11_is_new_enough(project: Path, tmp_path: Path) -> None:
    path = stub_path(tmp_path, {"python3": python_stub((3, 11, 0)), "uv": RECORDING})

    done = run(project / "routewise" / "install", "--help", home=tmp_path / "home", path=path)

    assert done.returncode == 0, done.stderr
    assert (tmp_path / "stubs" / "python3.args").exists()
    assert not (tmp_path / "stubs" / "uv.args").exists()


def test_a_users_cdpath_does_not_change_the_routewise_folder(project: Path, tmp_path: Path) -> None:
    # CDPATH applies to relative paths only: run `routewise/install` from the project folder,
    # with a CDPATH entry that also holds a `routewise/` (without its installer).
    (tmp_path / "elsewhere" / "routewise").mkdir(parents=True)
    env = {"CDPATH": str(tmp_path / "elsewhere")}

    done = run(Path("routewise/install"), "--check", home=tmp_path / "home", env=env, cwd=project)

    assert done.returncode == 1, done.stderr  # drift: nothing installed yet, in this project
    assert "drift" in done.stdout


def test_paths_with_spaces_work(tmp_path: Path, project: Path) -> None:
    spaced = tmp_path / "my project"
    shutil.copytree(project, spaced, symlinks=True)

    done = run(spaced / "routewise" / "install", home=tmp_path / "home", shell=["/bin/sh"])

    assert done.returncode == 0, done.stderr
    assert (spaced / "routewise.toml").is_file()


def test_pythonpath_cannot_replace_a_standard_module(project: Path, tmp_path: Path) -> None:
    shadow = tmp_path / "shadow"
    shadow.mkdir()
    (shadow / "argparse.py").write_text("raise SystemExit('shadowed argparse ran')\n")

    done = run(
        project / "routewise" / "install",
        "--help",
        home=tmp_path / "home",
        env={"PYTHONPATH": str(shadow)},
    )

    assert done.returncode == 0, done.stderr
    assert "shadowed" not in done.stderr


def test_a_real_run_leaves_no_bytecode_in_the_routewise_folder(
    project: Path, tmp_path: Path
) -> None:
    done = run(project / "routewise" / "install", home=tmp_path / "home")

    assert done.returncode == 0, done.stderr
    assert not list((project / "routewise").rglob("__pycache__"))
