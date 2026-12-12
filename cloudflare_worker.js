const RENDER_ORIGIN = "https://rakshanet-8ldu.onrender.com";

function corsHeaders(extra = {}) {
  return {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type, Authorization",
    ...extra,
  };
}

export default {
  async fetch(request, env, ctx) {
    if (request.method === "OPTIONS") {
      return new Response(null, { status: 204, headers: corsHeaders() });
    }

    const url = new URL(request.url);

    // 1. Edge-cached live cases directly from Supabase ledger (<30ms in India)
    if (url.pathname === "/api/cases" || url.pathname === "/api/ledger") {
      const cache = caches.default;
      const cacheKey = new Request(url.toString(), { method: "GET" });
      const cached = await cache.match(cacheKey);
      if (cached) {
        return cached;
      }

      const su = (env.SUPABASE_URL || "").trim().replace(/\/rest\/.*$/, "").replace(/\/+$/, "");
      const sk = (env.SUPABASE_KEY || "").trim();
      if (su && sk) {
        try {
          const sbRes = await fetch(`${su}/rest/v1/ledger?select=*&order=ts.desc&limit=50`, {
            headers: {
              apikey: sk,
              Authorization: `Bearer ${sk}`,
            },
          });
          if (sbRes.ok) {
            const body = await sbRes.text();
            const response = new Response(body, {
              status: 200,
              headers: corsHeaders({
                "Content-Type": "application/json",
                "Cache-Control": "public, max-age=60, s-maxage=60",
                "X-RakshaNet-Edge": "Supabase-Cached",
              }),
            });
            ctx.waitUntil(cache.put(cacheKey, response.clone()));
            return response;
          }
        } catch (_) {}
      }
    }

      // 1b. Serve Edge Blocklist directly from Supabase ledger (60s India Edge Cache)
  if (url.pathname === "/api/blocklist") {
    const cache = caches.default;
    const cacheKey = new Request(url.toString(), { method: "GET" });
    let cached = await cache.match(cacheKey);
    if (cached) return cached;
    const sbUrl = (env.SUPABASE_URL || "").replace(/\/+$/, "");
    const sbKey = env.SUPABASE_KEY || "";
    if (!sbUrl || !sbKey) {
      return new Response(JSON.stringify({ count: 0, entries: [] }), { status: 200, headers: corsHeaders({ "Content-Type": "application/json" }) });
    }
    try {
      const sbRes = await fetch(`${sbUrl}/rest/v1/ledger?verdict=eq.CYBER%20THREAT&select=verdict,summary,proof_url,ts&order=ts.desc&limit=100`, {
        headers: { apikey: sbKey, Authorization: `Bearer ${sbKey}` },
      });
      const rows = sbRes.ok ? await sbRes.json() : [];
      const payload = JSON.stringify({ updated_at: Math.floor(Date.now() / 1000), count: rows.length, entries: rows });
      const res = new Response(payload, {
        status: 200,
        headers: corsHeaders({
          "Content-Type": "application/json",
          "Cache-Control": "public, max-age=60, s-maxage=60",
          "X-RakshaNet-Edge": "Blocklist-Cached",
        }),
      });
      ctx.waitUntil(cache.put(cacheKey, res.clone()));
      return res;
    } catch (_) {
      return new Response(JSON.stringify({ count: 0, entries: [] }), { status: 200, headers: corsHeaders({ "Content-Type": "application/json" }) });
    }
  }

// 2. Proxy remaining endpoints (/api/stats, /api/feedback, /verify, /) to Render
    const targetUrl = `${RENDER_ORIGIN}${url.pathname}${url.search}`;
    const proxyReq = new Request(targetUrl, {
      method: request.method,
      headers: request.headers,
      body: ["GET", "HEAD"].includes(request.method) ? null : request.body,
    });
    const originRes = await fetch(proxyReq);
    const outHeaders = new Headers(originRes.headers);
    Object.entries(corsHeaders()).forEach(([k, v]) => outHeaders.set(k, v));
    return new Response(originRes.body, {
      status: originRes.status,
      headers: outHeaders,
    });
  },
};
