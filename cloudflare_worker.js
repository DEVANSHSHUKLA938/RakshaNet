/**
 * RakshaNet India 3.0 — Cloudflare Edge Cache + WAF & Per-IP Rate Limiter
 * Architect: Devansh Shukla
 * Budget: Rs. 0 (Cloudflare Workers Free Tier — 100,000 req/day)
 */

const ORIGIN_BASE = "https://rakshanet-8ldu.onrender.com";

const ALLOWED_ORIGINS = new Set([
  "https://devanshshukla938.github.io",
  "https://rakshanet-edge.devanshshukla938.workers.dev",
  "https://rakshanet-8ldu.onrender.com",
]);

const CACHE_TTL_BY_PREFIX = [
  { prefix: "/api/blocklist", ttl: 300 },
  { prefix: "/api/cases", ttl: 120 },
  { prefix: "/api/ledger", ttl: 120 },
  { prefix: "/api/video-tracker", ttl: 60 },
];

const AI_RATE_PREFIXES = [
  "/v1/check",
  "/api/verify",
  "/api/takedown",
  "/api/hygiene",
  "/api/brand-shield",
  "/api/scam",
  "/v1/b2b/scam-check",
  "/v1/b2b/upi-qr-check",
  "/v1/b2b/owasp-headers",
  "/v1/citizen/scam-check",
  "/v1/citizen/upi-qr-check",
  "/v1/citizen/owasp-audit",
  "/v1/citizen/evidence-packet",
];

const RATE_WINDOW_MS = 60_000;
const AI_MAX_REQ = 15;
const PUBLIC_MAX_REQ = 60;
const BAN_DURATION_MS = 5 * 60_000;
const MAX_POST_BYTES = 64 * 1024;
const MAX_TRACKED_IPS = 2000;

const BAD_BOT_RE = /\b(sqlmap|nikto|nmap|masscan|zgrab|dirbuster|gobuster|wpscan|acunetix|nuclei)\b/i;
const EDGE_ATTACK_RE = /(\.\.\/|\.\.\\|%2e%2e|\/etc\/passwd|\bunion\b\s+\bselect\b|'\s*or\s*'1'\s*=\s*'1|;\s*drop\s+table\b|<\s*script\b|javascript\s*:)/i;

// Isolate-local bounded rate-limit & ban state
const ipHits = new Map();
const ipStrikes = new Map();
const ipBans = new Map();

function resolveCorsOrigin(origin) {
  if (!origin) return null;
  const clean = origin.trim().replace(/\/+$/, "");
  if (ALLOWED_ORIGINS.has(clean)) return clean;
  if (/^http:\/\/(localhost|127\.0\.0\.1)(:\d{2,5})?$/.test(clean)) return clean;
  return null;
}

function buildHeaders(origin, extra = {}) {
  const headers = new Headers({
    "Strict-Transport-Security": "max-age=31536000; includeSubDomains; preload",
    "X-Frame-Options": "DENY",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "X-RakshaNet-Edge": "WAF-v3",
    ...extra,
  });
  const allowed = resolveCorsOrigin(origin);
  if (allowed) {
    headers.set("Access-Control-Allow-Origin", allowed);
    headers.set("Access-Control-Allow-Methods", "GET, POST, OPTIONS");
    headers.set("Access-Control-Allow-Headers", "Content-Type, Authorization, X-API-Key, X-RakshaNet-API-Key");
    headers.set("Vary", "Origin");
  }
  return headers;
}

function jsonResponse(bodyObj, status, origin, extra = {}) {
  return new Response(JSON.stringify(bodyObj), {
    status,
    headers: buildHeaders(origin, {
      "Content-Type": "application/json; charset=utf-8",
      ...extra,
    }),
  });
}

function getClientIp(request) {
  return (
    request.headers.get("CF-Connecting-IP") ||
    (request.headers.get("X-Forwarded-For") || "").split(",")[0].trim() ||
    "0.0.0.0"
  );
}

function cleanupMaps(now) {
  if (ipHits.size > MAX_TRACKED_IPS) {
    for (const [k, arr] of ipHits.entries()) {
      if (!arr.length || now - arr[arr.length - 1] > RATE_WINDOW_MS) {
        ipHits.delete(k);
      }
    }
  }
  for (const [ip, until] of ipBans.entries()) {
    if (now >= until) {
      ipBans.delete(ip);
      ipStrikes.delete(ip);
    }
  }
}

