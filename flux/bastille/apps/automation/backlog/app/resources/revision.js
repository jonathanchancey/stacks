(() => {
  let revision = document.currentScript.dataset.revision;
  const send = window.fetch.bind(window);
  let pending = Promise.resolve();
  let blocked;

  function requireReload(message) {
    if (blocked) return;
    blocked = message;
    const notify = () => {
      const alert = document.createElement("div");
      alert.role = "alert";
      alert.textContent = message;
      alert.style.cssText =
        "position:fixed;z-index:2147483647;bottom:1rem;left:1rem;right:1rem;" +
        "padding:1rem;background:#743e16;color:#fff;border-radius:.5rem;font:16px system-ui";
      document.body.append(alert);
    };
    if (document.body) notify();
    else document.addEventListener("DOMContentLoaded", notify, { once: true });
  }

  const refused = () => new Response(JSON.stringify({ error: blocked }), {
    status: 409,
    headers: { "Content-Type": "application/json" },
  });
  const uncertain = "the save could not be confirmed. keep a copy of your edit, then reload the board.";

  window.fetch = (input, options) => {
    const url = new URL(input instanceof Request ? input.url : input, document.baseURI);
    const method = (options?.method ?? (input instanceof Request ? input.method : "GET")).toUpperCase();
    if (url.origin !== window.location.origin || url.protocol !== "https:"
      || !url.pathname.startsWith("/api/") || ["GET", "HEAD", "OPTIONS"].includes(method)) {
      return send(input, options);
    }

    const write = async () => {
      if (blocked) return refused();
      const headers = new Headers(options?.headers ?? (input instanceof Request ? input.headers : undefined));
      headers.set("X-Board-Revision", revision);
      try {
        const response = await send(input, { ...options, headers, redirect: "error" });
        if (response.headers.has("X-Board-Reload")) {
          const detail = await response.clone().json().catch(() => null);
          requireReload(detail?.error ?? uncertain);
          return refused();
        }
        if (response.ok) {
          const savedRevision = response.headers.get("X-Board-Revision");
          if (savedRevision) {
            revision = savedRevision;
            return response;
          }
        } else if (response.status < 500) {
          return response;
        }
      } catch {
        // a fetch failure may follow a committed edit.
      }
      requireReload(uncertain);
      return refused();
    };
    const result = pending.then(write);
    pending = result.catch(() => {});
    return result;
  };
})();
