#!/usr/bin/env python3
"""Publish a build to GitHub and keep only the newest KEEP snapshots.

Normally a build becomes a snapshot (a pre-release). If the build's version
(the VERSION file in the OS repo) is new, it becomes a proper release instead,
tagged v<number>. A version containing "pre release" is never a release.

usage: publish.py BUILD_DIR COMMIT_SHA   (needs GITHUB_TOKEN)
"""
import hashlib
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
BOARDS = os.environ.get("BOARDS", "uconsole-a06").split()
# also upload the loose update files, for devices whose update predates the .tar.
# Set to False once every device has updated to a build that reads the .tar.
LEGACY = False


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
        with open(os.path.join(folder, f"feral-update-{BOARDS[0]}.txt")) as f:
            for line in f:
                if line.startswith("version="):
                    return line[len("version="):].strip()
    except OSError:
        pass
    return ""


def update_info(folder, board):
    """An update's description, hidden in the release notes for update to read."""
    with open(os.path.join(folder, f"feral-update-{board}.txt")) as f:
        return f"<!-- feral-update-{board}\n{f.read().strip()}\n-->"


def sha256(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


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
    # proper releases are named by version, snapshots by date and time
    label = tag[1:] if tag else time.strftime("%Y-%m-%d-%H%M", now)
    # (path, name on the release). A missing one stops the publish, so binaries
    # never go out without their source.
    files, cards = [], []
    for board in BOARDS:
        card = f"feral-{board}-{label}-sdcard.img.xz"
        update = f"feral-update-{board}.tar"
        cards.append(card)
        files += [(os.path.join(folder, f"feral-{board}.img.xz"), card),
                  (os.path.join(folder, update), update)]
    files.append((os.path.join(folder, "feral-source-and-licences.zip"),
                  f"feral-{label}-source-and-licences.zip"))
    hashes = "\n".join(f"{sha256(path)}  {name}" for path, name in files)
    if LEGACY:
        files += [(os.path.join(folder, n), n) for board in BOARDS
                  for n in (f"feral-update-{board}.{e}" for e in ("img.xz", "txt", "ppm.gz"))]
    names = " or ".join(f"`{c}`" for c in cards)
    notes = "\n\n".join(update_info(folder, board) for board in BOARDS)
    guide = (
        f"**New install? Download only the file for your board: {names}.** "
        "The update files are for updating, and the source zip is the source code "
        "and licences of the software in the images.\n\n"
        f"SHA-256:\n```\n{hashes}\n```\n\n{notes}"
    )
    if tag:
        info = {
            "tag_name": tag,
            "name": version,
            "body": f"feral OS {version}, built from {sha}.\n\n"
                    f"For {", ".join(BOARDS)}.\n\n{guide}\n\n{password}",
            "prerelease": False,
        }
    else:
        info = {
            "tag_name": PREFIX + time.strftime("%Y-%m-%d-%H%M", now),
            "name": "Snapshot " + date,
            "body": f"Automatic snapshot of {sha}. Untested.\n\n"
                    f"For {", ".join(BOARDS)}.\n\n{guide}\n\n{password}",
            "prerelease": True,
        }
    # stays a draft until every file is up
    release = call("POST", API + "/releases", json.dumps(
        dict(info, target_commitish=sha, draft=True)).encode())
    url = f"{API}/releases/{release['id']}"
    upload = release["upload_url"].split("{")[0]
    try:
        for path, name in files:
            with open(path, "rb") as f:
                call("POST", f"{upload}?name={name}", f,
                     "application/octet-stream", os.path.getsize(path))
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
