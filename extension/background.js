// RakshaNet India 3.0 — Chrome Extension v2 Background Sync Worker
// Author: Devansh Shukla (Solo Architect, RakshaNet India)

const BLOCKLIST_URL = "https://devanshshukla938.github.io/RakshaNet/blocklist.json";
const ALARM_NAME = "rakshanet_blocklist_sync";

async function syncBlocklist() {
  try {
    const resp = await fetch(BLOCKLIST_URL, { cache: "no-store" });
    if (!resp.ok) return;
    const data = await resp.json();
    const domains = Array.isArray(data.domains) ? data.domains.slice(0, 5000) : [];
    await chrome.storage.local.set({
      rakshanet_blocklist: domains,
      rakshanet_updated_ist: data.updated_at_ist || new Date().toISOString(),
      rakshanet_total_domains: domains.length
    });
  } catch (_err) {
    // Offline or network hiccup — retain last cached blocklist silently
  }
}

chrome.runtime.onInstalled.addListener(() => {
  chrome.alarms.create(ALARM_NAME, { periodInMinutes: 360 });
  syncBlocklist();
});

chrome.alarms.onAlarm.addListener((alarm) => {
  if (alarm.name === ALARM_NAME) {
    syncBlocklist();
  }
});
