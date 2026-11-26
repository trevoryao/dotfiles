[http]
	postBuffer = 524288000

[mergetool]
	keepBackup = false

[core]
	pager = delta
	editor = vim
	whitespace = trailing-space,space-before-tab
	excludesFile = ~/.config/git/ignore
	untrackedCache = true
	sparseCheckoutCone = true

[diff]
	mnemonicprefix = true

[push]
	default = simple
	negotiate = true

[merge]
	stat = true

[credential]
	helper = osxkeychain

[url "git@github.com:"]
	insteadOf = https://github.com/

[feature]
	manyFiles = true

[commit]
	gpgsign = true

[tag]
	gpgsign = true

[pull]
	rebase = false
	ff = true

[filter "lfs"]
	clean = git-lfs clean -- %f
	smudge = git-lfs smudge -- %f
	process = git-lfs filter-process
	required = true

[index]
	sparse = true

[fetch]
	writeCommitGraph = true

[rerere]
	enabled = true

[gc]
	reflogExpire = 30.days
	reflogExpireUnreachable = 14.days
	worktreePruneExpire = 14.days

[include]
	path = ~/.gitconfig.local
