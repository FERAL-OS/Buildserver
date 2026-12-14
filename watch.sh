#!/bin/sh
# Build feral OS once main has had no new commits for QUIET seconds,
# or straight away when the rebuild file in this repo changes.
REPO=${REPO:-https://github.com/FERAL-OS/FERAL-OS.git}
SELF_REPO=${SELF_REPO:-https://github.com/FERAL-OS/buildserver.git}
HERE=$(dirname "$0")
BR_REPO=${BR_REPO:-https://github.com/buildroot/buildroot.git}
BR_TAG=${BR_TAG:-2026.11}
# which boards to build, separated by spaces; all of them go in one release
export BOARDS="${BOARDS:-uconsole-a06}"
QUIET=${QUIET:-21600}
POLL=${POLL:-600}
KEEP=${KEEP:-5}
WORK=${WORK:-/work}
OUT=${OUT:-/out}

[ -d "$WORK/feral/.git" ] || git clone "$REPO" "$WORK/feral" || exit 1
[ -d "$WORK/builder/.git" ] || git clone "$SELF_REPO" "$WORK/builder" || exit 1
[ -d "$WORK/buildroot/.git" ] ||
    git clone --depth 1 -b "$BR_TAG" "$BR_REPO" "$WORK/buildroot" || exit 1

build_board() {
    board=$1
    config=feral_$(echo "$board" | tr - _)_defconfig
    log=$dir/build-$board.log
    echo "$(date -u +%H:%M) building $board"
    rm -rf "${WORK:?}/output" || return 1
    (
        unset GITHUB_TOKEN
        make -C "$WORK/buildroot" O="$WORK/output" BR2_DL_DIR="$WORK/dl" \
            BR2_EXTERNAL="$WORK/feral" "$config" &&
        # keep compiled objects (in $HOME) so later builds are faster
        echo BR2_CCACHE=y >> "$WORK/output/.config" &&
        make -C "$WORK/output" olddefconfig &&
        make -C "$WORK/output" BR2_DL_DIR="$WORK/dl" &&
        # the sources and licences that go out with the binaries
        make -C "$WORK/output" BR2_DL_DIR="$WORK/dl" legal-info
    ) > "$log" 2>&1 &
    pid=$!
    # show each build step in the app log as it happens
    tail -n +1 -f --pid="$pid" "$log" | grep --line-buffered '>>>'
    wait "$pid" || { echo "last lines of $log:"; tail -n 30 "$log"; return 1; }
    echo "$(date -u +%H:%M) compressing the image"
    xz -T0 -c "$WORK/output/images/sdcard.img" > "$dir/feral-$board.img.xz" &&
    # whatever update files this commit makes
    for f in "$WORK/output/images"/feral-update*; do
        [ ! -f "$f" ] || cp "$f" "$dir/" || return 1
    done &&
    python3 "$HERE/sourcezip.py" "$dir/feral-source-and-licences.zip" \
        "$board" "$WORK/output/legal-info" &&
    (cd "$dir" && sha256sum "feral-$board.img.xz" >> SHA256SUMS)
}

# every board or none: a release never goes out with one missing
build() {
    dir="$OUT/$(date -u +%Y%m%d-%H%M)-$(echo "$1" | cut -c1-7)"
    mkdir -p "$dir" || return 1
    start=$(date +%s)
    echo "$(date -u +%H:%M) building $1"
    git -C "$WORK/feral" checkout -qf "$1" || return 1
    for b in $BOARDS; do
        build_board "$b" || return 1
    done
}

while :; do
    if git -C "$WORK/feral" fetch -q origin main; then
        head=$(git -C "$WORK/feral" rev-parse FETCH_HEAD)
        now=$(date +%s)
        # restart the clock every time main moves
        if [ "$head" != "$(cat "$WORK/seen" 2>/dev/null)" ]; then
            echo "$head" > "$WORK/seen"
            echo "$now" > "$WORK/since"
            if [ "$head" != "$(cat "$WORK/built" 2>/dev/null)" ]; then
                echo "new commit $(echo "$head" | cut -c1-7), building after ${QUIET}s of quiet"
            fi
        fi
        # if GitHub cannot be reached, carry on with the last value
        git -C "$WORK/builder" fetch -q origin main
        asked=$(git -C "$WORK/builder" show origin/main:rebuild 2>/dev/null)
        [ -f "$WORK/asked" ] || echo "$asked" > "$WORK/asked"
        if [ "$asked" != "$(cat "$WORK/asked")" ] ||
            { [ "$head" != "$(cat "$WORK/built" 2>/dev/null)" ] &&
              [ $((now - $(cat "$WORK/since"))) -ge "$QUIET" ]; }; then
            echo "$asked" > "$WORK/asked"
            if build "$head"; then
                echo "done in $((($(date +%s) - start) / 60)) minutes"
                if [ -n "$GITHUB_TOKEN" ]; then
                    python3 "$HERE/publish.py" "$dir" "$head" ||
                        echo "publish FAILED"
                fi
            else
                echo "FAILED"
            fi
            # a failed commit is not retried until main moves again
            echo "$head" > "$WORK/built"
            ls -1d "$OUT"/2* | head -n -"$KEEP" | xargs -r rm -rf
        fi
    fi
    [ -n "$ONCE" ] && break
    sleep "$POLL"
done
