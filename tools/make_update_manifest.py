"""Write update.json for a new release.

  python tools/make_update_manifest.py 1.3.0 https://example.com/EzyInternet-Setup-1.3.0.exe installer/Output/EzyInternet-Setup-1.3.0.exe [linux_url linux_file] [--notes "..."]

Upload update.json somewhere reachable over https and put its address in Settings > Updates."""

import hashlib
import json
import sys


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


args = sys.argv[1:]
notes = ""
if "--notes" in args:
    i = args.index("--notes")
    notes = args[i + 1]
    del args[i:i + 2]
if len(args) < 3:
    sys.exit(__doc__)
m = {"version": args[0], "notes": notes, "windows": {"url": args[1], "sha256": sha(args[2])}}
if len(args) >= 5:
    m["linux"] = {"url": args[3], "sha256": sha(args[4])}
open("update.json", "w").write(json.dumps(m, indent=2))
print(json.dumps(m, indent=2))
