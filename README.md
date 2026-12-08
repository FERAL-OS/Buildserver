# feral OS build server 🐾

Builds [feral OS](https://github.com/FERAL-OS/FERAL-OS) on my own server and publishes snapshot images.

## When it builds

* After `main` of the OS repo has had no new commits for 6 hours.
* Straight away when the `rebuild` file here changes.

It keeps the last 5 images, and the last 5 snapshot pre-releases on the OS repo. Older snapshot releases and their tags are deleted.

## Setup (TrueNAS)

1. Create `/mnt/pool/Apps/FERAL-Builder/Releases`.
2. Create `/mnt/pool/Apps/FERAL-Builder/feral-builder.env` containing `GITHUB_TOKEN=...`, a fine-grained token with Contents read and write on the OS repo. Never commit it.
3. Apps, Discover, Install via YAML, then paste `compose.yaml`.

Change the paths in `compose.yaml` to suit your server. Restart the app to pick up changes to the scripts.

## Licence

[GPL-3.0](LICENSE)
