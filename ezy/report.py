"""Diagnostic report: what the app sees, measured values only. Contains no cookies, tokens or file contents."""

import json
import platform
import time

from . import APP_NAME, APP_VERSION


def _fmt_rate(b):
    return f"{b / 1e6:.2f} MB/s" if b >= 1e6 else f"{b / 1e3:.0f} KB/s"


def snapshot(mgr):
    """Plain data (JSON-safe) used by the report, the CLI and the API."""
    links = []
    for l in mgr.links():
        h = mgr.health.get(l.key)
        d, m = mgr.used(l.key)
        links.append({
            "key": l.key, "name": l.name, "type": l.kind, "status": l.status, "usable": l.usable,
            "ipv4": l.ipv4, "gateway": l.gateway, "public_ip": mgr.public_ip.get(l.key, ""),
            "health": h.state if l.usable else "Down", "score": h.score,
            "latency_ms": round(h.latency, 1) if h.latency is not None else None,
            "jitter_ms": round(h.jitter, 1) if h.jitter is not None else None,
            "loss_pct": round(h.loss, 1) if h.loss is not None else None,
            "uptime_s": int(h.uptime), "captive_portal": h.portal,
            "peak_down_Bps": int(h.peak_down), "used_today": d, "used_month": m,
            "role": mgr.pref(l.key).get("role", "normal"),
            "route": next((r for k, r in mgr.route_reasons if k == l.key), ""),
        })
    downloads = [{
        "id": t.id, "name": t.name, "kind": t.kind, "status": t.status, "progress": round(t.progress * 100, 1),
        "size": t.total, "done": t.done, "speed_Bps": int(t.speed), "priority": t.priority,
        "error": t.error, "verify": t.verify,
        "per_connection": {mgr.nm(k): int(v) for k, v in t.link_total.items()},
    } for t in mgr.tasks]
    return {
        "app": APP_NAME, "version": APP_VERSION, "time": time.strftime("%Y-%m-%d %H:%M:%S"),
        "os": f"{platform.system()} {platform.release()} ({platform.version()})",
        "strategy": mgr.settings.get("strategy", "max"), "slow_mode": bool(mgr.settings.get("slow_mode")),
        "schedule": mgr.schedule_text() if mgr.settings.get("schedule_on") else "off",
        "connections_in_use": [l.key for l in mgr.active_links()],
        "shared_lines": mgr.shared_groups(),
        "links": links, "downloads": downloads,
    }


def text_report(mgr):
    s = snapshot(mgr)
    out = [f"{s['app']} {s['version']} - diagnostic report - {s['time']}", f"System: {s['os']}",
           f"Strategy: {s['strategy']}   Slow mode: {s['slow_mode']}   Schedule: {s['schedule']}", ""]
    out.append("CONNECTIONS (measured: TCP handshake latency/jitter/loss over the last ~60 s)")
    for l in s["links"]:
        out.append(f"- {l['name']} [{l['type']}] {l['status']} / {l['health']}"
                   + (f" score {l['score']}" if l['score'] is not None else ""))
        out.append(f"    IP {l['ipv4'] or '-'}  gateway {l['gateway'] or '-'}  public {l['public_ip'] or '-'}")
        out.append(f"    latency {l['latency_ms']} ms  jitter {l['jitter_ms']} ms  loss {l['loss_pct']}%  "
                   f"uptime {l['uptime_s']} s  portal {l['captive_portal']}  peak {_fmt_rate(l['peak_down_Bps'])}")
        out.append(f"    data used by Ezy: today {l['used_today'] / 1e6:.1f} MB, month {l['used_month'] / 1e6:.1f} MB")
        out.append(f"    routing: {l['route']}")
    if s["shared_lines"]:
        out.append(f"Same internet line (same public IP): {s['shared_lines']}")
    out += ["", "DOWNLOADS"]
    for d in s["downloads"]:
        out.append(f"- {d['name']} [{d['kind']}] {d['status']} {d['progress']}%  {_fmt_rate(d['speed_Bps'])}  "
                   f"priority {d['priority']}" + (f"  error: {d['error']}" if d['error'] else "")
                   + (f"  check: {d['verify']}" if d['verify'] else ""))
    out += ["", "RECENT EVENTS"]
    for t, lvl, txt in list(mgr.events)[:60]:
        out.append(f"{time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(t))} [{lvl}] {txt}")
    out += ["", "RAW", json.dumps(s, indent=1)]
    return "\n".join(out)
