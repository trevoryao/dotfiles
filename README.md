# Personal dotfiles

Portable shell, Git, Vim, GitHub CLI, OMP, and editor preferences managed with GNU Stow. Application-written files are not linked wholesale; only reviewed preferences are projected into live agent and editor settings.

## Install and link

Run from this checkout:

```bash
./install.sh deps
./install.sh link
```

`deps` uses Homebrew and network access to install the curated packages, Oh My Zsh, and the two selected shell plugins. `link` is offline: it only requires GNU Stow, creates individual links with `--no-folding`, and never uses `--adopt`. It does not install, download, or apply preferences. Any conflict is reported and returns nonzero; resolve the existing file manually and retry.

The installer leaves an existing `~/.zshrc` unchanged. On a fresh host, `link` creates a loader that sources `.zshrc.dotfiles` before Oh My Zsh, then `.zsh/personal-late.zsh` and the optional work fragment at the root end. For an existing loader, preserve its content and add these at the indicated boundaries:

```zsh
# Before Oh My Zsh initializes its theme and plugins:
[[ -r "$HOME/.zshrc.dotfiles" ]] && source "$HOME/.zshrc.dotfiles"

# At root EOF, after tool-managed shell blocks:
[[ -r "$HOME/.zsh/personal-late.zsh" ]] && source "$HOME/.zsh/personal-late.zsh"
[[ -r "$HOME/.config/shell/work.zsh" ]] && source "$HOME/.config/shell/work.zsh"
```

The personal late fragment preserves the user-bin and PNPM paths and loads an existing NVM install only when no `nvm` function is already defined. The optional work fragment is outside this checkout and is not required for the public setup.

Generic Git behavior is tracked in `git/.config/git/personal.inc`. The program-written `~/.gitconfig` stays local and includes `~/.config/git/personal.inc`; fresh installs create this small regular-file loader, while existing roots are preserved. The personal include optionally loads `~/.gitconfig.local` for identity and machine-specific entries. GitHub CLI authentication at `~/.config/gh/hosts.yml` is not tracked.

## Apply portable preferences

Preference files are not Stow links to live application settings. Apply only when requested:

```bash
./install.sh preferences omp pull
./install.sh preferences vscode diff
./install.sh preferences cursor push
```

The `omp`, `vscode`, and `cursor` targets support `pull`, `diff`, and `push`. `pull` projects only typed, allowlisted fields. `push` merges those fields and preserves unrelated live keys; the original live file is saved privately before a write. OMP conversion uses Mike Farah `yq`. Editor JSONC comments and formatting are removed on push, while unowned values are retained.

Unknown live values are ignored. Unknown or invalid tracked values fail before a live write. Extend the allowlist only when a specific preference is reviewed for portable use.

## Check changes before publication

Install both local hooks explicitly after `deps`:

```bash
pre-commit install
pre-commit install --hook-type pre-push
```

The commit hook scans changed index blobs; the pre-push hook scans all reachable history, including removed files. Both checks also block private/state paths and disclosure matches. Run them directly when needed:

```bash
python3 scripts/publication-check.py staged
python3 scripts/publication-check.py history
```

Checks require Gitleaks 8.24.3 or newer and a valid policy file outside the checkout at `~/.config/dotfiles/publication-policy.json`. The file must contain a JSON array of nonempty regular-expression strings; `[]` is valid only when no extra local rules are required. Keep local patterns private and do not copy them into this repository. An absolute external path can be selected with `PUBLICATION_POLICY_FILE`.

Gitleaks uses its default rules, suppresses scanner output, and cannot be bypassed by repository ignore/allow files. Generic disclosure checks reject private configuration/state paths, private-network URLs, and internal-host suffixes; the external policy supplies additional local expressions. Neither a clean scan nor CI replaces private review of the complete staged diff and reachable history.

CI requires the `PUBLICATION_PATTERNS_JSON` secret as a JSON array. It materializes that value only in a temporary external file. Checks fail closed when the policy is absent or invalid; fork workflows without the secret cannot pass these jobs. Run the tests locally with:

```bash
python3 -m unittest discover -s tests -v
```

## Tracked packages

| Package | Target | Contents |
| --- | --- | --- |
| `zsh/` | `~/.zshrc.dotfiles`, `~/.zsh/personal-late.zsh`, `~/.hushlogin`, `~/.oh-my-zsh/custom/themes/` | Pre/post shell fragments, login-banner preference, and `trevoryao` theme |
| `git/` | `~/.config/git/personal.inc`, `~/.config/git/ignore` | Generic Git preferences and global ignore rule; the shared root remains local |
| `vim/` | `~/.vimrc` | Indentation and display preferences |
| `gh/` | `~/.config/gh/config.yml` | Non-auth GitHub CLI preferences |
| `shell/` | `~/bin/agent-config` | Typed preference projection tool |
| `omp/` | `~/.config/omp/portable.yml` | OMP preference source; live OMP settings remain separate |
| `vscode/` | Managed by `agent-config` | Code and Cursor allowlisted JSON settings |

The `trevoryao` theme file is preserved unchanged. Its agnoster-derived origin and the MIT notice from Oh My Zsh are documented in `LICENSES/`.

The installer stages, typed preference projection, and publication-guard approach were independently implemented after reviewing [Kye's Stow-based dotfiles](https://github.com/tkh44/dotfiles). That repository is cited as design inspiration; its implementation is not copied or relicensed here.
