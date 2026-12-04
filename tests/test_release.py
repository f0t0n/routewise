"""A release archive ships only the runtime files (spec R1), and they are the files tested.

The check works on top-level entries: a new file inside a shipped folder (lib/, roles/, ...)
ships by design, and a folder marked export-ignore drops everything inside it.
"""

import io
import re
import shutil
import subprocess
import tarfile
import tomllib
from pathlib import Path

import pytest
from conftest import COPY, HOME, SHIPPED_DOCS, run


def git(*args: str, stdin: str | None = None) -> str:
    result = subprocess.run(
        ["git", "-C", str(HOME), *args], input=stdin, capture_output=True, text=True, check=True
    )
    return result.stdout


def test_a_release_archive_ships_exactly_the_runtime_files():
    if not (HOME / ".git").exists():
        pytest.skip("not a git checkout (for example an extracted archive)")
    top = sorted({path.split("/")[0] for path in git("ls-files").splitlines()})

    attributes = git("check-attr", "export-ignore", "--stdin", stdin="\n".join(top) + "\n")
    shipped = {
        line.split(": ")[0] for line in attributes.splitlines() if line.endswith(": unspecified")
    }

    assert shipped == set(COPY) | set(SHIPPED_DOCS)


def readme() -> str:
    return (HOME / "README.md").read_text(encoding="utf-8")


def install_block() -> str:
    """The shell block with the download in the README's "Install into a project" section."""
    heading = "\n## Install into a project\n"
    assert heading in readme(), "README: no '## Install into a project' section"
    section = readme().split(heading, 1)[1].split("\n## ", 1)[0]
    blocks = [b for b in re.findall(r"```sh\n(.*?)```", section, re.DOTALL) if "curl " in b]
    assert len(blocks) == 1, "README: the install section needs exactly one shell block with curl"
    return blocks[0]


def test_the_readme_installs_the_current_version():
    block = install_block()
    version = tomllib.loads((HOME / "pyproject.toml").read_text(encoding="utf-8"))["project"][
        "version"
    ]

    assert re.findall(r"^v=(\S+)$", block, re.MULTILINE) == [version], block
    assert "/archive/refs/tags/v$v.tar.gz" in block, block
    assert set(re.findall(r"^\s*v=(\S+)$", readme(), re.MULTILINE)) == {version}


def test_the_readme_install_never_runs_an_older_copy():
    chain = install_block().strip().splitlines()[-1]

    assert chain.startswith("mkdir routewise && curl -fsSL "), chain
    assert chain.endswith(" && routewise/install"), chain
    assert " mv " not in chain, chain


def test_the_readme_never_maps_a_release_to_an_approved_version():
    """R14 audit: the version to approve comes from the person, never from a release number."""
    updating = readme().split("\n## Updating\n", 1)[1].split("\n## ", 1)[0]

    assert "approved_rules_version" in updating
    assert "for 0.2.x" not in updating and "for 0.3.x" not in updating
    assert "ask the person" in updating
    assert "judge` row" not in updating


def version() -> str:
    return tomllib.loads((HOME / "pyproject.toml").read_text(encoding="utf-8"))["project"][
        "version"
    ]


def test_the_readme_install_fetches_over_https_only_and_checks_the_unpacked_folder():
    """R15: the same curl flags as `update`, and no run of a folder the download left empty."""
    chain = install_block().strip().splitlines()[-1]

    assert "curl -fsSL --proto '=https' --proto-redir '=https' " in chain, chain
    assert chain.endswith(" && [ -f routewise/install ] && routewise/install"), chain


def test_the_readme_updates_with_the_update_command_at_the_current_version():
    updating = readme().split("\n## Updating\n", 1)[1].split("\n## ", 1)[0]

    assert set(re.findall(r"routewise/update (\S+)", readme())) == {version()}
    assert f"routewise/update {version()}" in updating


def test_no_shipped_doc_names_the_removed_uninstall_flag():
    """R15: `--uninstall` is gone; only the changelog may still name it."""
    docs = ["README.md", "ADOPT.md", "AGENTS.md", *SHIPPED_DOCS]
    named = [d for d in dict.fromkeys(docs) if d != "CHANGELOG.md" and (HOME / d).is_file()]

    assert [d for d in named if "--uninstall" in (HOME / d).read_text(encoding="utf-8")] == []


def tree(root: Path) -> dict[str, bytes]:
    """Every file under `root` outside `routewise/`, by relative path."""
    return {
        p.relative_to(root).as_posix(): p.read_bytes()
        for p in sorted(root.rglob("*"))
        if p.is_file() and p.relative_to(root).parts[0] != "routewise"
    }


