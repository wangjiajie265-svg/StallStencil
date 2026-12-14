"""Generate a reproducible, compressed overlay challenge and score event IoU."""
import argparse
import json
from pathlib import Path
import re
import subprocess

import av
import imageio_ffmpeg
import numpy as np

from stallstencil import detect, samples, save

FPS = 24
TRUTH = [(2, 3.5), (5, 6.25), (8, 9.75), (12, 13.125), (15, 16.5), (18, 19.25)]
LABELS = ["clean", "top ticker", "right panel", "bottom strip", "two overlays", "center panel"]


def make(path, crf=22, seed=2026, control=False, low_contrast=False):
    rng = np.random.default_rng(seed)
    texture = rng.integers(24, 229, size=(90, 160), dtype=np.uint8).repeat(4,0).repeat(4,1)
    if low_contrast:
        texture = 20 + texture // 10
    with av.open(str(path), "w") as c:
        s = c.add_stream("libx264", rate=FPS)
        codec = s.codec_context
        codec.width, codec.height, codec.pix_fmt = 640, 360, "yuv420p"
        codec.options = {"crf": str(crf), "preset": "veryfast", "threads":"4"}
        for i in range(21*FPS):
            event = next((k for k,(a,b) in enumerate(TRUTH) if a <= i/FPS < b), None)
            j = i if event is None or control else int(TRUTH[event][0]*FPS)
            data = np.roll(texture, (j, 3*j), axis=(0,1))
            style = sum(i/FPS >= boundary for boundary in (4,7,11,14,17))
            overlay = np.roll(texture, -7*i, axis=1)
            if style in (1,4):
                data[8:44] = overlay[8:44]
            if style == 2:
                data[:,520:] = overlay[:,520:]
            if style == 3:
                data[285:350] = overlay[285:350]
            if style == 4:
                data[255:307,150:480] = overlay[255:307,150:480]
            if style == 5:
                data[115:238,210:430] = overlay[115:238,210:430]
            frame = av.VideoFrame.from_ndarray(data, format="gray")
            for packet in s.encode(frame):
                c.mux(packet)
        for packet in s.encode():
            c.mux(packet)


def ffmpeg(path, threshold):
    run = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-nostats",
                          "-i", str(path), "-vf", f"freezedetect=n={threshold}dB:d=0.65",
                          "-an", "-f", "null", "-"], capture_output=True, check=True)
    found = re.findall(r"freeze_(start|end): ([\d.]+)", run.stderr.decode(errors="replace"))
    spans = []
    for kind, value in found:
        if kind == "start":
            spans.append([float(value),21.])
        elif spans:
            spans[-1][1] = float(value)
    return spans


def score(predicted, truth):
    matched = set()
    for a,b in predicted:
        for j,(c,d) in enumerate(truth):
            overlap = max(0, min(b,d) - max(a,c))
            if j not in matched and overlap/(max(b,d)-min(a,c)) >= .5:
                matched.add(j)
                break
    return {"hits":len(matched), "extra":len(predicted)-len(matched),
            "misses":len(truth)-len(matched), "events":predicted}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, default=Path("report"))
    args = p.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    results = dict(ffmpeg=imageio_ffmpeg.get_ffmpeg_version(), av=av.__version__,
                   truth=TRUTH, overlays=LABELS, runs={})
    for key, crf, seed, control in [("crf22",22,2026,False), ("crf32",32,7,False),
                                    ("control",22,2026,True), ("dim",22,7,True)]:
        path = args.out / (key + ".mp4")
        make(path, crf, seed, control, key=="dim")
        truth = [] if control else TRUTH
        data = detect(samples(path))
        if key == "crf22":
            save(data, args.out)
        scores = {"stallstencil":score([(e["start"],e["end"]) for e in data["events"]],truth)}
        for threshold in (-60,-40,-30,-20):
            scores[f"ffmpeg_{threshold}"] = score(ffmpeg(path,threshold),truth)
        print(key, {k:(v["hits"],v["extra"]) for k,v in scores.items()})
        results["runs"][key] = scores
    (args.out/"benchmark.json").write_text(json.dumps(results, indent=2)+"\n", encoding="utf8")


if __name__ == "__main__":
    main()
