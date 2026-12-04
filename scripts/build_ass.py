#!/usr/bin/env python3
"""Generate opus-clips style ASS subtitles from whisper word timestamps.

Usage: build_ass.py WHISPER.json OUT.ass [STYLE]
STYLE: 'opus' (default), 'karaoke', 'minimal'
"""
import json, sys

WHISPER_JSON = sys.argv[1]
OUT_ASS = sys.argv[2]
STYLE = sys.argv[3] if len(sys.argv) > 3 else "opus"

PLAY_W, PLAY_H = 1080, 1920

PRESETS = {
    "opus":     dict(font="Arial Black", size=100, chunk=3, highlight="&H0000FFFF&", outline=8, shadow=3),
    "karaoke":  dict(font="Arial Black", size=110, chunk=4, highlight="&H0000FF00&", outline=6, shadow=2),
    "minimal":  dict(font="Arial",       size=70,  chunk=6, highlight=None,          outline=4, shadow=1),
}
P = PRESETS.get(STYLE, PRESETS["opus"])
WHITE = "&H00FFFFFF&"
OUTLINE = "&H00000000&"

def fmt_time(t):
    h = int(t // 3600); m = int((t % 3600) // 60); s = t - h*3600 - m*60
    return f"{h}:{m:02d}:{s:05.2f}"

data = json.load(open(WHISPER_JSON))
words = []
for seg in data["segments"]:
    for w in seg.get("words", []):
        words.append({"start": w["start"], "end": w["end"], "text": w["word"].strip()})

# Whisper sometimes returns word timestamps that overlap or run backwards
# (word B "starts" before word A). Make starts monotonic and ends never earlier
# than starts. No minimum spacing is imposed here: pushing starts forward would
# accumulate and drift later words out of sync with the audio.
for k, w in enumerate(words):
    if k:
        w["start"] = max(w["start"], words[k-1]["start"])
    w["end"] = max(w["end"], w["start"])

MIN_EVENT = 0.1   # shorter than this reads as a flash, not a highlight
BRIDGE_GAP = 0.3  # keep a chunk on screen through pauses shorter than this

chunks = [words[i:i+P["chunk"]] for i in range(0, len(words), P["chunk"])]

header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {PLAY_W}
PlayResY: {PLAY_H}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{P["font"]},{P["size"]},{WHITE},&H000000FF,{OUTLINE},&H00000000,1,0,0,0,100,100,0,0,1,{P["outline"]},{P["shadow"]},2,60,60,280,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

def spans_for(chunk, next_start):
    """(word_index, start, end) for each highlight event in a chunk.

    Words too short to see are folded into a neighbour instead of flashing, and
    a short pause before the next chunk is bridged so the screen never blinks.
    """
    chunk_end = chunk[-1]["end"]
    if next_start is not None and next_start - chunk_end < BRIDGE_GAP:
        chunk_end = next_start
    spans, carry = [], None
    for i, w in enumerate(chunk):
        s = w["start"] if carry is None else carry
        carry = None
        last = i + 1 == len(chunk)
        e = chunk_end if last else chunk[i+1]["start"]
        if e - s < MIN_EVENT:
            if not last:
                if spans:
                    spans[-1][2] = e   # previous word keeps the highlight a bit longer
                else:
                    carry = s          # first word: hand its time to the next word
                continue
            e = s + MIN_EVENT if next_start is None else min(s + MIN_EVENT, next_start)
            if e - s < MIN_EVENT and spans:  # squeezed by the next chunk
                spans[-1][2] = e
                continue
            if e <= s:
                continue
        spans.append([i, s, e])
    return spans

events = []
for c, chunk in enumerate(chunks):
    next_start = chunks[c+1][0]["start"] if c + 1 < len(chunks) else None
    for i, seg_start, seg_end in spans_for(chunk, next_start):
        if P["highlight"]:
            parts = []
            for j, ww in enumerate(chunk):
                if j == i:
                    parts.append(f"{{\\c{P['highlight']}}}{ww['text']}{{\\c{WHITE}}}")
                else:
                    parts.append(ww["text"])
            line = " ".join(parts)
        else:
            line = " ".join(ww["text"] for ww in chunk)
        events.append(f"Dialogue: 0,{fmt_time(seg_start)},{fmt_time(seg_end)},Default,,0,0,0,,{line}")

with open(OUT_ASS, "w") as f:
    f.write(header + "\n".join(events) + "\n")

print(f"wrote {OUT_ASS}: {len(chunks)} chunks, {len(events)} events", file=sys.stderr)
