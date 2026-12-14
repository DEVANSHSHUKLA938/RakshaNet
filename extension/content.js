// RakshaNet India 3.0 — On-Device Real-Time Scam & Phishing Shield
// Runs 100% locally on WhatsApp Web, Gmail, and YouTube (Zero Chat/Email Exfiltration)
// Author: Devansh Shukla (Solo Architect, RakshaNet India)

(() => {
  const BANNER_ID = "rakshanet-v2-live-banner";
  let cachedBlocklist = new Set();
  let lastWarningKey = "";
  let scanTimer = null;

  const SCAM_PATTERNS = [
    {
      id: "DIGITAL_ARREST",
      label: "Digital Arrest / Fake Police Extortion",
      re: /\b(?:digital\s+arrest|rbi\s+(?:safe|verification)\s+account|fedex.{0,35}drugs|stay\s+on\s+(?:skype|video)\s+call)\b/i
    },
    {
      id: "UPI_FRAUD",
      label: "UPI PIN / QR-to-Receive Scam",
      re: /\b(?:(?:enter|put)\s+(?:upi\s+)?pin\s+to\s+(?:receive|claim|refund)|scan\s+(?:this\s+)?qr.{0,30}(?:receive|cashback|refund))\b/i
    },
    {
      id: "APK_MALWARE",
      label: "Malicious WhatsApp .apk / Remote-Access Lure",
      re: /\b(?:(?:rto|challan|pm\s*kisan|wedding|shaadi|sbi|kyc).{0,25}\.apk|install\s+(?:anydesk|teamviewer|quicksupport))\b/i
    },
    {
      id: "FAKE_JOB_SMS",
      label: "Fake Part-Time Job / Telegram Prepaid Task",
      re: /\b(?:earn\s*(?:rs\.?|₹)?\s*\d{3,5}\s*(?:to|-)\s*(?:rs\.?|₹)?\s*\d{3,5}\s*daily|like\s+youtube\s+videos?.{0,35}telegram)\b/i
    }
  ];

  function loadBlocklist() {
    if (typeof chrome !== "undefined" && chrome.storage && chrome.storage.local) {
      chrome.storage.local.get(["rakshanet_blocklist"], (res) => {
        if (Array.isArray(res.rakshanet_blocklist)) {
          cachedBlocklist = new Set(res.rakshanet_blocklist.map((d) => String(d).toLowerCase()));
        }
      });
    }
  }

  function showBanner(titleText, detailText, warningKey) {
    if (warningKey === lastWarningKey && document.getElementById(BANNER_ID)) return;
    lastWarningKey = warningKey;

    const old = document.getElementById(BANNER_ID);
    if (old) old.remove();

    const bar = document.createElement("div");
    bar.id = BANNER_ID;
    bar.style.cssText = [
      "position:fixed", "top:12px", "right:16px", "z-index:2147483647",
      "max-width:410px", "background:#7f1d1d", "color:#ffffff",
      "border:2px solid #fca5a5", "border-radius:12px", "padding:12px 14px",
      "box-shadow:0 10px 28px rgba(0,0,0,0.35)",
      "font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif",
      "font-size:13px", "line-height:1.45"
    ].join(";");

    const header = document.createElement("div");
    header.style.cssText = "display:flex;justify-content:space-between;align-items:center;font-weight:700;margin-bottom:4px;";

    const title = document.createElement("span");
    title.textContent = "🛡️ RakshaNet Alert: " + titleText;

    const closeBtn = document.createElement("button");
    closeBtn.textContent = "✕";
    closeBtn.style.cssText = "background:none;border:none;color:#fecaca;font-size:15px;cursor:pointer;padding:0 4px;";
    closeBtn.addEventListener("click", () => bar.remove());

    header.appendChild(title);
    header.appendChild(closeBtn);

    const body = document.createElement("div");
    body.textContent = detailText + " Never share OTP, UPI PIN, or install unknown .apk files. Call 1930 immediately.";

    const footer = document.createElement("div");
    footer.style.cssText = "margin-top:8px;display:flex;gap:10px;align-items:center;font-size:12px;";

    const hubLink = document.createElement("a");
    hubLink.href = "https://devanshshukla938.github.io/RakshaNet/";
    hubLink.target = "_blank";
    hubLink.rel = "noopener noreferrer";
    hubLink.textContent = "Verify on RakshaNet Hub →";
    hubLink.style.cssText = "color:#fde68a;font-weight:600;text-decoration:underline;";

    footer.appendChild(hubLink);
    bar.appendChild(header);
    bar.appendChild(body);
    bar.appendChild(footer);
    document.body.appendChild(bar);

    if (typeof chrome !== "undefined" && chrome.storage && chrome.storage.local) {
      chrome.storage.local.get(["rakshanet_alerts_blocked"], (res) => {
        const nextCount = (Number(res.rakshanet_alerts_blocked) || 0) + 1;
        chrome.storage.local.set({ rakshanet_alerts_blocked: nextCount });
      });
    }
  }

  function scanVisiblePage() {
    const textSample = (document.body && document.body.innerText ? document.body.innerText : "").slice(-6000);
    for (const rule of SCAM_PATTERNS) {
      if (rule.re.test(textSample)) {
        showBanner(rule.label, "High-risk Indian scam pattern detected on this page.", rule.id);
        return;
      }
    }

    if (cachedBlocklist.size > 0) {
      const links = document.querySelectorAll("a[href^='http']");
      for (const a of links) {
        try {
          const host = new URL(a.href).hostname.toLowerCase();
          if (cachedBlocklist.has(host)) {
            showBanner("Blocked Phishing Domain", "Malicious link detected: " + host + ".", "DOM:" + host);
            return;
          }
        } catch (_e) {
          // Ignore malformed hrefs
        }
      }
    }
  }

  function scheduleScan() {
    if (scanTimer) clearTimeout(scanTimer);
    scanTimer = setTimeout(scanVisiblePage, 900);
  }

  loadBlocklist();
  scheduleScan();

  const observer = new MutationObserver(scheduleScan);
  if (document.body) {
    observer.observe(document.body, { childList: true, subtree: true });
  }
})();
