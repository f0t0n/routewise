A small patch to 0.5.0. Nothing routewise writes into your project changes: on an up-to-date 0.5.0 project, the update ends with `routewise: nothing to change` from the new install.

## Fixed

- **The install and update lines work in zsh.** The README's copy-paste lines now quote curl's values: `--proto '=https' --proto-redir '=https'`. Unquoted, zsh (the default shell on macOS) read `=https` as the path of a command named `https` and stopped with `zsh: https not found`. The README and the 0.5.0 release notes on GitHub were fixed the same day; this release puts the fixed README in the download too. `routewise/update` itself was never affected: it starts curl without a shell.
- **`routewise/update` in a git submodule says how to update it.** It still refuses, before downloading anything, and changes nothing. Instead of calling the submodule a clone, the message now gives the commands for the version you asked for, ready to paste:

  ```
  routewise: /path/to/app/routewise is a git submodule; update it with git: git -C /path/to/app/routewise fetch --tags && git -C /path/to/app/routewise checkout v0.5.1, then /path/to/app/routewise/install, and commit the new submodule commit
  ```

  The paths are absolute and shell-quoted, so the line is safe to paste from any folder, whatever the submodule is called.

## Update

From 0.5.0, from the project root:

```sh
routewise/update 0.5.1
```

In a submodule, run the git commands the message gives, then commit the new submodule commit. From 0.4.x or older, use the one-time chain in the README's "Updating" section, with `v=0.5.1`.

Full list: [CHANGELOG](https://github.com/f0t0n/routewise/blob/v0.5.1/CHANGELOG.md).
