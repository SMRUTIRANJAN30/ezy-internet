// Ezy Internet browser extension: hands links to the Ezy Internet app on this computer.
const API = "http://127.0.0.1:17780";
const ourDownloads = new Set();          // downloads we started ourselves as a fallback

function setup() {
  chrome.contextMenus.removeAll(() => {
    chrome.contextMenus.create({ id: "ezy-link", title: "Download with Ezy Internet", contexts: ["link"] });
    chrome.contextMenus.create({ id: "ezy-media", title: "Download this with Ezy Internet", contexts: ["video", "audio", "image"] });
    chrome.contextMenus.create({ id: "ezy-page", title: "Send this page's link to Ezy Internet", contexts: ["page"] });
  });
}
chrome.runtime.onInstalled.addListener(setup);
if (chrome.runtime.onStartup) chrome.runtime.onStartup.addListener(setup);

async function cookiesFor(url) {
  try {
    if (!/^https?:/i.test(url)) return "";
    const list = await chrome.cookies.getAll({ url });
    return list.map(c => `${c.name}=${c.value}`).join("; ");
  } catch (e) { return ""; }
}

async function send(url, referrer) {
  const body = { url, referrer: referrer || "", userAgent: navigator.userAgent, cookies: await cookiesFor(url) };
  const r = await fetch(API + "/add", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  if (!r.ok) throw new Error("Ezy Internet replied " + r.status);
  flash("✓", "#86C08A");
  return true;
}

function flash(text, color) {
  chrome.action.setBadgeBackgroundColor({ color });
  chrome.action.setBadgeText({ text });
  setTimeout(() => chrome.action.setBadgeText({ text: "" }), 2500);
}

chrome.contextMenus.onClicked.addListener(async (info, tab) => {
  const url = info.linkUrl || info.srcUrl || info.pageUrl || (tab && tab.url);
  if (!url) return;
  try {
    await send(url, info.pageUrl || (tab && tab.url));
  } catch (e) {
    flash("OFF", "#E2685C");          // app not running: let the browser download it instead
    if (/^https?:/i.test(url)) {
      chrome.downloads.download({ url }, id => { if (id) ourDownloads.add(id); });
    }
  }
});

// Optional: catch every browser download and send it to Ezy Internet instead.
chrome.downloads.onCreated.addListener(async item => {
  const { catchAll = false, minMB = 1 } = await chrome.storage.local.get(["catchAll", "minMB"]);
  if (!catchAll || ourDownloads.has(item.id)) return;
  const url = item.finalUrl || item.url;
  if (!/^https?:/i.test(url)) return;                       // blob:, data: can't be re-downloaded
  if (item.totalBytes > 0 && item.totalBytes < minMB * 1024 * 1024) return;
  try {
    await send(url, item.referrer);
    chrome.downloads.cancel(item.id, () => chrome.downloads.erase({ id: item.id }));
  } catch (e) { /* app not running: leave the browser download alone */ }
});

chrome.runtime.onMessage.addListener((msg, sender, reply) => {
  if (msg.type === "send") {
    send(msg.url, "").then(() => reply({ ok: true })).catch(e => reply({ ok: false, error: String(e) }));
    return true;
  }
});
