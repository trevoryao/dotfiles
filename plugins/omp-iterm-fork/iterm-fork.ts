import { access } from "node:fs/promises";
import { delimiter, resolve } from "node:path";
import { type ExtensionAPI, type SessionManager, settings } from "@oh-my-pi/pi-coding-agent";
import { getPluginSettings } from "@oh-my-pi/pi-coding-agent/extensibility/plugins/loader";
import { isCompiledBinary } from "@oh-my-pi/pi-utils";
import { classifyMultiplexer, isSsh } from "@oh-my-pi/pi-tui/driver/mux/detect";
import { getActiveProfile, getConfigDirName } from "@oh-my-pi/pi-utils/dirs";

const script = `on run argv
  set sourceId to item 1 of argv
  set placement to item 2 of argv
  set launchCommand to item 3 of argv
  set paneDirection to item 4 of argv
  tell application "iTerm2"
    repeat with sourceWindow in windows
      repeat with sourceTab in tabs of sourceWindow
        repeat with sourceSession in sessions of sourceTab
          if unique id of sourceSession is sourceId then
            if placement is "pane" then
              tell sourceSession
                if paneDirection is "below" then
                  set childSession to split horizontally with same profile command launchCommand
                else
                  set childSession to split vertically with same profile command launchCommand
                end if
              end tell
            else
              tell sourceWindow
                set childTab to create tab with profile (profile name of sourceSession) command launchCommand
              end tell
              set childSession to current session of childTab
            end if
            if childSession is missing value then error "iTerm2 could not start the fork command."
            return unique id of childSession
          end if
        end repeat
      end repeat
    end repeat
    error "The originating iTerm2 session no longer exists."
  end tell
end run`;

// OMP 19.4 CLI arities: its relaunch parser is not exposed to standalone extensions.
const valueFlags: Record<string, true> = {
  "--cwd": true, "--fork": true, "--provider": true, "--model": true,
  "--smol": true, "--slow": true, "--plan": true, "--preset": true,
  "--prewalk-into": true, "--plan-yolo-into": true, "--api-key": true,
  "--system-prompt": true, "--system-prompt-template": true, "--append-system-prompt": true,
  "--provider-session-id": true, "--prompt-cache-key": true, "--session-dir": true, "--export": true,
  "--config": true, "--add-dir": true, "--hook": true, "--extension": true, "-e": true,
  "--trusted-extension": true, "--plugin-dir": true, "--mode": true, "--goal": true,
  "--max-time": true, "--warn-cost": true, "--max-cost": true, "--service-tier": true,
  "--spinner-interval": true, "--max-fps": true, "--motion": true, "--prepaint": true,
  "--models": true, "--tools": true, "--thinking": true, "--skills": true,
  "--approval-mode": true, "--profile": true,
};
const booleanFlags: Record<string, true> = {
  "--help": true, "-h": true, "--version": true, "-v": true, "--allow-home": true,
  "--continue": true, "-c": true, "--from-claude": true, "--from-codex": true,
  "--no-session": true, "--no-tools": true, "--no-lsp": true, "--no-pty": true,
  "--no-judge": true, "--no-spotlight": true, "--offline": true, "--hide-thinking": true,
  "--advisor": true, "--wait-async": true, "--external-thinking": true, "--prewalk": true,
  "--no-prewalk": true, "--plan-yolo": true, "--print": true, "-p": true,
  "--print-thoughts": true, "--no-extensions": true, "--no-skills": true,
  "--no-rules": true, "--no-context-files": true, "--no-title": true, "--no-ui": true,
  "--auto-approve": true, "--yolo": true, "--omp-profile-boundary": true,
};
const selectors: Record<string, true> = { "--resume": true, "-r": true, "--session": true, "--restore": true };
const droppedFlags: Record<string, true> = {
  ...selectors, "--continue": true, "-c": true, "--fork": true,
  "--from-claude": true, "--from-codex": true, "--goal": true,
  "--config": true, "--cwd": true, "--model": true, "--profile": true,
  "--provider": true, "--thinking": true, "--omp-profile-boundary": true,
};

const quote = (value: string) => `'${value.replaceAll("'", "'\\''")}'`;

