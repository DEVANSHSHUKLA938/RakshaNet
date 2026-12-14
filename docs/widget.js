/*!
 * RakshaNet India 3.0 — 2-Line Embeddable "Verify with RakshaNet" Widget
 * Author: Devansh Shukla (Solo Architect, RakshaNet India)
 * Usage:
 *   <div id="rakshanet-verify-widget"></div>
 *   <script src="https://devanshshukla938.github.io/RakshaNet/widget.js" defer></script>
 */
(() => {
  if (window.__RAKSHANET_WIDGET_LOADED__) return;
  window.__RAKSHANET_WIDGET_LOADED__ = true;

  const HUB_URL = "https://devanshshukla938.github.io/RakshaNet/";
  const EDGE_CHECK_URL = "https://rakshanet-edge.devanshshukla938.workers.dev/v1/check";

  const LOCAL_RULES = [
    {
      label: "Digital Arrest / Fake Police Extortion",
      re: /\b(?:digital\s+arrest|rbi\s+(?:safe|verification)\s+account|fedex.{0,35}drugs|mumbai\s+police.{0,35}skype)\b/i,
      score: 92
    },
    {
      label: "UPI Collect / QR-to-Receive Fraud",
      re: /\b(?:(?:enter|put)\s+(?:upi\s+)?pin\s+to\s+(?:receive|claim|refund)|scan\s+(?:this\s+)?qr.{0,30}(?:receive|cashback|refund)|upi:\/\/(?:collect|mandate))\b/i,
      score: 90
    },
    {
      label: "Malicious .apk / Remote-Access Lure",
      re: /\b(?:(?:rto|challan|pm\s*kisan|wedding|shaadi|sbi|kyc).{0,25}\.apk|anydesk|teamviewer|quicksupport)\b/i,
      score: 88
    },
    {
      label: "Fake Part-Time Job / Telegram Task Scam",
      re: /\b(?:earn\s*(?:rs\.?|₹)?\s*\d{3,5}\s*(?:to|-)\s*(?:rs\.?|₹)?\s*\d{3,5}\s*daily|like\s+youtube\s+videos?.{0,35}telegram|registration\s+fee)\b/i,
      score: 84
    }
  ];

  function localQuickScan(input) {
    const text = String(input || "").trim();
    if (!text) return { verdict: "EMPTY", score: 0, detail: "Paste a suspicious SMS, WhatsApp forward, UPI QR link, or URL." };
    for (const rule of LOCAL_RULES) {
      if (rule.re.test(text)) {
        return {
          verdict: "SCAM",
          score: rule.score,
          detail: rule.label + " detected. Never share OTP, UPI PIN, or install unknown .apk files. Call 1930 immediately."
        };
      }
    }
    if (/(?:bit\.ly|tinyurl\.com|\.xyz\b|\.top\b|\.apk\b)/i.test(text)) {
      return {
        verdict: "SUSPICIOUS",
        score: 58,
        detail: "Suspicious shortened link, risky TLD, or .apk reference found. Verify before clicking."
      };
    }
    return {
      verdict: "LIKELY_SAFE",
      score: 10,
      detail: "No immediate high-risk Indian scam signature found. Still verify before sharing OTP or UPI PIN."
    };
  }

  function mountWidget() {
    let host = document.getElementById("rakshanet-verify-widget");
    const isFloating = !host;
    if (!host) {
      host = document.createElement("div");
      host.id = "rakshanet-verify-widget";
      host.style.cssText = "position:fixed;bottom:18px;right:18px;z-index:2147483000;max-width:340px;width:calc(100vw - 36px);";
      document.body.appendChild(host);
    }

    const shadow = host.attachShadow({ mode: "open" });

    const style = document.createElement("style");
    style.textContent = [
      ":host { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; color: #0f172a; }",
      ".rn-card { background: #ffffff; border: 1px solid #e2e8f0; border-radius: 14px; padding: 14px; box-shadow: 0 8px 24px rgba(15,23,42,0.10); }",
      ".rn-top { display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; }",
      ".rn-brand { font-size: 14px; font-weight: 700; color: #0f172a; }",
      ".rn-pill { font-size: 11px; font-weight: 700; background: #ecfdf5; color: #047857; padding: 2px 8px; border-radius: 999px; }",
      ".rn-input { width: 100%; box-sizing: border-box; border: 1px solid #cbd5e1; border-radius: 8px; padding: 8px 10px; font-size: 13px; resize: vertical; min-height: 58px; font-family: inherit; }",
      ".rn-row { display: flex; gap: 8px; margin-top: 8px; align-items: center; }",
      ".rn-btn { background: #0f172a; color: #ffffff; border: none; border-radius: 8px; padding: 8px 14px; font-size: 12px; font-weight: 600; cursor: pointer; }",
      ".rn-btn:hover { background: #1e293b; }",
      ".rn-link { font-size: 12px; color: #2563eb; text-decoration: none; font-weight: 600; margin-left: auto; }",
      ".rn-out { margin-top: 10px; padding: 9px 10px; border-radius: 8px; font-size: 12px; line-height: 1.45; display: none; }",
      ".rn-scam { background: #fef2f2; border: 1px solid #fecaca; color: #991b1b; display: block; }",
      ".rn-warn { background: #fffbeb; border: 1px solid #fde68a; color: #92400e; display: block; }",
      ".rn-safe { background: #f0fdf4; border: 1px solid #bbf7d0; color: #166534; display: block; }",
      ".rn-foot { margin-top: 8px; font-size: 11px; color: #64748b; display: flex; justify-content: space-between; }"
    ].join("\n");

    const card = document.createElement("div");
    card.className = "rn-card";

    const top = document.createElement("div");
    top.className = "rn-top";
    const brand = document.createElement("div");
    brand.className = "rn-brand";
    brand.textContent = "🛡️ Verify with RakshaNet India";
    const pill = document.createElement("span");
    pill.className = "rn-pill";
    pill.textContent = "FREE • 24×7";
    top.appendChild(brand);
    top.appendChild(pill);

    const textarea = document.createElement("textarea");
    textarea.className = "rn-input";
    textarea.placeholder = "Paste SMS, WhatsApp forward, UPI QR link, or URL...";

    const row = document.createElement("div");
    row.className = "rn-row";
    const btn = document.createElement("button");
    btn.className = "rn-btn";
    btn.type = "button";
    btn.textContent = "Scan Now";
    const hub = document.createElement("a");
    hub.className = "rn-link";
    hub.href = HUB_URL;
    hub.target = "_blank";
    hub.rel = "noopener noreferrer";
    hub.textContent = "Open Full Hub →";
    row.appendChild(btn);
    row.appendChild(hub);

    const out = document.createElement("div");
    out.className = "rn-out";

    const foot = document.createElement("div");
    foot.className = "rn-foot";
    const leftFoot = document.createElement("span");
    leftFoot.textContent = "Cyber Helpline: 1930";
    const rightFoot = document.createElement("span");
    rightFoot.textContent = isFloating ? "Built by Devansh Shukla" : "RakshaNet • Devansh Shukla";
    foot.appendChild(leftFoot);
    foot.appendChild(rightFoot);

    btn.addEventListener("click", async () => {
      const val = textarea.value.trim();
      const res = localQuickScan(val);
      out.className = "rn-out " + (res.verdict === "SCAM" ? "rn-scam" : res.verdict === "SUSPICIOUS" ? "rn-warn" : "rn-safe");
      out.textContent = "[" + res.verdict + " | Risk " + res.score + "/100] " + res.detail;

      if (res.verdict === "LIKELY_SAFE" && val.length >= 8 && /^https?:\/\//i.test(val)) {
        try {
          const resp = await fetch(EDGE_CHECK_URL + "?q=" + encodeURIComponent(val));
          if (resp.ok) {
            const remote = await resp.json();
            if (remote && remote.verdict && String(remote.verdict).toUpperCase() !== "SAFE") {
              out.className = "rn-out rn-scam";
              out.textContent = "[" + String(remote.verdict).toUpperCase() + "] Live Edge Threat Intelligence flagged this link. Do not open — Call 1930.";
            }
          }
        } catch (_err) {
          // Keep instant local result silently
        }
      }
    });

    card.appendChild(top);
    card.appendChild(textarea);
    card.appendChild(row);
    card.appendChild(out);
    card.appendChild(foot);
    shadow.appendChild(style);
    shadow.appendChild(card);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", mountWidget);
  } else {
    mountWidget();
  }
})();
