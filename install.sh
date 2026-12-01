#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

usage() {
  cat <<'HELP'
Usage: ./install.sh [all|deps|link|agents|preferences TARGET ACTION]
  all                    Install dependencies, then create links; no preference writes.
  deps                   Install Homebrew packages and shell plugins (network access).
  link                   Create Stow links only; no downloads or preference writes.
  agents                 Install selected OMP plugins (requires link, bun, omp; network).
  preferences TARGET ACTION
                         TARGET: omp, vscode, cursor, vscode-keybindings,
                                 cursor-keybindings, iterm2; ACTION: pull, diff, push.
HELP
}

checkout() {
  local url="$1" destination="$2"
  if [[ -d "$destination/.git" ]]; then
    return
  fi
  if [[ -e "$destination" || -L "$destination" ]]; then
    printf 'Leaving existing path untouched: %s\n' "$destination" >&2
    return 1
  fi
  mkdir -p "$(dirname -- "$destination")"
  git clone --depth=1 -- "$url" "$destination"
}

install_dependencies() {
  command -v brew >/dev/null 2>&1 || {
    echo 'Homebrew is required; install it before running ./install.sh deps.' >&2
    return 1
  }
  brew bundle --file="$ROOT/Brewfile"

  local oh_my_zsh="$HOME/.oh-my-zsh"
  if [[ ! -e "$oh_my_zsh" && ! -L "$oh_my_zsh" ]]; then
    checkout https://github.com/ohmyzsh/ohmyzsh.git "$oh_my_zsh"
  fi
  if [[ ! -f "$oh_my_zsh/oh-my-zsh.sh" ]]; then
    echo 'Oh My Zsh is missing or incomplete; existing files were not changed.' >&2
    return 1
  fi

  local plugins="${ZSH_CUSTOM:-$oh_my_zsh/custom}/plugins"
  checkout https://github.com/zsh-users/zsh-autosuggestions.git "$plugins/zsh-autosuggestions"
  checkout https://github.com/MichaelAquilina/zsh-you-should-use.git "$plugins/you-should-use"
}

link_packages() {
  command -v stow >/dev/null 2>&1 || {
    echo 'GNU Stow is required; run ./install.sh deps first.' >&2
    return 1
  }
  local failed=0 package
  mkdir -p -m 700 "$HOME/.gnupg"
  for package in zsh git vim gh shell omp ssh claude pi ponytail nvm rbenv gnupg iterm2; do
    if ! (cd -- "$ROOT" && stow --no-folding --target="$HOME" "$package"); then
      printf 'Stow could not link %s; resolve conflicts and retry.\n' "$package" >&2
      failed=1
    fi
  done
  if (( failed )); then
    return 1
  fi

  if [[ ! -e "$HOME/.gitconfig" && ! -L "$HOME/.gitconfig" ]]; then
    printf '[include]\n\tpath = ~/.config/git/personal.inc\n' > "$HOME/.gitconfig"
  elif ! grep -Fq '.config/git/personal.inc' "$HOME/.gitconfig"; then
    echo 'Add ~/.config/git/personal.inc as an include in the existing local ~/.gitconfig.'
  fi

  if [[ ! -e "$HOME/.ssh/config" && ! -L "$HOME/.ssh/config" ]]; then
    mkdir -p -m 700 "$HOME/.ssh"
    (
      umask 077
      set -o noclobber
      cat > "$HOME/.ssh/config" <<'SSHCONFIG'
Host *
    Include ~/.ssh/config.d/early
Host *
    Include ~/.orbstack/ssh/config
Host *
    Include ~/.ssh/personal.conf
Host *
    Include ~/.ssh/config.d/hosts
SSHCONFIG
    )
  elif ! grep -Fq '.ssh/personal.conf' "$HOME/.ssh/config"; then
    echo 'Preserve the local ~/.ssh/config and include ~/.ssh/personal.conf before work host settings.'
  fi

  if [[ ! -e "$HOME/.zshrc" && ! -L "$HOME/.zshrc" ]]; then
    cat > "$HOME/.zshrc" <<'ZSHRC'
export ZSH="${ZSH:-$HOME/.oh-my-zsh}"
[[ -r "$HOME/.zshrc.dotfiles" ]] && source "$HOME/.zshrc.dotfiles"
[[ -r "$ZSH/oh-my-zsh.sh" ]] && source "$ZSH/oh-my-zsh.sh"
[[ -r "$HOME/.zsh/personal-late.zsh" ]] && source "$HOME/.zsh/personal-late.zsh"
[[ -r "$HOME/.config/shell/work.zsh" ]] && source "$HOME/.config/shell/work.zsh"
ZSHRC
  else
    if ! grep -Fq '.zshrc.dotfiles' "$HOME/.zshrc"; then
      echo 'Add ~/.zshrc.dotfiles before Oh My Zsh loads its theme and plugins.'
    fi
    if ! grep -Fq '.zsh/personal-late.zsh' "$HOME/.zshrc"; then
      echo 'Add ~/.zsh/personal-late.zsh at the root end after managed shell blocks.'
    fi
    if ! grep -Fq '.config/shell/work.zsh' "$HOME/.zshrc"; then
      echo 'Optionally source ~/.config/shell/work.zsh after personal-late at the root end.'
    fi
  fi
  echo 'Links created. Restart the shell or source ~/.zshrc.'
}

mode="${1:-all}"
case "$mode" in
  -h|--help|help)
    usage
    ;;
  all|deps|link)
    [[ $# -le 1 ]] || { usage >&2; exit 2; }
    case "$mode" in
      all) install_dependencies; link_packages ;;
      deps) install_dependencies ;;
      link) link_packages ;;
    esac
    ;;
  agents)
    [[ $# -eq 1 ]] || { usage >&2; exit 2; }
    "$ROOT/scripts/install-omp-plugins.sh"
    ;;
  preferences)
    [[ $# -eq 3 ]] || { usage >&2; exit 2; }
    case "$2:$3" in
      omp:pull|omp:diff|omp:push|vscode:pull|vscode:diff|vscode:push|cursor:pull|cursor:diff|cursor:push|vscode-keybindings:pull|vscode-keybindings:diff|vscode-keybindings:push|cursor-keybindings:pull|cursor-keybindings:diff|cursor-keybindings:push|iterm2:pull|iterm2:diff|iterm2:push)
        "$ROOT/shell/bin/agent-config" "$2" "$3"
        ;;
      *) usage >&2; exit 2 ;;
    esac
    ;;
  *)
    usage >&2
    exit 2
    ;;
esac
