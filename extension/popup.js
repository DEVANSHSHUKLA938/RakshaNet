chrome.storage.local.get(["blockedCount", "lastSync"], (d) => {
  document.getElementById("st").textContent = `Active Blocked Rules: ${d.blockedCount || 0} | Sync: ${d.lastSync || "Ready"}`;
});
document.getElementById("chk").onclick = async () => {
  const u = document.getElementById("u").value.trim();
  if (!u) return;
  document.getElementById("res").textContent = "Checking...";
  const r = await fetch(`https://rakshanet-edge.devanshshukla938.workers.dev/v1/check?url=${encodeURIComponent(u)}`);
  const j = await r.json();
  document.getElementById("res").textContent = `[${j.status}] Risk: ${j.risk}/100 — ${(j.reasons || []).join(", ")}`;
};
document.getElementById("sync").onclick = () => {
  chrome.runtime.sendMessage({ type: "SYNC_NOW" }, () => location.reload());
};
