import "./lib/error-capture";

import { consumeLastCapturedError } from "./lib/error-capture";
import { renderErrorPage } from "./lib/error-page";

type ServerEntry = {
  fetch: (
    request: Request,
    env: unknown,
    ctx: unknown,
  ) => Promise<Response> | Response;
};

let serverEntryPromise: Promise<ServerEntry> | undefined;

async function getServerEntry(): Promise<ServerEntry> {
  if (process.env.NODE_ENV === "production") {
    if (!serverEntryPromise) {
      serverEntryPromise = import("@tanstack/react-start/server-entry").then(
        (m) => (m.default ?? m) as ServerEntry,
      );
    }
    return serverEntryPromise;
  }
  try {
    const m = await import("@tanstack/react-start/server-entry");
    return (m.default ?? m) as ServerEntry;
  } catch (err) {
    console.error("Failed to load server-entry:", err);
    throw err;
  }
}

function isClientAbortError(err: unknown, request?: Request): boolean {
  if (request?.signal?.aborted) return true;
  let cur: any = err;
  for (let i = 0; i < 4 && cur; i++) {
    const code = cur?.code;
    const name = cur?.name;
    const msg = typeof cur?.message === "string" ? cur.message.toLowerCase() : "";
    if (
      code === "ECONNRESET" ||
      code === "ECONNABORTED" ||
      code === "ERR_STREAM_PREMATURE_CLOSE" ||
      name === "AbortError" ||
      msg === "aborted" ||
      msg.includes("aborted")
    ) {
      return true;
    }
    cur = cur?.cause;
  }
  return false;
}

// h3 swallows in-handler throws into a normal 500 Response with body
// {"unhandled":true,"message":"HTTPError"} — try/catch alone never fires for those.
async function normalizeCatastrophicSsrResponse(
  response: Response,
  request?: Request,
): Promise<Response> {
  if (response.status < 500) return response;
  const contentType = response.headers.get("content-type") ?? "";
  if (!contentType.includes("application/json")) return response;

  const body = await response.clone().text();
  if (!isH3SwallowedErrorBody(body)) return response;

  const captured = consumeLastCapturedError();
  if (isClientAbortError(captured, request)) {
    return new Response(null, { status: 499 });
  }

  console.error(
    captured ?? new Error(`h3 swallowed SSR error: ${body}`),
  );
  return new Response(renderErrorPage(), {
    status: 500,
    headers: { "content-type": "text/html; charset=utf-8" },
  });
}

function isH3SwallowedErrorBody(body: string): boolean {
  try {
    const payload = JSON.parse(body) as {
      unhandled?: unknown;
      message?: unknown;
    };
    return payload.unhandled === true && payload.message === "HTTPError";
  } catch {
    return false;
  }
}

export default {
  async fetch(request: Request, env: unknown, ctx: unknown) {
    const url = new URL(request.url);

    // Proxy /api/* requests directly to the Railway backend
    if (url.pathname.startsWith("/api/")) {
      const backendBase =
        (env as Record<string, string>)?.VITE_API_URL ||
        (env as Record<string, string>)?.BACKEND_URL ||
        "https://payernt-production.up.railway.app";

      const targetUrl = new URL(url.pathname + url.search, backendBase);

      // Handle CORS preflight
      if (request.method === "OPTIONS") {
        return new Response(null, {
          status: 204,
          headers: {
            "Access-Control-Allow-Origin": request.headers.get("Origin") || "*",
            "Access-Control-Allow-Methods": "GET, POST, PUT, PATCH, DELETE, OPTIONS",
            "Access-Control-Allow-Headers": request.headers.get("Access-Control-Request-Headers") || "*",
            "Access-Control-Allow-Credentials": "true",
            "Access-Control-Max-Age": "86400",
          },
        });
      }

      const proxyHeaders = new Headers(request.headers);
      proxyHeaders.set("Host", targetUrl.host);
      const clientIp = request.headers.get("cf-connecting-ip") || request.headers.get("x-forwarded-for");
      if (clientIp) {
        proxyHeaders.set("X-Forwarded-For", clientIp);
      }
      proxyHeaders.set("X-Forwarded-Proto", url.protocol.replace(":", ""));

      let timedOut = false;
      try {
        const proxyController = new AbortController();
        const proxyTimer = setTimeout(() => {
          timedOut = true;
          proxyController.abort();
        }, 10000);
        const onClientAbort = () => proxyController.abort();
        request.signal?.addEventListener("abort", onClientAbort, { once: true });

        const fetchInit: RequestInit & { duplex?: string } = {
          method: request.method,
          headers: proxyHeaders,
          redirect: "follow",
          signal: proxyController.signal,
        };

        if (request.method !== "GET" && request.method !== "HEAD") {
          fetchInit.body = request.body;
          fetchInit.duplex = "half";
        }

        let backendResponse: Response;
        try {
          backendResponse = await fetch(targetUrl.toString(), fetchInit);
        } finally {
          clearTimeout(proxyTimer);
          request.signal?.removeEventListener("abort", onClientAbort);
        }

        const resHeaders = new Headers(backendResponse.headers);
        const origin = request.headers.get("Origin");
        if (origin) {
          resHeaders.set("Access-Control-Allow-Origin", origin);
          resHeaders.set("Access-Control-Allow-Credentials", "true");
        }

        return new Response(backendResponse.body, {
          status: backendResponse.status,
          statusText: backendResponse.statusText,
          headers: resHeaders,
        });
      } catch (err: any) {
        if (!timedOut && isClientAbortError(err, request)) {
          return new Response(null, { status: 499 });
        }
        const isTimeout = timedOut || err?.name === "AbortError" || String(err?.message || "").includes("aborted");
        console.error("Cloudflare Worker /api proxy error:", err);
        return new Response(
          JSON.stringify({
            error: isTimeout ? "Gateway Timeout" : "Gateway Proxy Error",
            detail: isTimeout
              ? "Upstream backend did not respond within 10 seconds."
              : err?.message || String(err),
          }),
          {
            status: isTimeout ? 504 : 502,
            headers: { "Content-Type": "application/json" },
          }
        );
      }
    }

    try {
      const handler = await getServerEntry();
      const rawResponse = await handler.fetch(request, env, ctx);
      const response = await normalizeCatastrophicSsrResponse(rawResponse, request);

      // Prevent stale bundle caching: ensure HTML documents are always fetched fresh
      const contentType = response.headers.get("content-type") || "";
      if (contentType.includes("text/html")) {
        const freshHeaders = new Headers(response.headers);
        freshHeaders.set(
          "Cache-Control",
          "no-cache, no-store, must-revalidate, max-age=0, s-maxage=0"
        );
        freshHeaders.set("Pragma", "no-cache");
        freshHeaders.set("Expires", "0");
        return new Response(response.body, {
          status: response.status,
          statusText: response.statusText,
          headers: freshHeaders,
        });
      }

      return response;
    } catch (error) {
      if (isClientAbortError(error, request)) {
        return new Response(null, { status: 499 });
      }
      console.error(error);
      return new Response(renderErrorPage(), {
        status: 500,
        headers: { "content-type": "text/html; charset=utf-8" },
      });
    }
  },
};
