#!/usr/bin/env python3
"""Publish a build as a GitHub pre-release and keep only the newest KEEP.

usage: publish.py BUILD_DIR COMMIT_SHA   (needs GITHUB_TOKEN)
"""
import json
import os
import sys
import time
import urllib.request

REPO = os.environ.get("GH_REPO", "FERAL-OS/FERAL-OS")
API = os.environ.get("GH_API", "https://api.github.com") + "/repos/" + REPO
KEEP = int(os.environ.get("KEEP", "5"))
PREFIX = "snapshot-"


def call(method, url, data=None, kind="application/json", length=None):
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Authorization", "Bearer " + os.environ["GITHUB_TOKEN"])
    req.add_header("Accept", "application/vnd.github+json")
    if data is not None:
        req.add_header("Content-Type", kind)
    if length is not None:
        req.add_header("Content-Length", str(length))
    with urllib.request.urlopen(req, timeout=1800) as res:
        body = res.read()
    return json.loads(body) if body else None


def main(folder, sha):
    now = time.gmtime()
    date = time.strftime("%Y-%m-%d", now)
    notes = (
        f"Automatic snapshot of {sha}. Untested.\n\n"
        "uConsole A-06 only.\n\n"
        "**`root` has no password.** Set one with `passwd` after logging in."
    )
    # stays a draft until every file is up
    release = call("POST", API + "/releases", json.dumps({
        "tag_name": PREFIX + time.strftime("%Y-%m-%d-%H%M", now),
        "target_commitish": sha,
        "name": "Snapshot " + date,
        "body": notes,
        "draft": True,
        "prerelease": True,
    }).encode())
    url = f"{API}/releases/{release['id']}"
    upload = release["upload_url"].split("{")[0]
    try:
        files = [("feral.img.xz", f"feral-{date}.img.xz"),
                 ("SHA256SUMS", "SHA256SUMS")]
        # what the update command on a device downloads; names must not change
        files += [(n, n) for n in ("feral-update.img.xz", "feral-update.txt",
                            "feral-update.ppm.gz")
                  if os.path.exists(os.path.join(folder, n))]
        for name, label in files:
            path = os.path.join(folder, name)
            with open(path, "rb") as f:
                data = f.read()
            if name == "SHA256SUMS":
                data = data.replace(b"feral.img.xz", f"feral-{date}.img.xz".encode())
            call("POST", f"{upload}?name={label}", data,
                 "application/octet-stream", len(data))
        call("PATCH", url, json.dumps({"draft": False}).encode())
    except Exception:
        call("DELETE", url)
        raise

    # only ever touches releases this script made
    snapshots = sorted(
        (r for r in call("GET", API + "/releases?per_page=100")
         if r["tag_name"].startswith(PREFIX) and not r["draft"]),
        key=lambda r: r["tag_name"], reverse=True)
    for old in snapshots[KEEP:]:
        call("DELETE", f"{API}/releases/{old['id']}")
        call("DELETE", f"{API}/git/refs/tags/{old['tag_name']}")
    print("published " + release["name"])


if __name__ == "__main__":
    main(*sys.argv[1:])
