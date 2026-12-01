#!/bin/bash
# Cleans up Claude Code session data and todos older than 30 days.
# Preserves: memory/, settings, CLAUDE.md, plugins, and all non-session files.

set -euo pipefail

CLAUDE_DIR="$HOME/.claude"
AGE_DAYS=30

echo "=== Claude Code Cleanup (files older than ${AGE_DAYS} days) ==="
echo ""

# 1. Clean old session JSONL files under projects/
echo "--- Session logs (*.jsonl) ---"
find "$CLAUDE_DIR/projects" -name "*.jsonl" -mtime +${AGE_DAYS} -print -delete 2>/dev/null | wc -l | xargs -I{} echo "  Deleted {} session log files"

# 2. Clean old session UUID directories under projects/ (but never delete 'memory' dirs)
echo "--- Session directories ---"
find "$CLAUDE_DIR/projects" -mindepth 2 -maxdepth 2 -type d ! -name "memory" -mtime +${AGE_DAYS} -print -delete 2>/dev/null | wc -l | xargs -I{} echo "  Deleted {} session directories"

# 3. Clean old todo files
echo "--- Todos ---"
find "$CLAUDE_DIR/todos" -type f -mtime +${AGE_DAYS} -print -delete 2>/dev/null | wc -l | xargs -I{} echo "  Deleted {} todo files"

# 4. Clean old plans
echo "--- Plans ---"
find "$CLAUDE_DIR/plans" -type f -mtime +${AGE_DAYS} -print -delete 2>/dev/null | wc -l | xargs -I{} echo "  Deleted {} plan files"

# 5. Clean plugin cache (re-downloads as needed)
echo "--- Plugin cache ---"
if [ -d "$CLAUDE_DIR/plugins/cache" ]; then
    du -sh "$CLAUDE_DIR/plugins/cache" | awk '{print "  Clearing " $1 " of plugin cache"}'
    rm -rf "$CLAUDE_DIR/plugins/cache"
fi

# 6. Report final size
echo ""
echo "=== Done ==="
du -sh "$CLAUDE_DIR" | awk '{print "Total .claude size: " $1}'
