(function () {
  if (document.getElementById("rakshanet-global-nav")) return;

  const current = (window.location.pathname.split("/").pop() || "index.html").toLowerCase();
  const links = [
    { href: "index.html", label: "🛡️ Defense Hub" },
    { href: "guide.html", label: "📖 User Guide (7 भाषाएँ)" },
    { href: "shiksha.html", label: "📚 Cyber Shiksha" },
    { href: "api-docs.html", label: "⚙️ B2B API" },
    { href: "privacy.html", label: "🔒 DPDP Privacy" },
  ];

  const bar = document.createElement("nav");
  bar.id = "rakshanet-global-nav";
  bar.setAttribute("aria-label", "RakshaNet Global Navigation");
  bar.style.cssText = [
    "background:#0f172a",
    "color:#f8fafc",
    "padding:8px 16px",
    "display:flex",
    "flex-wrap:wrap",
    "align-items:center",
    "justify-content:center",
    "gap:8px",
    "font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif",
    "font-size:13px",
    "border-bottom:1px solid #1e293b",
  ].join(";");

  links.forEach((item) => {
    const a = document.createElement("a");
    a.href = item.href;
    a.textContent = item.label;
    const isActive = current === item.href || (current === "" && item.href === "index.html");
    a.style.cssText = [
      "text-decoration:none",
      "padding:5px 12px",
      "border-radius:999px",
      "font-weight:700",
      "transition:background 0.15s ease",
      isActive ? "background:#38bdf8;color:#0f172a;" : "background:#1e293b;color:#e2e8f0;",
    ].join(";");
    bar.appendChild(a);
  });

  if (document.body) {
    document.body.insertBefore(bar, document.body.firstChild);
  }
})();
