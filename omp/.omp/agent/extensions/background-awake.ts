import type { ExtensionAPI, ExtensionContext } from "@oh-my-pi/pi-coding-agent";
import { PowerAssertion } from "@oh-my-pi/pi-natives";

export default function backgroundAwake(pi: ExtensionAPI) {
  let assertion: PowerAssertion | undefined;
  let clearTimer: (() => void) | undefined;

  const release = () => {
    assertion?.stop();
    assertion = undefined;
  };
  const stop = () => {
    clearTimer?.();
    clearTimer = undefined;
    release();
  };
  const start = (_event: unknown, ctx: ExtensionContext) => {
    stop();
    const sync = () => {
      try {
        if (ctx.getAsyncJobSnapshot()?.running.length) {
          assertion ??= PowerAssertion.start({ idle: true, reason: "omp background jobs" });
        } else {
          release();
        }
      } catch (error) {
        stop();
        ctx.ui.notify(`Background sleep prevention disabled: ${error}`, "warning");
      }
    };
    // The extension SDK exposes job snapshots, not job-change subscriptions.
    const timer = ctx.setInterval(sync, 1000);
    clearTimer = () => ctx.clearTimer(timer);
    sync();
  };

  pi.on("session_start", start);
  pi.on("session_switch", start);
  pi.on("session_shutdown", stop);
}