function checkRateLimit(ip, isAiRoute, now) {
  cleanupMaps(now);
  const bannedUntil = ipBans.get(ip);
  if (bannedUntil && now < bannedUntil) {
    return {
      allowed: false,
      retryAfter: Math.max(1, Math.ceil((bannedUntil - now) / 1000)),
      reason: "ip_temporarily_banned",
    };
  }

  const limit = isAiRoute ? AI_MAX_REQ : PUBLIC_MAX_REQ;
  const key = `${isAiRoute ? "ai" : "pub"}:${ip}`;
  const arr = (ipHits.get(key) || []).filter((ts) => now - ts < RATE_WINDOW_MS);

  if (arr.length >= limit) {
    const strikes = (ipStrikes.get(ip) || 0) + 1;
    ipStrikes.set(ip, strikes);
    if (strikes >= 3) {
      ipBans.set(ip, now + BAN_DURATION_MS);
    }
    ipHits.set(key, arr);
    return {
      allowed: false,
      retryAfter: Math.max(1, Math.ceil((RATE_WINDOW_MS - (now - arr[0])) / 1000)),
      reason: "rate_limit_exceeded",
    };
  }

  arr.push(now);
  ipHits.set(key, arr);
  return { allowed: true, retryAfter: 0, remaining: Math.max(0, limit - arr.length) };
}

function getCacheTtl(pathname) {
  for (const entry of CACHE_TTL_BY_PREFIX) {
    if (pathname.startsWith(entry.prefix)) return entry.ttl;
  }
  return 0;
}

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);
    const pathname = url.pathname || "/";
    const origin = request.headers.get("Origin");
    const method = request.method.toUpperCase();

    // 1. Handle CORS Preflight
    if (method === "OPTIONS") {
      return new Response(null, { status: 204, headers: buildHeaders(origin) });
    }

    // 2. Method allowlist
    if (method !== "GET" && method !== "POST" && method !== "HEAD") {
      return jsonResponse({ error: "method_not_allowed" }, 405, origin);
    }

    // 3. Block known automated vulnerability scanners
    const ua = request.headers.get("User-Agent") || "";
    if (BAD_BOT_RE.test(ua)) {
      return jsonResponse({ error: "blocked_by_rakshanet_waf", reason: "scanner_ua" }, 403, origin);
    }

    // 4. Edge SQLi / XSS / Path Traversal inspection on URL + query
    const decodedTarget = decodeURIComponent(pathname + (url.search || ""));
    if (EDGE_ATTACK_RE.test(decodedTarget)) {
      return jsonResponse({ error: "blocked_by_rakshanet_waf", reason: "malicious_pattern" }, 403, origin);
    }

    // 5. Payload size cap on POST requests
    if (method === "POST") {
      const cl = Number(request.headers.get("Content-Length") || "0");
      if (Number.isNaN(cl) || cl < 0) {
        return jsonResponse({ error: "invalid_content_length" }, 400, origin);
      }
      if (cl > MAX_POST_BYTES) {
        return jsonResponse({ error: "payload_too_large", max_bytes: MAX_POST_BYTES }, 413, origin);
      }
    }

    // 6. Per-IP Rate-Limiting & Auto-Ban
    const ip = getClientIp(request);
    const isAiRoute = AI_RATE_PREFIXES.some((p) => pathname.startsWith(p));
    const rl = checkRateLimit(ip, isAiRoute, Date.now());
    if (!rl.allowed) {
      return jsonResponse(
        { error: rl.reason, retry_after_seconds: rl.retryAfter },
        429,
        origin,
        { "Retry-After": String(rl.retryAfter) }
      );
    }

    // 7. Edge Cache lookup for public GET routes
    const cacheTtl = method === "GET" ? getCacheTtl(pathname) : 0;
    const cache = caches.default;
    const cacheKey = new Request(url.toString(), { method: "GET" });

    if (cacheTtl > 0) {
      const cached = await cache.match(cacheKey);
      if (cached) {
        const hitHeaders = buildHeaders(origin, {
          "Content-Type": cached.headers.get("Content-Type") || "application/json; charset=utf-8",
          "X-RakshaNet-Cache": "HIT",
          "X-RateLimit-Remaining": String(rl.remaining),
        });
        return new Response(cached.body, { status: cached.status, headers: hitHeaders });
      }
    }

    // 8. Forward cleanly to Render Origin
    const originUrl = `${ORIGIN_BASE}${pathname}${url.search || ""}`;
    const fwdHeaders = new Headers(request.headers);
    fwdHeaders.set("X-RakshaNet-Edge-Verified", "1");
    fwdHeaders.set("CF-Connecting-IP", ip);

    const upstream = await fetch(originUrl, {
      method,
      headers: fwdHeaders,
      body: method === "POST" ? request.body : undefined,
    });

    const respHeaders = buildHeaders(origin, {
      "Content-Type": upstream.headers.get("Content-Type") || "application/json; charset=utf-8",
      "X-RakshaNet-Cache": cacheTtl > 0 ? "MISS" : "BYPASS",
      "X-RateLimit-Remaining": String(rl.remaining),
    });

    if (cacheTtl > 0 && upstream.ok) {
      respHeaders.set("Cache-Control", `public, max-age=${cacheTtl}`);
      const cacheResp = new Response(upstream.clone().body, {
        status: upstream.status,
        headers: respHeaders,
      });
      ctx.waitUntil(cache.put(cacheKey, cacheResp));
    }

    return new Response(upstream.body, { status: upstream.status, headers: respHeaders });
  },
};
