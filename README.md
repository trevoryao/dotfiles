# Personal dotfiles

Personal shell, Git, Vim, GitHub CLI, agent instructions, runtime choices, and portable application preferences managed with GNU Stow. Mixed application-written files are not linked wholesale; only reviewed preferences are projected into live settings.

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

The personal `ssh/` package owns `~/.ssh/personal.conf`, containing generic defaults and GitHub settings. The shared `~/.ssh/config` remains a local regular-file loader so external setup tools cannot write through it into this repository. Fresh installs create the loader; existing roots are preserved. Optional work includes are linked individually from the private checkout; generated development-tool and VM fragments remain app-owned.

Personal OMP instructions at `~/.omp/agent/RULES.md` and rules under `~/.omp/agent/rules/` are linked individually. The documentation-change rule is always applied, has no trigger condition or path scope, and covers all documentation. OMP backups and their existing LaunchAgent also belong to `omp/`; archives remain private under `~/.omp/backups/config/`. Stow links the job declaration without loading or unloading it.

The always-on commit-completion rule grants standing approval to commit and push requested repository changes unless the user explicitly asks for review first or restricts committing or pushing. Completion requires focused checks, a successful push, and confirmation that the live remote branch matches local HEAD; unrelated user changes remain untouched.

## Apply portable preferences

Preference files are not Stow links to live application settings. Apply only when requested:

```bash
./install.sh preferences omp pull
./install.sh preferences vscode diff
./install.sh preferences cursor push
```

The `omp`, `vscode`, `cursor`, `vscode-keybindings`, `cursor-keybindings`, and `iterm2` targets support `pull`, `diff`, and `push`. `pull` projects only reviewed, typed fields. `push` preserves unrelated live settings; OMP updates use native `omp config set` operations rather than replacing the whole configuration. OMP conversion uses Mike Farah `yq`. Editor JSONC comments and formatting are removed on push, while unowned settings are retained. The separate keybinding targets own the selected user keybinding arrays.

The OMP projection includes the selected memory backend/scoping, command and skill discovery, edit/LSP behavior, and dictation language; an empty `stt.language` preserves automatic detection. Provider definitions and model routing are not public preferences.

The `iterm2` target reads the active native defaults domain, not a potentially stale disk plist. Its snapshot contains selected default-profile appearance/scrollback and global preferences, not profile GUIDs, names, history, or session state. Initialize iTerm2 once on a fresh host, then quit it before `push`; the command refuses while iTerm2 is running and imports the full merged native domain while retaining unrelated values.

Synchronization checks input snapshots and serializes its own writers. Originals and conflict recovery copies stay outside Git worktrees under `~/.cache/agent-config/`, with directory mode `0700` and file mode `0600`. Live settings resolving into the portable repository are rejected; external live symlink targets remain separate from their links. Updates to existing editor and portable preference files use atomic exchange to preserve displaced content on conflicts.

OMP updates are per-key, not a globally atomic batch. A failed batch attempts to restore previously written keys only while their values still match this operation. Other applications do not share the synchronization lock or expose conditional writes, so same-key concurrent changes still require care; recovery copies do not make application writes transactional.

Unknown live values are ignored. Unknown or invalid tracked values fail before a live write. Extend the allowlist only when a specific preference is reviewed for portable use.

## Agent instructions and local defaults

The `claude/` package owns personal `~/.claude/CLAUDE.md` and the existing manual cleanup script. Linking does not run cleanup. The `pi/` package preserves the legacy Sophie prompt as source without enabling a Pi runtime. `ponytail/` preserves the `lite` default.

`nvm/` and `rbenv/` preserve the selected default versions; they do not install the version managers or language runtimes. `gnupg/` owns only `gpg-agent.conf` and `common.conf`, never keys, trust databases, sockets, or credentials. The installer creates a new `~/.gnupg` with mode `0700`; pinentry is installed by `deps`. The existing GPG cache policy remains **34,560,000 seconds (400 days)**; this migration does not change it.

`~/.nvm/alias/default` and `~/.rbenv/version` are deliberate tracked exceptions to the local-loader policy. Commands such as `nvm alias default ...` and `rbenv global ...` can write through their symlinks and dirty this checkout. Treat those changes as edits to the managed runtime defaults: review, commit, and push them when intentional; they are not isolated machine-local overrides.


