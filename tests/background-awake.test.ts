// Run on macOS with OMP, not Bun; no model call is made.
// omp --print --trusted-extension "$PWD/tests/background-awake.test.ts" --no-skills --no-rules --no-context-files --no-lsp --no-title --tools '' check
// Real timers exercise the host-managed scheduler against macOS power assertions;
// fake timers would bypass the lifecycle/OS boundary this integration check protects.
import assert from "node:assert/strict";
import type { ExtensionAPI, ExtensionContext } from "@oh-my-pi/pi-coding-agent";
import { AsyncJobManager } from "@oh-my-pi/pi-coding-agent/async/job-manager";
import { asyncJobSnapshot } from "@oh-my-pi/pi-coding-agent/session/async-job-views";
import backgroundAwake from "../omp/.omp/agent/extensions/background-awake";

export default function checks(pi: ExtensionAPI) {
  pi.on("session_start", async (_event, ctx) => {
    const manager = new AsyncJobManager({});
    const handlers = new Map<string, (event: unknown, context: ExtensionContext) => void>();
    const notices: string[] = [];
    const ownerId = "BackgroundAwakeCheck";
    manager.registerDeliverySink(ownerId, () => {});
    manager.registerDeliverySink("OtherSession", () => {});
    const fixture = Object.create(ctx, {
      isIdle: { value: () => true },
      getAsyncJobSnapshot: { value: () => asyncJobSnapshot(manager, ownerId) },
      ui: { value: { ...ctx.ui, notify: (text: string) => notices.push(text) } },
    }) as ExtensionContext;
    backgroundAwake({ ...pi, on: (name: string, handler: (event: unknown, context: ExtensionContext) => void) => handlers.set(name, handler) } as unknown as ExtensionAPI);
    const emit = (name: string, context = fixture) => handlers.get(name)!({}, context);
    const job = (owner = ownerId, foreground = false) => {
      const pending = Promise.withResolvers<string>();
      const id = manager.register("bash", "background awake check", ({ signal }) => {
        signal.addEventListener("abort", () => pending.resolve("cancelled"), { once: true });
        return pending.promise;
      }, { ownerId: owner, foreground });
      return { id, complete: () => pending.resolve("done"), fail: () => pending.reject(new Error("job failed")) };
    };
    const expectAssertion = async (count: number) => {
      const deadline = Date.now() + 2500;
      for (;;) {
        const result = await pi.exec("/usr/bin/pmset", ["-g", "assertions"]);
        assert.equal(result.code, 0, result.stderr);
        const held = result.stdout.split("\n").filter(line => line.includes(`pid ${process.pid}(`) && line.includes('"omp background jobs"'));
        if (held.length === count) {
          for (const line of held) assert.match(line, /PreventUserIdleSystemSleep/);
          return;
        }
        if (Date.now() >= deadline) assert.equal(held.length, count, result.stdout);
        await Bun.sleep(30);
      }
    };
    try {
      assert.equal(process.platform, "darwin", "This check inspects real macOS power assertions");
      emit("session_start");
      const other = job("OtherSession");
      const foreground = job(ownerId, true);
      await Bun.sleep(1100);
      await expectAssertion(0);
      console.log("PASS: idle session ignores other sessions and foreground-only jobs");

      const first = job();
      const second = job();
      await expectAssertion(1);
      first.complete();
      await manager.getJob(first.id)!.promise;
      await Bun.sleep(1100);
      await expectAssertion(1);
      second.complete();
      await manager.getJob(second.id)!.promise;
      await expectAssertion(0);
      console.log("PASS: native idle-sleep prevention spans background waiting, releases after the last completion, and leaves display sleep enabled");

      for (const outcome of ["cancel", "fail"] as const) {
        const pending = job();
        await expectAssertion(1);
        if (outcome === "cancel") assert.equal(manager.cancel(pending.id), true);
        else pending.fail();
        await manager.getJob(pending.id)!.promise;
        await expectAssertion(0);
        console.log(`PASS: releases after background job ${outcome}`);
      }

      const pending = job();
      await expectAssertion(1);
      emit("session_switch", Object.create(fixture, {
        getAsyncJobSnapshot: { value: () => asyncJobSnapshot(manager, "EmptySession") },
      }));
      await expectAssertion(0);
      await Bun.sleep(1100);
      await expectAssertion(0);
      emit("session_switch");
      await expectAssertion(1);
      emit("session_shutdown");
      await expectAssertion(0);
      await Bun.sleep(1100);
      await expectAssertion(0);
      console.log("PASS: switching sessions and shutdown release ownership and stop old timers");
      pending.complete();
      other.complete();
      foreground.complete();
      await manager.waitForAll();
      assert.deepEqual(notices, []);
    } catch (error) {
      process.exitCode = 1;
      console.error(error);
    } finally {
      emit("session_shutdown");
      await manager.dispose({ timeoutMs: 1000 });
      ctx.shutdown();
      process.exit(process.exitCode ?? 0);
    }
  });
}
