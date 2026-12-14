#!/usr/bin/env python3
"""Add one board's legal-info to the release's single source zip.

A file that is the same for several boards is stored once. If a board has a
different file under the same name, its copy goes in boards/<board>/.

usage: sourcezip.py ZIP BOARD LEGAL_INFO_DIR
"""
import hashlib
import os
import sys
import zipfile

# what ends up on a device; the host-* folders (build tools) are left out
WANTED = ("README", "buildroot.config", "manifest.csv", "licenses", "sources")


def digest(f):
    return hashlib.file_digest(f, "sha256").hexdigest()


def main(target, board, folder):
    with zipfile.ZipFile(target, "a") as z:
        have = {}
        for info in z.infolist():
            with z.open(info) as f:
                have[info.filename] = digest(f)
        for top in WANTED:
            start = os.path.join(folder, top)
            paths = [start] if os.path.isfile(start) else sorted(
                os.path.join(d, n) for d, _, names in os.walk(start) for n in names)
            if not paths:
                sys.exit(f"legal-info has no {top}")
            for path in paths:
                name = os.path.relpath(path, folder)
                with open(path, "rb") as f:
                    new = digest(f)
                if have.get(name) == new:
                    continue
                if name in have:
                    name = f"boards/{board}/{name}"
                z.write(path, name)
                have[name] = new


if __name__ == "__main__":
    main(*sys.argv[1:])
