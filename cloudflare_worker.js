const _EDGE_RL = new Map();
function _isRateLimited(ip) {
  const now = Date.now();
  const rec = _EDGE_RL.get(ip) || { ts: now, n: 0 };
  if (now - rec.ts > 60000) { rec.ts = now; rec.n = 1; _EDGE_RL.set(ip, rec); return false; }
  rec.n += 1;
  _EDGE_RL.set(ip, rec);
  return rec.n > 30;
}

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
          let arr = [];
          try { arr = JSON.parse(body); } catch (_) {}
          if (Array.isArray(arr) && arr.length > 0) {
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
        }
      } catch (_) {}
    }

    try {
      const originRes = await fetch("https://rakshanet-8ldu.onrender.com/api/ledger");
      if (originRes.ok) {
        const originBody = await originRes.text();
        let oArr = [];
        try { oArr = JSON.parse(originBody); } catch (_) {}
        if (Array.isArray(oArr) && oArr.length > 0) {
          const response = new Response(originBody, {
            status: 200,
            headers: corsHeaders({
              "Content-Type": "application/json",
              "Cache-Control": "public, max-age=60, s-maxage=60",
              "X-RakshaNet-Edge": "Origin-Cached",
            }),
          });
          ctx.waitUntil(cache.put(cacheKey, response.clone()));
          return response;
        }
      }
    } catch (_) {}

    return new Response("[]", {
      status: 200,
      headers: corsHeaders({ "Content-Type": "application/json" }),
    });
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

  // 1c. Public Threat-Intel API (/v1/check?url=...) — Rate-Limited (30 req/min/IP)
  if (url.pathname === "/v1/check") {
    const ip = request.headers.get("CF-Connecting-IP") || "anon";
    if (_isRateLimited(ip)) {
      return new Response(JSON.stringify({ error: "Rate limit exceeded (30 req/min)", retry_after: 60 }), {
        status: 429,
        headers: corsHeaders({ "Content-Type": "application/json", "Retry-After": "60" }),
      });
    }
    const rawTarget = (url.searchParams.get("url") || url.searchParams.get("domain") || "").trim();
    if (!rawTarget) {
      return new Response(JSON.stringify({ error: "Missing ?url= or ?domain= parameter" }), {
        status: 400,
        headers: corsHeaders({ "Content-Type": "application/json" }),
      });
    }
    let dom = rawTarget.toLowerCase().replace(/^https?:\/\//, "").split("/")[0].split(":")[0];
    let risk = 0;
    const reasons = [];
    const official = ["gov.in", "nic.in", "sbi.co.in", "onlinesbi.sbi", "hdfcbank.com", "icicibank.com", "axisbank.com", "npci.org.in"];
    const isOfficial = official.some((o) => dom === o || dom.endsWith("." + o));
    if (!isOfficial) {
      if (/\.(apk|exe|bat|scr|vbs)(\?|$)/i.test(rawTarget)) { risk += 90; reasons.push("Executable/APK download threat"); }
      if (/\.(xyz|top|click|vip|club|online|site|icu|buzz)$/i.test(dom)) { risk += 25; reasons.push("High-risk TLD"); }
      if (/(sbi|hdfc|icici|axis|parivahan|echallan|pmkisan|aadhaar|epfindia|incometax|paytm|phonepe)/i.test(dom)) {
        risk += 65;
        reasons.push("Suspected Indian bank/govt lookalike domain");
      }
    }
    const sbUrl = (env.SUPABASE_URL || "").replace(/\/+$/, "");
    const sbKey = env.SUPABASE_KEY || "";
    if (sbUrl && sbKey && risk < 70) {
      try {
        const sbRes = await fetch(`${sbUrl}/rest/v1/ledger?verdict=eq.CYBER%20THREAT&select=summary&limit=100`, {
          headers: { apikey: sbKey, Authorization: `Bearer ${sbKey}` },
        });
        if (sbRes.ok) {
          const rows = await sbRes.json();
          if (rows.some((r) => (r.summary || "").toLowerCase().includes(dom))) {
            risk = Math.max(risk, 90);
            reasons.push("Matched RakshaNet Threat Blocklist");
          }
        }
      } catch (_) {}
    }
    risk = Math.min(100, risk);
    const status = risk >= 70 ? "BLOCK" : (risk >= 40 ? "CAUTION" : "SAFE");
    return new Response(JSON.stringify({
      status,
      risk,
      domain: dom,
      reasons: reasons.length ? reasons : ["No blocklist or lookalike match"],
      helpline: "1930",
      portal: "https://cybercrime.gov.in",
    }), {
      status: 200,
      headers: corsHeaders({ "Content-Type": "application/json", "Cache-Control": "public, max-age=60", "X-RakshaNet-Edge": "ThreatIntel-v1" }),
    });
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
