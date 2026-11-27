#!/usr/bin/env python3
"""Convert G-tracker .SNG songs (see SNG.HPP) to Standard MIDI Files.

Usage:
    python3 sng2mid.py SNG1.SNG [SNG2.SNG ...]        # writes SNG1.mid, ...
    python3 sng2mid.py *.SNG -o out_dir

Interpretation of the format (from SNG.HPP plus inspection of the files):
  * Header: 112 bytes, little-endian.  magic "GTRK", length (ticks/rows),
    tracks, perc, use_gm, num_inst, speed, 24 reserved longs.
  * Then `length` rows of 11 voices, 8 bytes each: note, octave, instr, vol, fx.
  * note == 0 and octave == 0 -> empty cell (previous note keeps sounding).
  * A note sounds until the next note on the same track (or song end).
  * instr 0..127  -> General MIDI program number.
  * instr 128..   -> GM percussion; key = 35 + (instr - 128), played on ch 10.
  * vol / fx are unused in every file, so a fixed velocity is used.
  * speed = number of 18.2 Hz timer ticks between rows; a row is assumed to
    last (speed + 1) timer ticks, since speed 0 occurs in the files.
"""

import argparse
import os
import struct
import sys

SONG_MAGIC = 0x4B525447
HEADER_FMT = "<IIBBBBI24I"
HEADER_SIZE = struct.calcsize(HEADER_FMT)  # 112
MAX_TRACKS = 11
VOICE_FMT = "<BBBBI"
VOICE_SIZE = struct.calcsize(VOICE_FMT)  # 8
TICK_SIZE = VOICE_SIZE * MAX_TRACKS  # 88

PIT_HZ = 1193182 / 65536  # ~18.2065 Hz
PPQ = 480
PERC_BASE_INSTR = 128
PERC_BASE_KEY = 35
DRUM_CHANNEL = 9


def read_sng(path):
    data = open(path, "rb").read()
    if len(data) < HEADER_SIZE:
        raise ValueError("file too short")
    hdr = struct.unpack_from(HEADER_FMT, data, 0)
    magic, length, tracks, perc, use_gm, num_inst, speed = hdr[:7]
    if magic != SONG_MAGIC:
        raise ValueError("bad magic 0x%08X" % magic)
    avail = (len(data) - HEADER_SIZE) // TICK_SIZE
    if avail < length:
        print("warning: %s: header says %d ticks, file has %d"
              % (path, length, avail), file=sys.stderr)
        length = avail
    rows = []
    for t in range(length):
        base = HEADER_SIZE + t * TICK_SIZE
        rows.append([struct.unpack_from(VOICE_FMT, data, base + v * VOICE_SIZE)
                     for v in range(MAX_TRACKS)])
    return {"length": length, "tracks": tracks, "perc": perc,
            "speed": speed, "rows": rows}


def vlq(n):
    out = [n & 0x7F]
    n >>= 7
    while n:
        out.append(0x80 | (n & 0x7F))
        n >>= 7
    return bytes(reversed(out))


def track_chunk(events):
    """events: list of (abs_tick, order, bytes). Returns an MTrk chunk."""
    events.sort(key=lambda e: (e[0], e[1]))
    body = bytearray()
    last = 0
    for tick, _, msg in events:
        body += vlq(tick - last) + msg
        last = tick
    body += vlq(0) + b"\xFF\x2F\x00"
    return b"MTrk" + struct.pack(">I", len(body)) + bytes(body)


def meta_text(kind, text):
    raw = text.encode("latin-1", "replace")
    return bytes([0xFF, kind]) + vlq(len(raw)) + raw


def convert(song, name, rows_per_beat=4, speed_override=None, transpose=0,
            velocity=100):
    speed = song["speed"] if speed_override is None else speed_override
    row_seconds = (speed + 1) / PIT_HZ
    tpr = PPQ // rows_per_beat  # MIDI ticks per row
    usec_per_beat = int(round(row_seconds * rows_per_beat * 1_000_000))
    end_tick = song["length"] * tpr

    chunks = []
    conductor = [
        (0, 0, meta_text(0x03, name)),
        (0, 1, b"\xFF\x51\x03" + usec_per_beat.to_bytes(3, "big")),
        (0, 2, b"\xFF\x58\x04\x04\x02\x18\x08"),
    ]
    chunks.append(track_chunk(conductor))

    # Melodic MIDI channels for the 11 tracker tracks, skipping drum channel.
    melodic_channels = [c for c in range(16) if c != DRUM_CHANNEL]

    for v in range(MAX_TRACKS):
        ch = melodic_channels[v]
        events = [(0, 0, meta_text(0x03, "Track %d" % (v + 1)))]
        current_prog = None
        playing = None  # (channel, key)
        used = False

        def note_off(tick):
            nonlocal playing
            if playing:
                c, k = playing
                events.append((tick, 0, bytes([0x80 | c, k, 0])))
                playing = None

        for t, row in enumerate(song["rows"]):
            note, octave, instr, vol, fx = row[v]
            if note == 0 and octave == 0:
                continue
            tick = t * tpr
            note_off(tick)
            used = True
            if instr >= PERC_BASE_INSTR:
                key = PERC_BASE_KEY + instr - PERC_BASE_INSTR
                if key > 127:
                    continue
                events.append((tick, 2, bytes([0x90 | DRUM_CHANNEL, key, velocity])))
                # Drums: one row long so repeated hits re-trigger cleanly.
                events.append((tick + tpr, 0, bytes([0x80 | DRUM_CHANNEL, key, 0])))
            else:
                if instr != current_prog:
                    events.append((tick, 1, bytes([0xC0 | ch, instr])))
                    current_prog = instr
                key = 12 * (octave + 1) + note + transpose
                if not 0 <= key <= 127:
                    continue
                events.append((tick, 2, bytes([0x90 | ch, key, velocity])))
                playing = (ch, key)
        note_off(end_tick)
        if used:
            chunks.append(track_chunk(events))

    header = b"MThd" + struct.pack(">IHHH", 6, 1, len(chunks), PPQ)
    return header + b"".join(chunks), row_seconds


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="+", help=".SNG files to convert")
    ap.add_argument("-o", "--outdir", help="output directory (default: next to input)")
    ap.add_argument("--rows-per-beat", type=int, default=4,
                    help="tracker rows per quarter note (default 4); affects only notation/BPM display")
    ap.add_argument("--speed", type=int, help="override the header speed value")
    ap.add_argument("--transpose", type=int, default=0, help="semitones to transpose melodic notes")
    ap.add_argument("--velocity", type=int, default=100, help="note velocity (default 100)")
    args = ap.parse_args()

    if args.outdir:
        os.makedirs(args.outdir, exist_ok=True)
    status = 0
    for path in args.files:
        try:
            song = read_sng(path)
        except (OSError, ValueError) as e:
            print("%s: %s" % (path, e), file=sys.stderr)
            status = 1
            continue
        base = os.path.splitext(os.path.basename(path))[0]
        midi, row_s = convert(song, base, args.rows_per_beat, args.speed,
                              args.transpose, args.velocity)
        out = os.path.join(args.outdir or os.path.dirname(path) or ".", base + ".mid")
        with open(out, "wb") as f:
            f.write(midi)
        bpm = 60 / (row_s * args.rows_per_beat)
        print("%s -> %s  (%d rows, speed %d, %.0f BPM, %.1f s)"
              % (path, out, song["length"], song["speed"], bpm, song["length"] * row_s))
    return status


if __name__ == "__main__":
    sys.exit(main())
