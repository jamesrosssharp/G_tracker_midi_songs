#!/usr/bin/env bash
# Convert G-tracker .SNG songs to MIDI, render them through an emulated
# AdLib/OPL FM chip (libADLMIDI), and encode peak-normalized MP3s.
#
# Usage: ./render_all.sh [bank] [emulator] [files...]
#   bank      libADLMIDI FM bank number (default 0 = AIL "Fat Man" 2-op GM set)
#   emulator  libADLMIDI emulator id   (default 0 = Nuked OPL3)
#   files     .SNG files (default: all *.SNG in this folder)
#
# Outputs: SNGx.mid, wav/SNGx.wav, mp3_normalized/SNGx.mp3
# Existing output files are left untouched (never overwritten).
#
# Rebuild the renderer if the binary won't run:
#   gcc -O2 -c renderer/adlrender.c -Irenderer/lib -o renderer/adlrender.o &&
#   g++ renderer/adlrender.o renderer/lib/libADLMIDI.a -lm -lpthread -o renderer/adlrender
set -euo pipefail
cd "$(dirname "$0")"

bank=${1:-0}
emu=${2:-0}
shift $(( $# > 2 ? 2 : $# ))
files=("$@")
[ ${#files[@]} -eq 0 ] && files=(*.SNG)

mkdir -p wav mp3_normalized
for sng in "${files[@]}"; do
    b=$(basename "${sng%.*}")
    [ -e "$b.mid" ] || python3 sng2mid.py "$sng"
    w="wav/$b.wav"
    mp3="mp3_normalized/$b.mp3"
    if [ -e "$w" ] || [ -e "$mp3" ]; then
        echo "$b: output exists, skipping (move it aside to re-render)"
        continue
    fi
    renderer/adlrender "$b.mid" "$bank" "$emu" |
        ffmpeg -hide_banner -loglevel error -n -f s16le -ar 44100 -ac 2 -i - "$w"
    pk=$(ffmpeg -hide_banner -i "$w" -af volumedetect -f null - 2>&1 |
         sed -n 's/.*max_volume: \(-*[0-9.]*\) dB/\1/p')
    gain=$(python3 -c "print(round(-1-($pk),1))")
    ffmpeg -hide_banner -loglevel error -n -i "$w" -af "volume=${gain}dB" \
        -c:a libmp3lame -q:a 2 -metadata title="$b" "$mp3"
    echo "$b: peak ${pk} dB, gain +${gain} dB -> $mp3"
done
