// Run with OMP, not Bun: these checks exercise the installed host's session API.
// omp --print --extension "$PWD/tests/iterm-fork.test.ts" --no-skills --no-rules --no-context-files --no-lsp --no-title --tools '' check
// Set ITERM_FORK_SMOKE=1 to also create and clean up a real iTerm2 test window.
import assert from "node:assert/strict";
import { mkdtemp, mkdir, readFile, rm, watch, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { type ExtensionAPI, type ExtensionContext, type InputEvent, type InputEventResult, SessionManager, settings } from "@oh-my-pi/pi-coding-agent";
import { MULTIPLEXER_ENV_KEYS } from "@oh-my-pi/pi-tui/driver/mux/detect";
import itermFork from "../plugins/omp-iterm-fork/iterm-fork";

export default function checks(pi: ExtensionAPI) {
  pi.on("session_start", async (_event, ctx) => {
    const directory = await mkdtemp(join(tmpdir(), "iterm-fork-"));
    const cwd = join(directory, "quotes ' \" $() ; and Unicode λ");
    await mkdir(cwd);
    const overridesFile = join(cwd, ".omp", "plugin-overrides.json");
    await mkdir(join(cwd, ".omp"));
    const manager = SessionManager.create(cwd, join(directory, "sessions"));
    const originalArgv = process.argv;
    const originalEnv = { ...process.env };
    const launches: string[][] = [];
    const notices: { text: string; type: string }[] = [];
    let handler!: (event: InputEvent, context: ExtensionContext) => Promise<InputEventResult | undefined>;
    let execResult = { code: 0, stdout: "child-session-id\n", stderr: "", killed: false };
    let assertions = 0;
    let testWindow: string | undefined;
    const childPids: number[] = [];
    const sourcePidFile = join(directory, "source.pid");
    const nativeExec = pi.exec.bind(pi);
    const fixture = {
      ...ctx, cwd, mode: "tui", sessionManager: manager,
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
      for (const [text, placement] of [["/fork", "pane"], ["/fork  ", "pane"], ["/fork pane", "pane"], ["/fork tab", "tab"]]) {
        assert.equal((await run(text))?.handled, true);
        assert.equal(launches.length, 1);
        assert.equal(launches[0][2], "source-id");
        assert.equal(launches[0][3], placement);
        assert.equal(launches[0][5], "below");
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
        pass(`${JSON.stringify(text)} → ${placement}: saved transcript, live model/effort, quoted cwd, no stale selectors, unchanged parent`);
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

      for (const text of ["/fork here", "/fork here  "]) {
        assert.deepEqual(await run(text), { text: "/fork" });
        assert.equal(launches.length, 0);
      }
      pass("fork here delegates to OMP without opening a terminal");

      await writeFile(overridesFile, JSON.stringify({ settings: { "omp-iterm-fork": { paneDirection: "beside" } } }));
      assert.equal((await run("/fork"))?.handled, true);
      assert.equal(launches[0][5], "beside");
      await writeFile(overridesFile, JSON.stringify({ settings: { "omp-iterm-fork": { paneDirection: "invalid" } } }));
      assert.equal((await run("/fork pane"))?.handled, true);
      assert.equal(launches.length, 0);
      assert.match(notices.at(-1)!.text, /paneDirection must be below or beside/);
      await rm(overridesFile);
      pass("native plugin direction settings apply live and reject invalid directions");

      for (const text of ["/fork window", "/fork invalid", "/fork pane extra", "/fork here extra", "plain message"]) {
        assert.equal(await run(text), undefined);
        assert.equal(launches.length, 0);
      }
      for (const source of ["rpc", "extension"]) assert.equal(await run("/fork pane", {}, source), undefined);
      assert.equal(await run("/fork pane", { mode: "print" }), undefined);
      for (const [key, value] of [["TMUX", "test"], ["STY", "test"], ["ZELLIJ", "1"], ["CMUX_WORKSPACE_ID", "test"], ["SSH_CONNECTION", "test"], ["TERM", "tmux-256color"], ["TERM_PROGRAM", "other-terminal"], ["ITERM_SESSION_ID", ""]]) {
        const previous = process.env[key];
        process.env[key] = value;
        assert.equal(await run("/fork pane"), undefined, key);
        if (previous === undefined) delete process.env[key]; else process.env[key] = previous;
      }
      pass("window fork, other inputs, RPC, remote sessions, and muxes stay with OMP");

      for (const overrides of [
        { isIdle: () => false },
        { hasPendingMessages: () => true },
        { sessionManager: { getSessionFile: () => undefined } },
        { sessionManager: { getSessionFile: () => manager.getSessionFile(), flush: async () => { throw new Error("save failed"); } } },
        { sessionManager: { getSessionFile: () => join(directory, "missing.jsonl"), flush: async () => {} } },
      ]) {
        assert.equal((await run("/fork pane", overrides as Partial<ExtensionContext>))?.handled, true);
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
      const stale = await nativeExec("/usr/bin/osascript", ["-e", capturedScript, "nonexistent-iterm-fork-test-session", "pane", "/usr/bin/true", "below"]);
      assert.notEqual(stale.code, 0);
      assert.match(stale.stderr, /originating iTerm2 session no longer exists/);
      pass("automation errors, absent acknowledgements, and stale source panes never report success");

      if (originalEnv.ITERM_FORK_SMOKE === "1") {
        type Receipt = {
          pid: number; id: string; header: { parentSession?: string }; cwd: string;
          model: string; thinking: string; tty: boolean; terminal: string;
        };
        // Real processes acknowledge startup and submitted input; fake timers cannot drive iTerm's IPC.
        const waitForReceipt = (name: string): Promise<Receipt> => {
          const changes = watch(directory, { signal: AbortSignal.timeout(8_000) });
          const ready = (async () => {
            for await (const event of changes) {
              if (event.filename !== name) continue;
              try { return JSON.parse(await readFile(join(directory, name), "utf8")); } catch (error) {
                // FSEvents may deliver a preceding unlink after this watcher starts.
                if ((error as NodeJS.ErrnoException).code !== "ENOENT") throw error;
              }
            }
          })();
          ready.catch(() => {});
          return ready;
        };
        const recorder = join(directory, "record-terminal.ts");
        await writeFile(recorder, `import {writeFileSync,renameSync} from 'node:fs';
const directory=${JSON.stringify(directory)};
function save(name,data) {
  const file=directory+'/'+name;
  writeFileSync(file+'.tmp',JSON.stringify(data)); renameSync(file+'.tmp',file);
}
export default function(pi) {
  pi.on('session_start', (_,ctx) => {
    const id=ctx.sessionManager.getSessionId();
    save(ctx.sessionManager.getHeader()?.parentSession===${JSON.stringify(parentId)} ? 'parent.json' : 'child.json', {
      pid:process.pid,id,header:ctx.sessionManager.getHeader(),cwd:ctx.cwd,
      model:ctx.model && ctx.model.provider+'/'+ctx.model.id,thinking:pi.getThinkingLevel(),
      tty:process.stdin.isTTY,terminal:process.env.ITERM_SESSION_ID.split(':').at(-1)
    });
  });
  pi.on('session_switch', (_,ctx) => {
    save('in-place.json', {
      pid:process.pid,id:ctx.sessionManager.getSessionId(),header:ctx.sessionManager.getHeader(),
      cwd:ctx.cwd,terminal:process.env.ITERM_SESSION_ID.split(':').at(-1)
    });
  });
  pi.on('input', (event,ctx) => {
    if (event.text==='/iterm-fork-barrier') {
      const id=ctx.sessionManager.getSessionId();
      save('barrier-'+id+'.json',{id});
      save('last-barrier.json',{id});
      return {handled:true};
    }
  });
}`);
        const parentCommand = [
          "env", "-u", "OMP_PROFILE", "-u", "PI_PROFILE", `PI_CODING_AGENT_DIR=${settings.getAgentDir()}`,
          process.execPath, "--fork", manager.getSessionFile()!, "--session-dir", join(directory, "sessions"),
          "--extension", recorder, "--thinking", "high",
          "--no-skills", "--no-rules", "--no-context-files", "--no-title", "--no-lsp", "--tools", "",
        ];
        if (ctx.model) parentCommand.push("--model", `${ctx.model.provider}/${ctx.model.id}`);
        const shellQuote = (value: string) => `'${value.replaceAll("'", "'\\''")}'`;
        const hold = join(directory, "parent.sh");
        await writeFile(hold, `echo $$ > ${shellQuote(sourcePidFile)}\ncd -- ${shellQuote(cwd)}\nexec ${parentCommand.map(shellQuote).join(" ")}\n`);
        const parentReady = waitForReceipt("parent.json");
        const created = await nativeExec("/usr/bin/osascript", ["-e", `tell application "iTerm2"\nset w to create window with default profile command "/bin/sh ${hold}"\nset miniaturized of w to true\nreturn (id of w as text) & ":" & (unique id of current session of w)\nend tell`]);
        assert.equal(created.code, 0, created.stderr);
        const [windowId, sessionId] = created.stdout.trim().split(":");
        testWindow = windowId;
        const nativeParent = await parentReady;
        const nativeParentId = nativeParent.id;
        assert.notEqual(nativeParentId, parentId);
        const sourceBarrier = `barrier-${nativeParentId}.json`;
        const sourceSize = async () => {
          const size = await nativeExec("/usr/bin/osascript", ["-e", `tell application "iTerm2"\nrepeat with t in tabs of window id ${windowId}\nrepeat with s in sessions of t\nif unique id of s is "${sessionId}" then return {columns of s, rows of s}\nend repeat\nend repeat\nend tell`]);
          assert.equal(size.code, 0, size.stderr);
          return size.stdout.trim().split(",").map(Number);
        };
        const submitSource = async (text: string) => {
          const submitted = await nativeExec("/usr/bin/osascript", ["-e", `tell application "iTerm2"\nrepeat with t in tabs of window id ${windowId}\nrepeat with s in sessions of t\nif unique id of s is "${sessionId}" then\ntell s to write text (ASCII character 21 & "${text}" & ASCII character 13) newline no\ntell s to write text ("/iterm-fork-barrier" & ASCII character 13) newline no\nreturn\nend if\nend repeat\nend repeat\nend tell`]);
          assert.equal(submitted.code, 0, submitted.stderr);
        };
        for (const command of ["/fork", "/fork pane", "/fork tab"]) {
          const direction = command === "/fork" ? "below" : "beside";
          if (direction === "beside") {
            await writeFile(overridesFile, JSON.stringify({ settings: { "omp-iterm-fork": { paneDirection: direction } } }));
          }
          const before = await sourceSize();
          await rm(join(directory, "child.json"), { force: true });
          await rm(join(directory, sourceBarrier), { force: true });
          const childReady = waitForReceipt("child.json");
          const sourceHandled = waitForReceipt(sourceBarrier);
          await submitSource(command);
          const child = await childReady;
          childPids.push(child.pid);
          assert.equal((await sourceHandled).id, nativeParentId);
          assert.notEqual(child.id, nativeParentId);
          assert.equal(child.header.parentSession, nativeParentId);
          assert.equal(child.cwd, cwd);
          if (ctx.model) assert.equal(child.model, `${ctx.model.provider}/${ctx.model.id}`);
          assert.equal(child.thinking, "high");
          assert.equal(child.tty, true);
          const childHandled = waitForReceipt(`barrier-${child.id}.json`);
          const inspected = await nativeExec("/usr/bin/osascript", ["-e", `tell application "iTerm2"\nset miniaturized of window id ${windowId} to true\nrepeat with t in tabs of window id ${windowId}\nrepeat with s in sessions of t\nif unique id of s is "${child.terminal}" then\ntell s to write text (ASCII character 21 & "/iterm-fork-barrier" & ASCII character 13) newline no\nreturn contents of s\nend if\nend repeat\nend repeat\nend tell`]);
          assert.equal(inspected.code, 0, inspected.stderr);
          assert.equal((await childHandled).id, child.id);
          assert.match(inspected.stdout, /queued before fork/);
          const after = await sourceSize();
          if (command === "/fork tab") assert.deepEqual(after, before);
          else if (direction === "below") {
            assert.equal(after[0], before[0]);
            assert(after[1] < before[1], "below forks reduce height, not width");
          } else {
            assert.equal(after[1], before[1]);
            assert(after[0] < before[0], "beside forks reduce width, not height");
          }
          pass(`real composer ${command} (${direction}): correct pane geometry, consumed once, unchanged parent, inherited history/model/cwd, working child keyboard`);
        }
        const terminalCount = async () => {
          const result = await nativeExec("/usr/bin/osascript", ["-e", `tell application "iTerm2"\nset n to 0\nrepeat with t in tabs of window id ${windowId}\nset n to n + (count sessions of t)\nend repeat\nreturn n\nend tell`]);
          assert.equal(result.code, 0, result.stderr);
          return Number(result.stdout.trim());
        };
        const beforeHere = await terminalCount();
        const sizeBeforeHere = await sourceSize();
        await rm(join(directory, "last-barrier.json"), { force: true });
        const hereReady = waitForReceipt("in-place.json");
        const hereHandled = waitForReceipt("last-barrier.json");
        await submitSource("/fork here");
        const here = await hereReady;
        assert.notEqual(here.id, nativeParentId);
        assert.equal(here.header.parentSession, nativeParentId);
        assert.equal(here.pid, nativeParent.pid);
        assert.equal(here.terminal, sessionId);
        assert.equal(here.cwd, cwd);
        assert.equal((await hereHandled).id, here.id);
        assert.equal(await terminalCount(), beforeHere);
        assert.deepEqual(await sourceSize(), sizeBeforeHere);
        pass("plugin-loaded /fork here: new session and parent lineage, same process and pane, no extra terminal, working composer");
      }
      console.log(`${assertions} native fork checks passed`);
    } catch (error) {
      process.exitCode = 1;
      console.error(error);
      if (testWindow) {
        const screen = await nativeExec("/usr/bin/osascript", ["-e", `tell application "iTerm2"\nset screens to ""\nrepeat with t in tabs of window id ${testWindow}\nrepeat with s in sessions of t\nset screens to screens & (contents of s) & linefeed\nend repeat\nend repeat\nreturn screens\nend tell`]);
        console.error(screen.stdout);
      }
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