export default function itermFork(pi: ExtensionAPI) {
  pi.on("input", async (event, ctx) => {
    const match = /^\/fork(?:\s+(pane|tab|here))?\s*$/.exec(event.text);
    if (!match || event.source !== "interactive" || ctx.mode !== "tui" ||
        process.platform !== "darwin" || process.env.TERM_PROGRAM !== "iTerm.app" ||
        !process.env.ITERM_SESSION_ID) return;

    // Leave OMP's existing multiplexer and remote-terminal behavior alone.
    if (classifyMultiplexer(process.env) || isSsh(process.env)) return;
    if (match[1] === "here") return { text: "/fork" };

    try {
      if (!ctx.isIdle() || ctx.hasPendingMessages()) {
        throw new Error("Wait for the current response and queued messages before opening an iTerm2 fork.");
      }
      if (event.images?.length) throw new Error("Fork placement does not accept image attachments.");
      if (!ctx.sessionManager.getSessionFile()) throw new Error("The current session is not persisted.");

      const args: string[] = [];
      let hasCacheKey = false;
      for (let i = 2; i < process.argv.length; i++) {
        const arg = process.argv[i];
        if (arg === "--") break;
        if (!arg.startsWith("-")) continue; // Already-submitted prompts are in the transcript.
        const flag = arg.split("=", 1)[0];
        if (flag === "--api-key") {
          throw new Error("Startup --api-key cannot be exposed in an iTerm2 launch command; use OMP's auth store.");
        }
        const next = process.argv[i + 1];
        const takesValue = !arg.includes("=") && next !== undefined && (
          flag === "--plan" ? !next.startsWith("-") : Object.hasOwn(valueFlags, flag) ||
          (Object.hasOwn(selectors, flag) ? next !== "" && !next.startsWith("-") :
            flag.startsWith("--") && !Object.hasOwn(booleanFlags, flag) && !next.startsWith("-"))
        );
        if (!Object.hasOwn(droppedFlags, flag)) {
          args.push(arg);
          if (takesValue) args.push(next);
          if (flag === "--prompt-cache-key") hasCacheKey = true;
        }
        if (takesValue) i++;
      }

      // OMP 19.4 passes the actual SessionManager through its readonly extension facade.
      // flush is its native persistence barrier; ensureOnDisk alone does not drain appends.
      await (ctx.sessionManager as SessionManager).flush();
      const file = ctx.sessionManager.getSessionFile();
      if (!file) throw new Error("The current session is no longer persisted.");
      const source = resolve(file);
      await access(source);

      const profile = getActiveProfile();
      if (profile) args.push("--profile", profile);
      if (ctx.model) args.push("--model", `${ctx.model.provider}/${ctx.model.id}`);
      const thinking = pi.getThinkingLevel();
      if (thinking !== undefined) args.push("--thinking", thinking);
      if (!hasCacheKey && ctx.sessionManager.getHeader()?.taskPromptCacheKey === undefined) {
        args.push("--prompt-cache-key", ctx.sessionManager.getSessionId());
      }
      args.push("--fork", source);

      const scope: Record<string, string | undefined> = {
        PI_CODING_AGENT_DIR: settings.getAgentDir(),
        PI_CONFIG_DIR: getConfigDirName(),
        OMP_PROFILE: profile,
        PI_PROFILE: profile,
        PI_CONFIG_FILES: settings.getConfigFiles().join(delimiter),
        PI_CODING_AGENT_SESSION_DIR: process.env.PI_CODING_AGENT_SESSION_DIR,
        XDG_DATA_HOME: process.env.XDG_DATA_HOME,
        XDG_STATE_HOME: process.env.XDG_STATE_HOME,
        XDG_CACHE_HOME: process.env.XDG_CACHE_HOME,
      };
      const unset: string[] = [];
      const assignments: string[] = [];
      for (const [key, value] of Object.entries(scope)) {
        if (value) assignments.push(`${key}=${value}`);
        else unset.push("-u", key);
      }
      const executable = isCompiledBinary() ? [process.execPath] : [process.execPath, process.argv[1]];
      const command = ["env", ...unset, ...assignments, ...executable, ...args];
      const shell = `cd -- ${quote(ctx.sessionManager.getCwd())} && exec ${command.map(quote).join(" ")}`;
      // iTerm's command tokenizer rejects nested POSIX quote escapes; transport opaque bytes instead.
      const payload = Buffer.from(shell).toString("base64");
      const placement = match[1] ?? "pane";
      const direction = placement === "pane"
        ? (await getPluginSettings("omp-iterm-fork", ctx.cwd)).paneDirection ?? "below"
        : "below";
      if (direction !== "below" && direction !== "beside") {
        throw new Error("iTerm fork paneDirection must be below or beside.");
      }
      const result = await pi.exec("/usr/bin/osascript", [
        "-e", script, process.env.ITERM_SESSION_ID.split(":").at(-1)!, placement,
        `/bin/sh -c 'exec /bin/sh -c "$(printf %s ${payload} | /usr/bin/base64 -D)"'`,
        direction,
      ], { timeout: 15_000 });
      if (result.code !== 0 || !result.stdout.trim()) {
        throw new Error(result.stderr.trim() || "iTerm2 did not acknowledge creating the fork.");
      }
      ctx.ui.notify(`Opened an iTerm2 ${placement}; this session continues here.`, "info");
    } catch (error) {
      ctx.ui.notify(`Could not open iTerm2 fork: ${error instanceof Error ? error.message : String(error)}`, "error");
    }
    return { handled: true };
  });
}
