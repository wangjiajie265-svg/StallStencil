"""Offline freeze detector. Never embeds decoded frames in the report."""
import argparse
from collections import deque
import json
import math
from pathlib import Path

import av
import numpy as np

ROWS, COLS = 10, 16
HEIGHT, WIDTH = 180, 320


def delta(a, b):
    diff = np.abs(a-b)
    return diff.reshape(ROWS, HEIGHT//ROWS, COLS, WIDTH//COLS).mean((1,3))


def samples(path, fps=12):
    """Preserve presentation timestamps. Limit pixel conversions, not decoding."""
    with av.open(str(path)) as container:
        if not container.streams.video:
            raise ValueError("No video stream")
        stream = container.streams.video[0]
        stream.thread_type = "AUTO"
        t0 = prev = None
        target = 0.
        for frame in container.decode(stream):
            if frame.pts is None or frame.time_base is None:
                raise ValueError("Missing video presentation timestamps")
            pts = float(frame.pts * frame.time_base)
            if t0 is None:
                t0 = pts
            t = pts - t0
            if prev is not None and t <= prev:
                raise ValueError("Non-increasing video presentation timestamps")
            prev = t
            if t + 1.e-7 < target:
                continue
            target = (math.floor(t * fps + 1.e-6) + 1) / fps
            yield t, frame.reformat(width=WIDTH, height=HEIGHT, format="gray").to_ndarray()


def detect(source, minimum=.65, quiet=2.2, coverage=.68, gap=.4):
    """An idle tile is evidence only if it was moving just before the pause."""
    if not (math.isfinite(minimum) and minimum > 0 and 0 < quiet <= 20
            and .5 <= coverage <= 1 and math.isfinite(gap) and gap > 0):
        raise ValueError("Invalid detector parameters")
    history = deque()
    segments, gaps = [], []
    prev = event = None
    last = 0.
    count = 0
    motion = []
    group = 1
    pending = active_sum = 0
    stamp = 0.

    def finish(end, mask=None):
        if event is None or end-event["start"] + 1e-8 < minimum:
            return
        total = event["count"]
        frozen = event["still"] >= .85*total
        eligible = event["eligible"]
        supported = frozen & eligible
        ratio = supported.sum()/eligible.sum()
        if ratio < coverage:
            return
        resumed = None if mask is None else float((supported & mask).sum()/supported.sum())
        # 0 = low prior motion, 1 = held, 2 = changing, 3 = new motion
        cells = np.where(eligible, np.where(frozen, 1, 2), np.where(frozen, 0, 3))
        traces = [np.round(values, 2).ravel().tolist() for values in event["trace"]]
        segments.append(dict(start=round(event["start"], 5), end=round(end, 5),
                             duration=round(end-event["start"], 5), samples=total,
                             support=float(ratio), prior_active=int(eligible.sum()),
                             moving_tiles=int((~frozen).sum()), resume_fraction=resumed,
                             tiles=cells.tolist(), trace_before=event["before"], trace=traces))

    for t, frame in source:
        if not math.isfinite(t) or t < 0 or (prev is not None and t <= last):
            raise ValueError("Time must increase strictly from a nonnegative start")
        frame = np.asarray(frame, dtype=np.float32)
        if frame.shape != (HEIGHT, WIDTH):
            raise ValueError("Expected 320 x 180 grayscale samples")
        count += 1
        if prev is not None and t-last > gap:
            finish(last)
            gaps.append(dict(start=round(last, 5), end=round(t, 5), duration=round(t-last, 5)))
            history.clear()
            prev = event = None
        if prev is not None:
            step = delta(frame, prev)
            # Bound timeline storage even for multi-hour recordings. Every bin
            # holds the mean number of changing cells, not a source image.
            pending += 1
            active_sum += int(np.count_nonzero(step > quiet))
            stamp = t
            if pending == group:
                motion.append((stamp, active_sum/group))
                pending = active_sum = 0
                if len(motion) == 4096:
                    motion = [(b[0], (a[1]+b[1])/2) for a,b in zip(motion[::2], motion[1::2])]
                    group *= 2
            while history and last-history[0][0] > .75:
                history.popleft()
            if event is None and len(history) >= 3 and (step <= quiet).mean() >= .54:
                local = np.median([x[1] for x in history], axis=0)
                # Slow real footage can have little motion outside one subject.
                # Require a relative drop in each tile as well as an absolute cap.
                eligible = local >= quiet * .45
                cutoff = np.minimum(quiet, .25 * local)
                if (eligible.mean() >= .15 and
                        (step[eligible] <= cutoff[eligible]).mean() >= coverage):
                    before = [x[1] for x in history][-4:]
                    event = dict(start=last, ref=prev, eligible=eligible, before=len(before), trace=before,
                                 still=np.zeros((ROWS, COLS), dtype=np.int64), count=0,
                                 cutoff=np.where(eligible, cutoff, quiet))
            if event is not None:
                # A fixed reference rejects slow movement that a frame-to-frame
                # threshold alone would accumulate as a spurious long freeze.
                cap = event["cutoff"]
                same = (step <= cap) & (delta(frame, event["ref"]) <= 1.65*cap)
                if same[event["eligible"]].mean() >= coverage and same.mean() >= .54:
                    if event["count"] < 8:
                        event["trace"].append(step)
                    event["still"] += same
                    event["count"] += 1
                else:
                    finish(t, step > 2*cap)
                    event = None
                    history.clear()
            if event is None:
                history.append((t, step))
        last, prev = t, frame
    if not count:
        raise ValueError("No video samples")
    if event is not None:
        finish(last)
    if pending:
        motion.append((stamp, active_sum/pending))
    return dict(last_sample_s=round(last,5), samples=count, events=segments, gaps=gaps,
                motion=[[round(t,5), round(value,2)] for t,value in motion], bin_size=group,
                settings=dict(minimum=minimum, quiet=quiet, coverage=coverage, gap=gap))


def save(result, out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    data = json.dumps(result, allow_nan=False, ensure_ascii=True)
    (out/"events.json").write_text(data+"\n", encoding="utf8")
    template = Path(__file__).with_name("report.html").read_text(encoding="utf8")
    (out/"index.html").write_text(template.replace("__RESULT__", data.replace("<", "\\u003c")),
                                  encoding="utf8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path)
    parser.add_argument("--out", type=Path, default=Path("report"))
    parser.add_argument("--min-seconds", type=float, default=.65)
    parser.add_argument("--quiet", type=float, default=2.2)
    parser.add_argument("--coverage", type=float, default=.68)
    parser.add_argument("--gap", type=float, default=.4)
    parser.add_argument("--open", action="store_true")
    args = parser.parse_args()
    try:
        result = detect(samples(args.video), args.min_seconds, args.quiet, args.coverage, args.gap)
        save(result, args.out)
    except (ValueError, OSError, av.error.FFmpegError) as exc:
        parser.error(str(exc))
    print(f'{len(result["events"])} holds, {len(result["gaps"])} sample gaps')
    for e in result["events"]:
        print(f'{e["start"]:.3f} - {e["end"]:.3f} s / {e["support"]:.1%} held')
    url = (args.out / "index.html").resolve().as_uri()
    print(url)
    if args.open:
        import webbrowser
        webbrowser.open(url)
