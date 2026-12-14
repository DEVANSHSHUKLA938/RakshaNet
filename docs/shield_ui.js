(function () {
  const EDGE_BASE = "https://rakshanet-edge.devanshshukla938.workers.dev";
  const mount = document.getElementById("rakshanet-live-shields");
  if (!mount) return;

  const style = document.createElement("style");
  style.textContent = `
    .rn-shield-card { background:#ffffff; border:1px solid #e2e8f0; border-radius:16px; padding:20px; box-shadow:0 2px 8px rgba(15,23,42,0.05); font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif; color:#0f172a; }
    .rn-shield-head { display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:10px; margin-bottom:14px; }
    .rn-shield-title { margin:0; font-size:1.15rem; font-weight:800; }
    .rn-shield-tabs { display:flex; flex-wrap:wrap; gap:8px; margin-bottom:14px; }
    .rn-tab-btn { background:#f1f5f9; color:#1e293b; border:1px solid #e2e8f0; border-radius:10px; padding:8px 14px; font-size:0.88rem; font-weight:700; cursor:pointer; }
    .rn-tab-btn.active { background:#0f172a; color:#ffffff; border-color:#0f172a; }
    .rn-panel { display:none; }
    .rn-panel.active { display:block; }
    .rn-input, .rn-select { width:100%; border:1px solid #cbd5e1; border-radius:10px; padding:10px 12px; font-size:0.94rem; font-family:inherit; background:#f8fafc; color:#0f172a; box-sizing:border-box; }
    .rn-row { display:flex; flex-wrap:wrap; gap:10px; margin-top:10px; align-items:center; }
    .rn-go-btn { background:#0f172a; color:#ffffff; border:none; border-radius:10px; padding:10px 18px; font-size:0.9rem; font-weight:700; cursor:pointer; }
    .rn-go-btn:disabled { opacity:0.6; cursor:not-allowed; }
    .rn-result { margin-top:14px; padding:14px; border-radius:12px; border:1px solid #cbd5e1; background:#f8fafc; font-size:0.9rem; white-space:pre-wrap; word-break:break-word; display:none; }
    .rn-result.show { display:block; }
    .rn-result.danger { background:#fef2f2; border-color:#fecaca; color:#991b1b; }
    .rn-result.safe { background:#ecfdf5; border-color:#a7f3d0; color:#065f46; }
    .rn-result.warn { background:#fffbeb; border-color:#fde68a; color:#92400e; }
  `;
  document.head.appendChild(style);

  function el(tag, attrs, text) {
    const node = document.createElement(tag);
    if (attrs) {
      Object.keys(attrs).forEach((k) => {
        if (k === "className") node.className = attrs[k];
        else node.setAttribute(k, attrs[k]);
      });
    }
    if (text !== undefined) node.textContent = text;
    return node;
  }

  const card = el("div", { className: "rn-shield-card" });
  const head = el("div", { className: "rn-shield-head" });
  head.appendChild(el("h2", { className: "rn-shield-title" }, "🛡️ RakshaNet Live Citizen & Startup Shields (₹0 Free)"));
  head.appendChild(el("span", { style: "font-size:0.8rem;color:#475569;font-weight:600;" }, "DPDP PII Auto-Scrubbed • Zero Storage"));
  card.appendChild(head);

  const tabsBar = el("div", { className: "rn-shield-tabs" });
  const tabDefs = [
    { id: "scam", label: "🚨 Scam / Digital Arrest Check" },
    { id: "upi", label: "💳 UPI QR / Link Check" },
    { id: "owasp", label: "🔒 Startup OWASP Audit" },
    { id: "evidence", label: "🧾 1930 Evidence Kit" },
  ];
  const panels = {};
  const tabBtns = {};

  function activateTab(id) {
    Object.keys(panels).forEach((k) => {
      panels[k].classList.toggle("active", k === id);
      tabBtns[k].classList.toggle("active", k === id);
    });
  }

  tabDefs.forEach((t, idx) => {
    const b = el("button", { className: "rn-tab-btn" + (idx === 0 ? " active" : ""), type: "button" }, t.label);
    b.addEventListener("click", () => activateTab(t.id));
    tabBtns[t.id] = b;
    tabsBar.appendChild(b);
  });
  card.appendChild(tabsBar);

  async function callShield(endpoint, payload, statusBox, btn) {
    btn.disabled = true;
    statusBox.className = "rn-result show warn";
    statusBox.textContent = "Checking via RakshaNet Edge Shield...";

    async function attempt(timeoutMs) {
      const ctrl = new AbortController();
      const timer = setTimeout(() => ctrl.abort(), timeoutMs);
      try {
        const res = await fetch(EDGE_BASE + endpoint, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
          signal: ctrl.signal,
        });
        clearTimeout(timer);
        const data = await res.json().catch(() => ({}));
        return { ok: res.ok, status: res.status, data };
      } catch (err) {
        clearTimeout(timer);
        throw err;
      }
    }

    try {
      let out;
      try {
        out = await attempt(18000);
        if (!out.ok && (out.status === 502 || out.status === 503 || out.status === 504)) {
          statusBox.textContent = "Waking up RakshaNet Shield (Render cold-start ~25s)... retrying automatically...";
          out = await attempt(30000);
        }
      } catch (_) {
        statusBox.textContent = "Waking up RakshaNet Shield (Render cold-start ~25s)... retrying automatically...";
        out = await attempt(30000);
      }

      const d = out.data || {};
      if (!out.ok || d.ok === false) {
        statusBox.className = "rn-result show danger";
        statusBox.textContent = "Error: " + (d.error || ("HTTP " + out.status));
      } else {
        const r = d.result || d;
        const risk = String(r.verdict || r.risk_level || r.grade || "CHECKED").toUpperCase();
        const isDanger = ["SCAM", "HIGH", "CRITICAL", "D", "F"].some((x) => risk.includes(x));
        const isSafe = ["SAFE", "LOW", "A+", "A", "B"].some((x) => risk === x || risk.startsWith(x));
        statusBox.className = "rn-result show " + (isDanger ? "danger" : isSafe ? "safe" : "warn");
        const lines = [];
        if (d.filing_kit_text) {
          statusBox.className = "rn-result show safe";
          statusBox.textContent = d.filing_kit_text;
          return;
        }
        if (r.verdict) lines.push("Verdict: " + r.verdict + (r.risk_score !== undefined ? " (Risk Score: " + r.risk_score + "/100)" : ""));
        if (r.grade) lines.push("Security Grade: " + r.grade + (r.security_score !== undefined ? " (" + r.security_score + "/100)" : ""));
        if (r.category_title) lines.push("Category: " + r.category_title);
        if (r.golden_rule) lines.push("Golden Rule: " + r.golden_rule);
        if (r.summary) lines.push("Summary: " + r.summary);
        if (d.pii_redacted) lines.push("Privacy: Personal Aadhaar/PAN/Phone details were automatically scrubbed.");
        if (Array.isArray(r.red_flags) && r.red_flags.length) lines.push("Red Flags: " + r.red_flags.join(" | "));
        if (Array.isArray(r.findings) && r.findings.length) lines.push("Findings: " + r.findings.map((f) => f.header || f.issue || JSON.stringify(f)).join(" | "));
        statusBox.textContent = lines.length ? lines.join("\n") : JSON.stringify(d, null, 2);
      }
    } catch (err) {
      statusBox.className = "rn-result show danger";
      statusBox.textContent = "Network timeout. Please try again in 10 seconds.";
    } finally {
      btn.disabled = false;
    }
  }

  // Panel 1: Scam Check
  const pScam = el("div", { className: "rn-panel active" });
  const scamTxt = el("textarea", { className: "rn-input", rows: "3", placeholder: "Paste suspicious SMS, WhatsApp forward, Digital Arrest threat, or fake job message..." });
  const scamRow = el("div", { className: "rn-row" });
  const scamLang = el("select", { className: "rn-select", style: "max-width:170px;" });
  [["hinglish", "Hinglish"], ["en", "English"], ["hi", "हिन्दी"], ["mr", "मराठी"], ["ta", "தமிழ்"], ["te", "తెలుగు"], ["gu", "ગુજરાતી"], ["bn", "বাংলা"]].forEach(([val, lbl]) => {
    scamLang.appendChild(el("option", { value: val }, lbl));
  });
  const scamBtn = el("button", { className: "rn-go-btn", type: "button" }, "Scan Message →");
  const scamRes = el("div", { className: "rn-result" });
  scamBtn.addEventListener("click", () => callShield("/v1/citizen/scam-check", { text: scamTxt.value, lang: scamLang.value }, scamRes, scamBtn));
  scamRow.appendChild(scamLang);
  scamRow.appendChild(scamBtn);
  pScam.appendChild(scamTxt);
  pScam.appendChild(scamRow);
  pScam.appendChild(scamRes);
  panels.scam = pScam;
  card.appendChild(pScam);

  // Panel 2: UPI QR Check
  const pUpi = el("div", { className: "rn-panel" });
  const upiInput = el("input", { id: "rn-upi-uri-input", className: "rn-input", type: "text", placeholder: "Paste UPI QR text (e.g. upi://pay?pa=name@ybl&pn=Refund&am=5000)" });
  const upiRow = el("div", { className: "rn-row", id: "rn-upi-action-row" });
  const upiBtn = el("button", { className: "rn-go-btn", type: "button" }, "Check UPI QR →");
  const upiRes = el("div", { className: "rn-result" });
  upiBtn.addEventListener("click", () => callShield("/v1/citizen/upi-qr-check", { uri: upiInput.value }, upiRes, upiBtn));
  upiRow.appendChild(upiBtn);
  const qrFile = el("input", { id: "rn-qr-file-input", type: "file", accept: "image/*", style: "display:none;" });
  const qrFileBtn = el("button", { className: "rn-tab-btn", type: "button" }, "📷 Scan QR Photo (On-Device)");
  qrFileBtn.addEventListener("click", () => qrFile.click());
  function loadJsQR() {
    if (window.jsQR) return Promise.resolve(window.jsQR);
    return new Promise((resolve, reject) => {
      const s = document.createElement("script");
      s.src = "https://cdn.jsdelivr.net/npm/jsqr@1.4.0/dist/jsQR.min.js";
      s.onload = () => (window.jsQR ? resolve(window.jsQR) : reject(new Error("jsQR failed to load")));
      s.onerror = () => reject(new Error("Could not load offline QR decoder"));
      document.head.appendChild(s);
    });
  }

  async function decodeQrLocally(file) {
    if ("BarcodeDetector" in window) {
      try {
        const bmp = await createImageBitmap(file);
        const detector = new BarcodeDetector({ formats: ["qr_code"] });
        const codes = await detector.detect(bmp);
        if (codes && codes.length && codes[0].rawValue) return codes[0].rawValue;
      } catch (_) {}
    }
    const jsQR = await loadJsQR();
    const imgUrl = URL.createObjectURL(file);
    try {
      const img = await new Promise((resolve, reject) => {
        const i = new Image();
        i.onload = () => resolve(i);
        i.onerror = reject;
        i.src = imgUrl;
      });
      const maxSide = 1200;
      const scale = Math.min(1, maxSide / Math.max(img.width, img.height));
      const w = Math.max(1, Math.round(img.width * scale));
      const h = Math.max(1, Math.round(img.height * scale));
      const canvas = document.createElement("canvas");
      canvas.width = w;
      canvas.height = h;
      const ctx = canvas.getContext("2d");
      ctx.drawImage(img, 0, 0, w, h);
      const imageData = ctx.getImageData(0, 0, w, h);
      const code = jsQR(imageData.data, w, h, { inversionAttempts: "attemptBoth" });
      return code && code.data ? code.data : "";
    } finally {
      URL.revokeObjectURL(imgUrl);
    }
  }

  qrFile.addEventListener("change", async () => {
    const file = qrFile.files && qrFile.files[0];
    if (!file) return;
    try {
      upiRes.className = "rn-result show warn";
      upiRes.textContent = "Scanning QR locally on your device (zero upload)...";
      const decoded = await decodeQrLocally(file);
      if (!decoded) {
        upiRes.className = "rn-result show warn";
        upiRes.textContent = "No QR code detected in this image. Try cropping closer to the QR square or paste the upi:// link.";
        return;
      }
      upiInput.value = decoded;
      callShield("/v1/citizen/upi-qr-check", { uri: decoded }, upiRes, upiBtn);
    } catch (e) {
      upiRes.className = "rn-result show danger";
      upiRes.textContent = "Could not read QR image locally: " + (e && e.message ? e.message : "unknown error");
    } finally {
      qrFile.value = "";
    }
  });
  upiRow.appendChild(qrFileBtn);
  upiRow.appendChild(qrFile);
  pUpi.appendChild(upiInput);
  pUpi.appendChild(upiRow);
  pUpi.appendChild(upiRes);
  panels.upi = pUpi;
  card.appendChild(pUpi);

  // Panel 3: Startup OWASP Audit
  const pOwasp = el("div", { className: "rn-panel" });
  const owaspInput = el("input", { className: "rn-input", type: "url", placeholder: "Enter public website URL (e.g. https://example.com)" });
  const owaspRow = el("div", { className: "rn-row" });
  const owaspBtn = el("button", { className: "rn-go-btn", type: "button" }, "Run Passive OWASP Audit →");
  const owaspRes = el("div", { className: "rn-result" });
  owaspBtn.addEventListener("click", () => callShield("/v1/citizen/owasp-audit", { url: owaspInput.value }, owaspRes, owaspBtn));
  owaspRow.appendChild(owaspBtn);
  pOwasp.appendChild(owaspInput);
  pOwasp.appendChild(owaspRow);
  pOwasp.appendChild(owaspRes);
  panels.owasp = pOwasp;
  card.appendChild(pOwasp);

  // Panel 4: 1930 Golden-Hour Evidence Kit
  const pEv = el("div", { className: "rn-panel" });
  const evSummary = el("textarea", { className: "rn-input", rows: "3", placeholder: "Describe what happened (include scammer UPI ID, phone number, or UTR if known)..." });
  const evRow = el("div", { className: "rn-row" });
  const evChannel = el("select", { className: "rn-select", style: "max-width:170px;" });
  ["WHATSAPP", "PHONE_CALL", "VIDEO_CALL", "UPI_QR", "SMS_LINK", "APK_MALWARE"].forEach((ch) => {
    evChannel.appendChild(el("option", { value: ch }, ch.replace("_", " ")));
  });
  const evAmt = el("input", { className: "rn-input", type: "number", min: "0", step: "1", placeholder: "Loss Amount (₹)", style: "max-width:160px;" });
  const evBtn = el("button", { className: "rn-go-btn", type: "button" }, "Generate 1930 Evidence Kit →");
  const evRes = el("div", { className: "rn-result" });
  evBtn.addEventListener("click", () => callShield("/v1/citizen/evidence-packet", {
    incident_summary: evSummary.value,
    scam_channel: evChannel.value,
    suspected_amount_inr: Number(evAmt.value || 0),
  }, evRes, evBtn));
  evRow.appendChild(evChannel);
  evRow.appendChild(evAmt);
  evRow.appendChild(evBtn);
  pEv.appendChild(evSummary);
  pEv.appendChild(evRow);
  pEv.appendChild(evRes);
  panels.evidence = pEv;
  card.appendChild(pEv);

  const linksRow = el("div", { id: "rn-quick-pages", style: "margin-top:14px;padding-top:12px;border-top:1px solid #e2e8f0;display:flex;flex-wrap:wrap;gap:8px;" });
  [
    ["guide.html", "📖 User Guide (7 भाषाएँ)"],
    ["shiksha.html", "📚 2-Min Cyber Shiksha"],
    ["api-docs.html", "⚙️ B2B API & Feeds"],
    ["privacy.html", "🔒 DPDP Privacy Policy"],
  ].forEach(([href, lbl]) => {
    linksRow.appendChild(el("a", {
      href: href,
      style: "background:#f1f5f9;color:#0f172a;border:1px solid #cbd5e1;border-radius:999px;padding:6px 12px;font-size:0.82rem;font-weight:700;text-decoration:none;",
    }, lbl));
  });
  card.appendChild(linksRow);
  mount.appendChild(card);
})();