def test_install_and_uninstall_write_exactly_what_0_4_0_wrote(project: Path, tmp_path: Path):
    """R15 changes the commands, not what they write: the same project, set up by 0.4.0 and
    by this tree, holds the same bytes after install and after uninstall."""
    if not (HOME / ".git").exists():
        pytest.skip("not a git checkout (for example an extracted archive)")
    tagged = subprocess.run(
        ["git", "-C", str(HOME), "rev-parse", "-q", "--verify", "v0.4.0"],
        capture_output=True,
        check=False,
    )
    if tagged.returncode != 0:
        pytest.skip("no v0.4.0 tag in this clone (git fetch --tags)")
    old = tmp_path / "old"
    (old / "routewise").mkdir(parents=True)
    archive = subprocess.run(
        ["git", "-C", str(HOME), "archive", "--format=tar", "v0.4.0"],
        capture_output=True,
        check=True,
    ).stdout
    subprocess.run(["tar", "-x", "-C", str(old / "routewise")], input=archive, check=True)
    for root in (old, project):
        (root / "AGENTS.md").write_text("# My project\n\nOwn text.\n", encoding="utf-8")
    home = tmp_path / "home"

    for root in (old, project):
        assert run(root, "install", home=home).returncode == 0
    assert tree(project) == tree(old)

    assert run(old, "install", "--uninstall", home=home).returncode == 0
    assert run(project, "uninstall", home=home).returncode == 0
    assert tree(project) == tree(old)


def test_the_one_time_update_from_0_4_fetches_over_https_and_checks_before_deleting():
    """The by-hand chain for 0.4.x deletes routewise/ only after the new release is there."""
    updating = readme().split("\n## Updating\n", 1)[1].split("\n## ", 1)[0]
    chains = [line for line in updating.splitlines() if line.startswith("mkdir routewise.new ")]

    assert len(chains) == 1, chains
    assert "curl -fsSL --proto '=https' --proto-redir '=https' " in chains[0]
    assert "&& [ -f routewise.new/install ] && rm -rf routewise &&" in chains[0]


def test_no_doc_says_a_submodule_needs_project_or_loses_its_miss_log():
    """R15 decision 7: a submodule of the project runs with the default root."""
    stale = ("misses go unlogged", "miss-log calls are refused", "submodule holds `.git` too")
    for doc in ("README.md", "CHANGELOG.md", "ADOPT.md"):
        text = (HOME / doc).read_text(encoding="utf-8")
        assert [s for s in stale if s in text] == [], doc


def download_lines(text: str) -> list[str]:
    """The copy-paste download lines in `text` (a README or release notes)."""
    return [
        line for line in text.splitlines() if line.startswith("mkdir routewise") and "curl " in line
    ]


def pasted_chains() -> list[tuple[str, str]]:
    """Every copy-paste download line in the README and the release notes, with its file."""
    found = []
    for doc in [HOME / "README.md", *sorted((HOME / "tasks").glob("release-*.md"))]:
        if doc.name < "release-0.5.0.md" and doc.name != "README.md":
            continue  # older notes are history; 0.5.0 is the first with these flags
        found += [(doc.name, line) for line in download_lines(doc.read_text(encoding="utf-8"))]
    return found


def archived_readme(ref: str = "HEAD") -> list[tuple[str, str]]:
    """The download lines of the README inside `git archive <ref>`, the copy a release ships
    (spec R16: the v0.5.0 archive kept the unquoted line after main was fixed)."""
    if not (HOME / ".git").exists():
        pytest.skip("not a git checkout (for example an extracted archive)")
    tar = subprocess.run(
        ["git", "-C", str(HOME), "archive", "--format=tar", ref],
        capture_output=True,
        check=True,
    ).stdout
    with tarfile.open(fileobj=io.BytesIO(tar)) as archive:
        member = archive.extractfile("README.md")
        assert member is not None, "README.md is not in the archive"
        text = member.read().decode("utf-8")
    return [(f"{ref}:README.md", line) for line in download_lines(text)]


def check_in_shell(shell: str, chains: list[tuple[str, str]]) -> None:
    """Each line's curl call, run in `shell` with `curl` stubbed, gets the https-only flags."""
    assert chains, "no download line found"
    for doc, line in chains:
        command = "curl " + line.split("curl ", 1)[1].split(" | ", 1)[0]
        script = 'curl() { printf "%s\\n" "$@"; }; v=0.5.0; ' + command
        done = subprocess.run([shell, "-c", script], capture_output=True, text=True, check=False)
        assert done.returncode == 0, (doc, shell, done.stderr)
        assert done.stdout.splitlines()[:6] == [
            *("-fsSL", "--proto", "=https", "--proto-redir", "=https"),
            "https://github.com/f0t0n/routewise/archive/refs/tags/v0.5.0.tar.gz",
        ], (doc, shell, done.stdout)


@pytest.mark.parametrize("shell", ["sh", "bash", "dash", "zsh"])
def test_the_pasted_download_lines_work_in_every_common_shell(shell: str):
    """A person pastes these lines into their own shell. zsh turns an unquoted `=https` into the
    path of a command named `https` and stops the line (found on 0.5.0's release notes)."""
    if not shutil.which(shell):
        pytest.skip(f"{shell} is not installed")
    check_in_shell(shell, pasted_chains())


@pytest.mark.parametrize("shell", ["sh", "bash", "dash", "zsh"])
def test_the_released_readme_works_in_every_common_shell(shell: str):
    """The README a release download holds, not only the one on main (spec R16)."""
    if not shutil.which(shell):
        pytest.skip(f"{shell} is not installed")
    chains = archived_readme()
    assert not [line for _, line in chains if "--proto =https" in line], chains
    check_in_shell(shell, chains)


def test_tmp_is_ignored_in_every_clone():
    """Host scripts and their logs live in tmp/ (spec R16); the root .gitignore must say so, since
    a tmp/.gitignore of its own is not in a fresh clone."""
    assert "/tmp/" in (HOME / ".gitignore").read_text(encoding="utf-8").splitlines()
