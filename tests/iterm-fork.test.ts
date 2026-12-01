// Run with OMP, not Bun: these checks exercise the installed host's session API.
// omp --print --trusted-extension "$PWD/tests/iterm-fork.test.ts" --no-skills --no-rules --no-context-files --no-lsp --no-title --tools '' check
// Set ITERM_FORK_SMOKE=1 to also create and clean up a real iTerm2 test window.
import assert from "node:assert/strict";
import { mkdtemp, mkdir, readFile, rm, watch, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { type ExtensionAPI, type ExtensionContext, type InputEvent, SessionManager, settings } from "@oh-my-pi/pi-coding-agent";
import { MULTIPLEXER_ENV_KEYS } from "@oh-my-pi/pi-tui/driver/mux/detect";
import itermFork from "../omp/.omp/agent/extensions/iterm-fork";

export default function checks(pi: ExtensionAPI) {
  pi.on("session_start", async (_event, ctx) => {
    const directory = await mkdtemp(join(tmpdir(), "iterm-fork-"));
    const cwd = join(directory, "quotes ' \" $() ; and Unicode λ");
    await mkdir(cwd);
    const manager = SessionManager.create(cwd, join(directory, "sessions"));
    const originalArgv = process.argv;
    const originalEnv = { ...process.env };
    const launches: string[][] = [];
    const notices: { text: string; type: string }[] = [];
    let handler!: (event: InputEvent, context: ExtensionContext) => Promise<{ action: string }>;
    let execResult = { code: 0, stdout: "child-session-id\n", stderr: "", killed: false };
    let assertions = 0;
    let testWindow: string | undefined;
    const childPids: number[] = [];
    const sourcePidFile = join(directory, "source.pid");
    const nativeExec = pi.exec.bind(pi);
    const fixture = {
      ...ctx, mode: "tui", sessionManager: manager,
      isIdle: () => true, hasPendingMessages: () => false,
      ui: { ...ctx.ui, notify: (text: string, type: string) => notices.push({ text, type }) },
    } as ExtensionContext;
    itermFork({
      ...pi,
      on: (_name: string, callback: typeof handler) => { handler = callback; },
      getThinkingLevel: () => "high",
      exec: async (_command: string, args: string[]) => {
        // The queued append must be visible before a child is allowed to read the file.
        assert.match(await readFile(manager.getSessionFile()!, "utf8"), /queued before fork/);
        launches.push(args);
        return execResult;
      },
    } as unknown as ExtensionAPI);
    const run = async (text: string, overrides: Partial<ExtensionContext> = {}, source = "interactive") => {
      launches.length = 0;
      notices.length = 0;
      return handler({ type: "input", text, source } as InputEvent, {
        ...fixture, get model() { return ctx.model; }, ...overrides,
      });
    };
    const pass = (name: string) => { assertions++; console.log(`PASS: ${name}`); };
    const tokens = async (command: string) => {
      const result = await nativeExec("/usr/bin/python3", ["-c", `import base64,json,re,shlex,sys
outer=shlex.split(sys.argv[1])
assert outer[:2] == ['/bin/sh', '-c'] and len(outer) == 3
payload=re.search(r'printf %s ([A-Za-z0-9+/=]+) \\|', outer[2]).group(1)
print(json.dumps(shlex.split(base64.b64decode(payload, validate=True).decode())))`, command]);
      assert.equal(result.code, 0, result.stderr);
      return JSON.parse(result.stdout) as string[];
    };
    try {
      if (process.platform !== "darwin") {
        console.log("SKIP: native iTerm2 integration requires macOS");
        return;
      }
      for (const key of [...MULTIPLEXER_ENV_KEYS, "SSH_CONNECTION", "SSH_CLIENT", "SSH_TTY"]) delete process.env[key];
      Object.assign(process.env, { TERM: "xterm-256color", TERM_PROGRAM: "iTerm.app", ITERM_SESSION_ID: "w1t1p0:source-id" });
      manager.appendMessage({ role: "user", content: "first turn", timestamp: Date.now() });
      await manager.ensureOnDisk();
      manager.appendMessage({ role: "user", content: "queued before fork", timestamp: Date.now() });
      const parentId = manager.getSessionId();
      process.argv = [...originalArgv.slice(0, 2), "--continue", "--resume", "old-session", "--cwd", "/old-cwd", "--model", "old-model", "--thinking", "low", "--system-prompt", "literal --api-key=not-a-flag", "already submitted prompt"];
      for (const placement of ["pane", "tab", "window"]) {
        assert.equal((await run(`/fork ${placement}`)).action, "handled");
        assert.equal(launches.length, 1);
        assert.equal(launches[0][2], "source-id");
        assert.equal(launches[0][3], placement === "pane" ? "pane" : "tab");
        const argv = await tokens(launches[0][4]);
        assert.deepEqual(argv.slice(0, 5), ["cd", "--", cwd, "&&", "exec"]);
        assert.equal(argv.at(-2), "--fork");
        assert.equal(argv.at(-1), manager.getSessionFile());
        for (const stale of ["old-session", "/old-cwd", "old-model", "low", "already submitted prompt", "--continue", "--resume"]) assert(!argv.includes(stale), stale);
        assert.equal(argv[argv.indexOf("--thinking") + 1], "high");
        if (ctx.model) assert.equal(argv[argv.indexOf("--model") + 1], `${ctx.model.provider}/${ctx.model.id}`);
        assert(argv.includes("literal --api-key=not-a-flag"));
        assert(argv.includes(`PI_CODING_AGENT_DIR=${settings.getAgentDir()}`));
        assert.equal(manager.getSessionId(), parentId);
        assert.equal(notices.at(-1)?.type, "info");
        pass(`${placement}: saved transcript, live model/effort, quoted cwd, no stale selectors, unchanged parent`);
      }
      const capturedScript = launches[0][1];
      const savedArgs = process.argv;
      process.argv = [...originalArgv.slice(0, 2), "--prompt-cache-key", "explicit-cache"];
      await run("/fork pane");
      const cachedArgs = await tokens(launches[0][4]);
      assert.equal(cachedArgs.filter(value => value === "--prompt-cache-key").length, 1);
      assert.equal(cachedArgs[cachedArgs.indexOf("--prompt-cache-key") + 1], "explicit-cache");
      process.argv = savedArgs;
      pass("explicit prompt cache key is preserved");

      for (const text of ["/fork", "/fork invalid", "/fork pane extra", "plain message"]) {
        assert.equal((await run(text)).action, "continue");
        assert.equal(launches.length, 0);
      }
      for (const source of ["rpc", "extension"]) assert.equal((await run("/fork pane", {}, source)).action, "continue");
      assert.equal((await run("/fork pane", { mode: "print" })).action, "continue");
      for (const [key, value] of [["TMUX", "test"], ["STY", "test"], ["ZELLIJ", "1"], ["CMUX_WORKSPACE_ID", "test"], ["SSH_CONNECTION", "test"], ["TERM", "tmux-256color"], ["TERM_PROGRAM", "other-terminal"], ["ITERM_SESSION_ID", ""]]) {
        const previous = process.env[key];
        process.env[key] = value;
        assert.equal((await run("/fork pane")).action, "continue", key);
        if (previous === undefined) delete process.env[key]; else process.env[key] = previous;
      }
      pass("bare fork, other inputs, RPC, remote sessions, and muxes stay with OMP");

      for (const overrides of [
        { isIdle: () => false },
        { hasPendingMessages: () => true },
        { sessionManager: { getSessionFile: () => undefined } },
        { sessionManager: { getSessionFile: () => manager.getSessionFile(), flush: async () => { throw new Error("save failed"); } } },
        { sessionManager: { getSessionFile: () => join(directory, "missing.jsonl"), flush: async () => {} } },
      ]) {
        assert.equal((await run("/fork pane", overrides as Partial<ExtensionContext>)).action, "handled");
        assert.equal(launches.length, 0);
        assert.equal(notices.at(-1)?.type, "error");
      }
      for (const flags of [["--api-key", "sensitive-fixture"], ["--api-key=sensitive-fixture"]]) {
        process.argv = [...originalArgv.slice(0, 2), ...flags];
        await run("/fork pane");
        assert.equal(launches.length, 0);
        assert.equal(notices.at(-1)?.type, "error");
        assert(!notices.at(-1)?.text.includes("sensitive-fixture"));
      }
      process.argv = savedArgs;
      pass("busy, queued, unsaved, failed-save, missing-file, and secret-flag refusals create no terminal");
      for (const result of [
        { code: 1, stdout: "", stderr: "automation denied", killed: false },
        { code: 0, stdout: "", stderr: "", killed: false },
      ]) {
        execResult = result;
        await run("/fork pane");
        assert.equal(notices.at(-1)?.type, "error");
      }
      const stale = await nativeExec("/usr/bin/osascript", ["-e", capturedScript, "nonexistent-iterm-fork-test-session", "pane", "/usr/bin/true"]);
      assert.notEqual(stale.code, 0);
      assert.match(stale.stderr, /originating iTerm2 session no longer exists/);
      pass("automation errors, absent acknowledgements, and stale source panes never report success");

      if (originalEnv.ITERM_FORK_SMOKE === "1") {
        const recorder = join(directory, "record-child.ts");
        const receipt = join(directory, "child.json");
        await writeFile(recorder, `import {writeFileSync,renameSync} from 'node:fs';
export default function(pi) { pi.on('session_start', (_,ctx) => {
  writeFileSync(${JSON.stringify(receipt + ".tmp")}, JSON.stringify({
    pid:process.pid,id:ctx.sessionManager.getSessionId(),header:ctx.sessionManager.getHeader(),cwd:ctx.cwd,
    model:ctx.model && ctx.model.provider+'/'+ctx.model.id,thinking:pi.getThinkingLevel()
  }));
  renameSync(${JSON.stringify(receipt + ".tmp")},${JSON.stringify(receipt)});
}); }`);
        const hold = join(directory, "hold.sh");
        await writeFile(hold, `echo $$ > ${JSON.stringify(sourcePidFile)}\nexec /bin/sleep 60\n`);
        const created = await nativeExec("/usr/bin/osascript", ["-e", `tell application "iTerm2"\nset w to create window with default profile command "/bin/sh ${hold}"\nreturn (id of w as text) & ":" & (unique id of current session of w)\nend tell`]);
        assert.equal(created.code, 0, created.stderr);
        const [windowId, sessionId] = created.stdout.trim().split(":");
        testWindow = windowId;
        process.env.ITERM_SESSION_ID = `w0t0p0:${sessionId}`;
        process.argv = [...originalArgv.slice(0, 2), "--no-extensions", "--extension", recorder, "--no-skills", "--no-rules", "--no-context-files", "--no-title", "--no-lsp", "--tools", ""];
        execResult = { code: 0, stdout: "child-session-id\n", stderr: "", killed: false };
        for (const placement of ["pane", "tab"]) {
          await rm(receipt, { force: true });
          await run(`/fork ${placement}`);
          assert.equal(launches.length, 1, notices.at(-1)?.text);
          // Real processes signal receipt creation; fake timers cannot drive iTerm's IPC.
          const changes = watch(directory, { signal: AbortSignal.timeout(8_000) });
          const receiptReady = (async () => {
            for await (const event of changes) {
              if (event.filename !== "child.json") continue;
              try { return JSON.parse(await readFile(receipt, "utf8")); } catch (error) {
                // FSEvents may deliver the preceding unlink after this watcher starts.
                if ((error as NodeJS.ErrnoException).code !== "ENOENT") throw error;
              }
            }
          })();
          // Attach the rejection handler before waiting for the external automation process.
          receiptReady.catch(() => {});
          const actual = await nativeExec("/usr/bin/osascript", launches[0], { timeout: 15_000 });
          assert.equal(actual.code, 0, actual.stderr);
          const childId = actual.stdout.trim();
          assert(childId && childId !== sessionId);
          const child: { pid: number; id: string; header: { parentSession?: string }; cwd: string; model: string; thinking: string } = await receiptReady;
          childPids.push(child.pid);
          assert.notEqual(child.id, parentId);
          assert.equal(child.header.parentSession, parentId);
          assert.equal(child.cwd, cwd);
          if (ctx.model) assert.equal(child.model, `${ctx.model.provider}/${ctx.model.id}`);
          assert.equal(child.thinking, "high");
          let screen = "";
          for (let observation = 0; observation < 20 && !screen.includes("queued before fork"); observation++) {
            const surface = await nativeExec("/usr/bin/osascript", ["-e", `tell application "iTerm2"\nrepeat with t in tabs of window id ${windowId}\nrepeat with s in sessions of t\nif unique id of s is "${childId}" then return contents of s\nend repeat\nend repeat\nend tell`]);
            assert.equal(surface.code, 0, surface.stderr);
            screen = surface.stdout;
          }
          assert.match(screen, /queued before fork/);
          pass(`real iTerm2 ${placement}: OMP rendered inherited history with a new id, parent lineage, cwd, model and effort`);
        }
      }
      console.log(`${assertions} native fork checks passed`);
    } catch (error) {
      process.exitCode = 1;
      console.error(error);
    } finally {
      try { childPids.push(Number(await readFile(sourcePidFile, "utf8"))); } catch (error) {
        if ((error as NodeJS.ErrnoException).code !== "ENOENT") throw error;
      }
      for (const pid of childPids) {
        try { process.kill(pid, "SIGTERM"); } catch (error) {
          if ((error as NodeJS.ErrnoException).code !== "ESRCH") throw error;
        }
      }
      if (testWindow) await nativeExec("/usr/bin/osascript", ["-e", `tell application "iTerm2" to close window id ${testWindow}`]);
      process.argv = originalArgv;
      for (const key of Object.keys(process.env)) if (!(key in originalEnv)) delete process.env[key];
      Object.assign(process.env, originalEnv);
      await manager.close();
      await rm(directory, { recursive: true, force: true });
      ctx.shutdown();
      process.exit(process.exitCode ?? 0);
    }
  });
}
