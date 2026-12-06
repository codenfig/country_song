#!/bin/sh
# Add the crowd assets locally without extracting or uploading the entire ZIP.
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
project=${1:-}
if [ -z "$project" ]; then
    project=$(osascript -e 'POSIX path of (choose file with prompt "Choose your I-See-You-Solo-FBX.blend project")')
fi
case "$project" in
    *.blend) ;;
    *) printf '%s\n' 'Choose the .blend project. The MP4 is the viewing copy.' >&2; exit 1 ;;
esac
pack=${2:-"$HOME/Downloads/SummerPack_PROCEDURAL_CROWDS_PRO_VERSION.zip"}
output="$(dirname -- "$project")/I-See-You-Summer-Crowd.blend"
blender=/Applications/Blender.app/Contents/MacOS/Blender
if [ ! -x "$blender" ]; then
    blender=$(command -v blender)
fi
"$blender" -b --python-exit-code 1 --python "$root/add_summer_crowd.py" -- \
    --project "$project" --pack "$pack" --output "$output"
open -a Blender "$output"
