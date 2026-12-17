// Captures the original Error out-of-band so server.ts can recover the stack
// when h3 has already swallowed the throw into a generic 500 Response, and
// filters noisy client-disconnect (ECONNRESET / abortIncoming) logs from h3.

let lastCapturedError: { error: unknown; at: number } | undefined;
const TTL_MS = 5_000;

export function isClientAbortError(err: unknown, request?: Request): boolean {
  if (request?.signal?.aborted) return true;
  let cur: any = err;
  for (let i = 0; i < 5 && cur; i++) {
    const code = cur?.code;
    const name = cur?.name;
    const msg = typeof cur?.message === "string" ? cur.message.toLowerCase() : "";
    const stack = typeof cur?.stack === "string" ? cur.stack : "";
    if (
      code === "ECONNRESET" ||
      code === "ECONNABORTED" ||
      code === "ERR_STREAM_PREMATURE_CLOSE" ||
      name === "AbortError" ||
      msg === "aborted" ||
      msg.includes("aborted") ||
      stack.includes("abortIncoming")
    ) {
      return true;
    }
    cur = cur?.cause;
  }
  return false;
}

function record(error: unknown) {
  lastCapturedError = { error, at: Date.now() };
}

if (typeof globalThis.addEventListener === "function") {
  globalThis.addEventListener("error", (event) =>
    record((event as ErrorEvent).error ?? event),
  );
  globalThis.addEventListener("unhandledrejection", (event) =>
    record((event as PromiseRejectionEvent).reason),
  );
}

// h3-v2 logs unhandled request-stream aborts (ECONNRESET from node:_http_server
// abortIncoming) via console.error before returning a 500 Response to server.ts.
const CONSOLE_FILTER_INSTALLED = Symbol.for("payent.abortConsoleFilterInstalled");
if (typeof process !== "undefined" && !(console.error as any)[CONSOLE_FILTER_INSTALLED]) {
  const originalConsoleError = console.error.bind(console);
  const filteredConsoleError = (...args: unknown[]) => {
    if (args.length > 0 && isClientAbortError(args[0])) {
      return;
    }
    originalConsoleError(...args);
  };
  (filteredConsoleError as any)[CONSOLE_FILTER_INSTALLED] = true;
  console.error = filteredConsoleError;
}

export function consumeLastCapturedError(): unknown {
  if (!lastCapturedError) return undefined;
  if (Date.now() - lastCapturedError.at > TTL_MS) {
    lastCapturedError = undefined;
    return undefined;
  }
  const { error } = lastCapturedError;
  lastCapturedError = undefined;
  return error;
}
