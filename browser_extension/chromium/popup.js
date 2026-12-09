const API = "http://127.0.0.1:17780";
const $ = id => document.getElementById(id);

fetch(API + "/ping").then(r => r.json()).then(j => {
  $("status").className = "status on";
  $("stext").textContent = `Connected to ${j.app} ${j.version}`;
}).catch(() => {
  $("status").className = "status off";
  $("stext").textContent = "Ezy Internet is not running. Start the app.";
});

chrome.storage.local.get(["catchAll", "minMB"]).then(v => {
  $("catch").checked = !!v.catchAll;
  $("min").value = v.minMB ?? 1;
});
$("catch").addEventListener("change", e => chrome.storage.local.set({ catchAll: e.target.checked }));
$("min").addEventListener("change", e => chrome.storage.local.set({ minMB: Math.max(0, Number(e.target.value) || 0) }));

$("go").addEventListener("click", () => {
  const url = $("url").value.trim();
  if (!url) return;
  chrome.runtime.sendMessage({ type: "send", url }, r => {
    $("msg").textContent = r && r.ok ? "Sent ✓" : "Could not reach Ezy Internet.";
    if (r && r.ok) $("url").value = "";
  });
});
