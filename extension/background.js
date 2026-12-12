const BLOCKLIST_API = "https://rakshanet-edge.devanshshukla938.workers.dev/api/blocklist";

async function syncEdgeBlocklist() {
  try {
    const res = await fetch(BLOCKLIST_API);
    if (!res.ok) return;
    const data = await res.json();
    const entries = data.entries || [];
    const domains = new Set();
    for (const e of entries) {
      const m = (e.summary || "").match(/([a-z0-9.-]+\.[a-z]{2,})/ig);
      if (m) m.forEach((d) => { if (!d.includes("gov.in") && !d.includes("nic.in")) domains.add(d.toLowerCase()); });
    }
    const existing = await chrome.declarativeNetRequest.getDynamicRules();
    const removeIds = existing.map((r) => r.id);
    const addRules = Array.from(domains).slice(0, 200).map((dom, idx) => ({
      id: idx + 1,
      priority: 1,
      action: { type: "redirect", redirect: { extensionPath: "/blocked.html" } },
      condition: { urlFilter: `||${dom}`, resourceTypes: ["main_frame"] }
    }));
    await chrome.declarativeNetRequest.updateDynamicRules({ removeRuleIds: removeIds, addRules });
    await chrome.storage.local.set({ blockedCount: addRules.length, lastSync: new Date().toLocaleTimeString() });
  } catch (_) {}
}

chrome.runtime.onInstalled.addListener(() => {
  syncEdgeBlocklist();
  chrome.alarms.create("rn_sync", { periodInMinutes: 15 });
});
chrome.alarms.onAlarm.addListener((a) => { if (a.name === "rn_sync") syncEdgeBlocklist(); });
chrome.runtime.onMessage.addListener((msg, _s, sendResponse) => {
  if (msg && msg.type === "SYNC_NOW") { syncEdgeBlocklist().then(() => sendResponse({ ok: true })); return true; }
});
