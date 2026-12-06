#!/bin/sh
# Add the crowd assets locally without extracting or uploading the entire ZIP.
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
project=${1:-}
if [ -z "$project" ]; then
    for pattern in 'I-See-You-Solo-Grounded*.blend' 'I-See-You-Solo-FBX*.blend'; do
        project=$(find "$root" "$HOME/Downloads" "$HOME/Documents" -type f -name "$pattern" -print 2>/dev/null | head -n 1)
        [ -n "$project" ] && break
    done
    if [ -z "$project" ]; then
        printf '%s\n' 'Solo project not found. Download I-See-You-Solo-FBX.blend to Downloads and rerun.' >&2
        exit 1
    fi
fi
case "$project" in
    */country_song.blend|country_song.blend)
        printf '%s\n' 'country_song.blend is the village project. Use I-See-You-Solo-FBX.blend.' >&2
        exit 1 ;;
    *.blend) ;;
    *) printf '%s\n' 'Choose the .blend project. The MP4 is the viewing copy.' >&2; exit 1 ;;
esac
pack=${2:-"$HOME/Downloads/SummerPack_PROCEDURAL_CROWDS_PRO_VERSION.zip"}
output="$(dirname -- "$project")/I-See-You-Summer-Crowd.blend"
blender=/Applications/Blender.app/Contents/MacOS/Blender
if [ ! -x "$blender" ]; then
    blender=$(command -v blender)
fi
printf 'Using project %s\n' "$project"
"$blender" -b --factory-startup --python-exit-code 1 --python "$root/add_summer_crowd.py" -- \
    --project "$project" --pack "$pack" --output "$output"
open -a Blender "$output"
