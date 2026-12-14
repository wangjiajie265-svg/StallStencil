"""Numerical replay on real, decoded frames. Only interval statistics are written."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

from stallstencil import detect, samples


def inject(frames, windows):
    ref = None
    for i,(t,frame) in enumerate(frames):
        if any(a <= t < b for a,b in windows):
            if ref is None:
                ref = frame
            data = ref.copy()
        else:
            data, ref = frame.copy(), None
        # Keep a high-motion strip alive in the upper 10% throughout playback.
        # The lower 90% remains real decoded luma, with or without sample holds.
        x = np.arange(frame.shape[1])
        data[:18] = 45 + ((x[None,:]+7*i) % 37 < 15)*151
        yield t,data


def main():
    p = argparse.ArgumentParser()
    p.add_argument("video", type=Path)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    fingerprint = sha256(args.video.read_bytes()).hexdigest()
    if fingerprint not in {
        "5284b829ee6d1f52eefece0582a3068c0fb2b3f78c0e05590fd1d4983596a091",
        "66789a9e73438935e9bedfee3cc3b0f521e0fd4b475a150b3d6141377d338a71"
    }:
        p.error("Use the original waterfall or Madeira clip listed in the README")
    frames = list(samples(args.video))
    truth = [(2.,3.25), (6.,7.5), (10.,11.), (15.,16.25), (19.,20.5), (22.,23.25)]
    result = dict(input_sha256=fingerprint, injected=truth)
    for label, source in [("clean",frames), ("overlay",inject(frames,[])),
                          ("overlay_holds",inject(frames,truth))]:
        events = detect(iter(source))["events"]
        result[label] = [[e["start"],e["end"]] for e in events]
    print(result)
    args.out.write_text(json.dumps(result,indent=2)+"\n", encoding="utf8")


if __name__ == "__main__":
    main()
