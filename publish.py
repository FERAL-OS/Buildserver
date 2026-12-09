#!/usr/bin/env python3
"""Publish a build to GitHub and keep only the newest KEEP snapshots.

Normally a build becomes a snapshot (a pre-release). If the build's version
(the VERSION file in the OS repo) is new, it becomes a proper release instead,
tagged v<number>. A version containing "pre release" is never a release.

usage: publish.py BUILD_DIR COMMIT_SHA   (needs GITHUB_TOKEN)
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request

REPO = os.environ.get("GH_REPO", "FERAL-OS/FERAL-OS")
API = os.environ.get("GH_API", "https://api.github.com") + "/repos/" + REPO
KEEP = int(os.environ.get("KEEP", "5"))
PREFIX = "snapshot-"
BOARD = os.environ.get("BOARD", "uconsole-a06")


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


def build_version(folder):
    """The version line the build was made with, or empty."""
    try:
        with open(os.path.join(folder, f"feral-update-{BOARD}.txt")) as f:
            for line in f:
                if line.startswith("version="):
                    return line[len("version="):].strip()
    except OSError:
        pass
    return ""


def release_tag(version):
    """v<number> for a version that deserves a proper release, else None."""
    words = version.split()
    if not words or "pre release" in version.lower() or version == "unknown":
        return None
    tag = "v" + words[0]
    try:
        call("GET", API + "/releases/tags/" + tag)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return tag
        raise
    return None  # this version has been released already


def main(folder, sha):
    now = time.gmtime()
    date = time.strftime("%Y-%m-%d", now)
    version = build_version(folder)
    tag = release_tag(version)
    password = (
        "**The default `root` password is `feral`.** Change it with `passwd` "
        "after logging in. SSH stays off until you do."
    )
    if tag:
        info = {
            "tag_name": tag,
            "name": version,
            "body": f"feral OS {version}, built from {sha}.\n\n"
                    f"For {BOARD} only.\n\n{password}",
            "prerelease": False,
        }
    else:
        info = {
            "tag_name": PREFIX + time.strftime("%Y-%m-%d-%H%M", now),
            "name": "Snapshot " + date,
            "body": f"Automatic snapshot of {sha}. Untested.\n\n"
                    f"For {BOARD} only.\n\n{password}",
            "prerelease": True,
        }
    # stays a draft until every file is up
    release = call("POST", API + "/releases", json.dumps(
        dict(info, target_commitish=sha, draft=True)).encode())
    url = f"{API}/releases/{release['id']}"
    upload = release["upload_url"].split("{")[0]
    try:
        image = f"feral-{BOARD}.img.xz"
        # a proper release is named by its version, a snapshot by date and time
        label = tag[1:] if tag else time.strftime("%Y-%m-%d-%H%M", now)
        dated = f"feral-{BOARD}-{label}.img.xz"
        files = [(image, dated), ("SHA256SUMS", "SHA256SUMS")]
        # what the update command on a device downloads; names must not change
        files += [(n, n) for n in sorted(os.listdir(folder))
                  if n.startswith("feral-update")]
        for name, label in files:
            path = os.path.join(folder, name)
            with open(path, "rb") as f:
                data = f.read()
            if name == "SHA256SUMS":
                data = data.replace(image.encode(), dated.encode())
            call("POST", f"{upload}?name={label}", data,
                 "application/octet-stream", len(data))
        # a proper release becomes the latest one
        call("PATCH", url, json.dumps(
            {"draft": False, "make_latest": "false" if info["prerelease"] else "true"}
        ).encode())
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
