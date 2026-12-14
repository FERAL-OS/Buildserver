# feral OS build server 🐾

Builds [feral OS](https://github.com/FERAL-OS/FERAL-OS) for the uConsole A-06 on my own server and publishes snapshot images. It runs as a single Docker Compose service.

## When it builds

* After `main` of the OS repo has had no new commits for 6 hours.
* Straight away when the `rebuild` file in this repo changes.

### Forcing a build

Change the date line in [`rebuild`](rebuild) to anything new and commit it to `main`. The GitHub website works fine for this. The server notices within a minute.

## What you get

Each build gets its own folder under `Releases`, named by date, time (UTC) and commit:

| File | What it is |
| --- | --- |
| `feral-BOARD.img.xz` | the SD card image |
| `feral-update-BOARD.tar` | what `update` on that board downloads |
| `feral-source-and-licences.zip` | one zip for all boards: source code and licences of what is in the images (`make legal-info`) |
| `SHA256SUMS` | the image checksum |
| `build-BOARD.log` | everything that board's build printed |

If there is a GitHub token, the image is also published as a pre-release on the OS repo, tagged `snapshot-YYYY-MM-DD-HHMM`.

### Releases

Normally a build is published as a snapshot. When the `VERSION` file in the OS repo changes to a version that has no release yet, that build is published as a proper release instead: tagged `v<number>` (for `0.1.1.1 Ferax`, `v0.1.1.1`), named from the file, and not marked pre-release, so `update` on a device picks it up. A version containing "Pre release" never becomes a release. The image of a proper release is named by its version, like `feral-uconsole-a06-0.1.1.1-sdcard.img.xz`, and a snapshot's by its date and time (UTC). Test with `update --snapshot` before changing `VERSION`. It publishes whatever `main` is when the build starts.

**Snapshots are untested.** The default `root` password is `feral`, and SSH stays off until you change it.

The last 5 build folders and the last 5 snapshot releases are kept. Older snapshot releases and their tags are **deleted**. Releases whose tags don't start with `snapshot-` are left alone, so proper releases are never deleted.

## Setup (TrueNAS SCALE)

1. Create the folder `/mnt/pool/Apps/FERAL-Builder/Releases`.
2. Create `/mnt/pool/Apps/FERAL-Builder/feral-builder.env` containing `GITHUB_TOKEN=...`. Use a fine-grained token with **Contents: read and write** on the OS repo only. Never commit it.
3. Go to Apps, Discover, Install via YAML, and paste in [`compose.yaml`](compose.yaml).

Change the paths in `compose.yaml` to suit your server. If you don't want to publish releases, leave the env file empty.

## Settings

Set these in `compose.yaml`:

| Setting | Value | Meaning |
| --- | --- | --- |
| `QUIET` | `21600` | seconds `main` must be quiet before a build |
| `POLL` | `60` | seconds between checks of GitHub |
| `BOARDS` | `uconsole-a06` if unset | which boards to build, separated by spaces |
| `KEEP` | `5` if unset | how many builds and snapshots to keep |
| `cpus` | `8` | how much of the server a build may use |

## How it works

Every build starts with an empty output directory, so nothing is left over from last time. Downloaded sources and [ccache](https://ccache.dev) results are kept in the `work` volume, so later builds are faster than the first.

The app log shows each build step as it happens. The full output is in `build-BOARD.log`.

The token is removed from the environment while compiling.

## Updating the builder

The scripts are read from this repo when the app starts. After changing `watch.sh` or `publish.py`, stop and start the app. Don't do it in the middle of a build. Changes to `compose.yaml` need pasting into the app's YAML.

## If a build fails

The app log shows the last 30 lines of the failed board's log. That commit is not retried by itself: push a fix to the OS repo, or force a build.

## Licence

[GPL-3.0](LICENSE)