## Caffeinate plugin

`plugins/pi-caffeinated/` vendors the MIT-licensed `pi-caffeinated` v0.1.2 with OMP compatibility changes: SDK namespaces, `Bun.stringWidth`, and a native modal host using `onKey`. The original modal artwork is retained; completion or cancellation of the custom view stops its animation and keep-awake process in `finally`. Escape uses canonical OMP key events rather than raw terminal bytes.

After `link`, install the selected OMP plugins and start a new OMP session:

```bash
./install.sh agents
```

`omp/.omp/plugins/package.json` and `bun.lock` own the plugin selection: Ponytail is pinned to commit `356918e`, and both local plugins use their tracked source paths. The explicit `agents` stage runs a frozen Bun install with lifecycle scripts disabled, then registers both local plugins through OMP. It requires Bun and OMP; `link` never installs plugins. OMP versions, model roles, and routing remain unchanged. `/caffeinate` opens the keep-awake modal; Escape stops it. The upstream MIT license remains beside the vendored source.

On macOS with OMP configured and the package linked, verify native completion, modal rendering, and Escape cleanup without calling a model:

```bash
python3 plugins/pi-caffeinated/smoke.py
```

## Fork into native iTerm2 panes and tabs

The explicit `agents` stage above also installs and registers `omp-iterm-fork`. Start a new OMP session after installing.

In native iTerm2, `/fork` and `/fork pane` open a pane below the current session; set the plugin's `paneDirection` to `beside` in `/settings` for a side-by-side split. `/fork tab` opens a new tab; `/fork here` forks in the current pane instead. For new panes and tabs, the parent stays open and the child inherits its saved history, current model, thinking level, and working directory. Remote sessions and terminal multiplexers retain OMP's built-in behavior.

Verify with the native OMP executable; the smoke option creates and cleans up a separate iTerm2 test window without calling a model:

```bash
ITERM_FORK_SMOKE=1 omp --print --extension "$PWD/tests/iterm-fork.test.ts" --no-skills --no-rules --no-context-files --no-lsp --no-title --tools '' check
```

## Keep background jobs awake

Stowing `omp/` links `background-awake.ts`. On macOS it prevents idle system sleep while this session has running background jobs, without preventing display sleep. Completion, cancellation, failure, session switching, and shutdown release the assertion.

```bash
omp --print --extension "$PWD/tests/background-awake.test.ts" --no-skills --no-rules --no-context-files --no-lsp --no-title --tools '' check
```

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
| `omp/` | `~/.config/omp/portable.yml`, `~/.omp/agent/RULES.md`, `~/.omp/agent/extensions/`, `~/.omp/agent/rules/`, `~/.omp/backup-config.sh`, `~/Library/LaunchAgents/com.trevor.omp-config-backup.plist` | Portable preferences, personal instructions/rules, and private local backup automation; live application settings remain separate |
| `ssh/` | `~/.ssh/personal.conf` | Personal SSH settings included by the local writable root; no keys or generated host fragments |
| `vscode/` | Managed by `agent-config` | Reviewed Code and Cursor settings and user keybindings |
| `iterm2/` | `~/.config/iterm2/portable.plist` | Selected portable iTerm2 preferences; not the mixed live plist |
| `claude/` | `~/.claude/CLAUDE.md`, `~/.claude/cleanup.sh` | Personal instructions and the existing manual cleanup command |
| `pi/` | `~/.pi/agent/prompts/sophie.md` | Preserved legacy personal prompt |
| `ponytail/` | `~/.config/ponytail/config.json` | Personal default mode |
| `nvm/`, `rbenv/` | `~/.nvm/alias/default`, `~/.rbenv/version` | Selected runtime defaults |
| `gnupg/` | `~/.gnupg/gpg-agent.conf`, `~/.gnupg/common.conf` | Non-key GPG configuration |

The `trevoryao` theme file is preserved unchanged. Its agnoster-derived origin and the MIT notice from Oh My Zsh are documented in `LICENSES/`.

The installer stages, typed preference projection, and publication-guard approach were independently implemented after reviewing [Kye's Stow-based dotfiles](https://github.com/tkh44/dotfiles). That repository is cited as design inspiration; its implementation is not copied or relicensed here.
