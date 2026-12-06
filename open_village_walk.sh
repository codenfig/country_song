#!/bin/sh
# Reassemble the exact village-walk MP4 from the two Git transport parts.
set -eu

root=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
name=I-See-You-Village-Walk.mp4
output="$root/$name"
expected=7ce93c02e03a30fb0a021058375bf06502f9760d32fa6ecda8bb312b90fcc4e7

checksum() {
    if command -v shasum >/dev/null 2>&1; then
        shasum -a 256 "$1" | cut -d ' ' -f 1
    else
        sha256sum "$1" | cut -d ' ' -f 1
    fi
}

if [ -e "$output" ]; then
    if [ "$(checksum "$output")" != "$expected" ]; then
        printf '%s\n' "Rename the existing $name and rerun this script." >&2
        exit 1
    fi
else
    temp=$(mktemp "$output.XXXXXX")
    trap 'rm -f "$temp"' EXIT HUP INT TERM
    cat "$root/video/$name.part0" "$root/video/$name.part1" > "$temp"
    if [ "$(checksum "$temp")" != "$expected" ]; then
        printf '%s\n' "The video checksum did not match. Run git pull and try again." >&2
        exit 1
    fi
    mv "$temp" "$output"
fi

if [ "$(uname -s)" = Darwin ]; then
    open -a "QuickTime Player" "$output"
else
    printf '%s\n' "$output"
fi
