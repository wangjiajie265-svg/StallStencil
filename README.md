# StallStencil

**Find the video that stopped behind a moving overlay.** A local screen-recording analyzer with an interactive timeline, 160-tile evidence maps and a separate list of timestamp gaps. Reports contain no source frames, file names or audio.

看直播时，主画面停住了，角标和弹幕却还在动。将录屏交给 StallStencil，点击疑似停滞片段，查看哪些区域从运动变为静止，哪些仍然在动。

![An overlay on the right stays active while the rest of the video holds](docs/preview.png)

## Quick start

Python 3.10+，在项目目录运行。PyAV 负责解码，无需单独安装 FFmpeg 命令行程序。

```sh
python -m pip install .
python -m stallstencil "recording.mp4" --out report --open
```

输出 `report/index.html` 和 `report/events.json`，同名报告会被替换。网页直接在本地打开，不上传素材。用下面的指令生成可复现的小型演示、两种对照视频及评测结果。

```sh
python -m pip install ".[bench]"
python bench.py --out report
python -m unittest discover -s tests -v
```

### 读懂证据

- 时间轴从首帧 PTS 起算。每秒最多选约 12 帧，转换为 320×180 灰度图。16×10 网格按区域计算平均绝对亮度差。
- 只在此前 0.75 秒有足够运动的条件下启动检测。原本静止的黑边和边栏不计入停滞证据。使用相邻帧和停滞起点两套参照，避免把持续的缓慢漂移算成停滞。
- 每格在片段中至少 85% 的观测保持稳定才算停住。绿色代表从动到静，橙色代表持续有变化，蓝色是新增变化，灰色是原先低活动。支持率分母为先前活跃的格子数。
- `resume_fraction` 为片段结束时重新变化的停滞区域比例。到末帧或时间缺口仍未恢复时为 null。缺口不会被当作已证实停滞。

| 参数 | 默认 | 作用 |
|---|---:|---|
| --min-seconds | 0.65 | 片段最短秒数 |
| --quiet | 2.2 | 8 位灰度下每格相邻帧平均差上限，起点参照用此值的 1.65 倍 |
| --coverage | 0.68 | 先前活跃格中至少应停住的比例 |
| --gap | 0.4 | 更长的采样间隔单独列为时间缺口，单位秒 |

### 对照实验

[完整数据](docs/benchmark.json)来自脚本生成的四段 21 秒 H.264 视频，每段 640×360、24 fps。两段分别用 CRF 22 和 32，均含整帧停顿、顶部滚动条、右侧面板、底栏、双重覆盖、中央覆盖六类事件。另两段保持运动，其中一段为低对比度。时间区间交并比 ≥ 0.5 才算命中，一对一匹配。所有方法最短时长均为 0.65 秒。

| 方法 | 12 次真实注入 | 普通对照误报 | 低对比度对照误报 |
|---|---:|---:|---:|
| StallStencil 默认参数 | 12 | 0 | 0 |
| FFmpeg freezedetect −60 dB | 2 | 0 | 0 |
| FFmpeg freezedetect −40 dB | 2 | 0 | 0 |
| FFmpeg freezedetect −30 dB | 12 | 0 | 1 |
| FFmpeg freezedetect −20 dB | 12 | 0 | 1 |

这些结果仅适用于上述合成夹具。降低整帧判定的严格程度同样能检出这批覆盖事件。区域证据的价值是能指出**画面的哪部分仍在变化**，并且将采样缺口分开呈现。可对照 [FFmpeg 的实现](https://github.com/FFmpeg/FFmpeg/blob/master/libavfilter/vf_freezedetect.c) 和 [Bageera](https://github.com/amagimedia-open/bageera)。

### 已知边界

只分析第一个视频流，不监听直播，不用麦克风。静态课件、主动暂停和刻意定格也可能触发。开头已经停住、运动面积不足四分之一、密集全屏弹幕、重度压缩或低帧率可能漏检。结果定位视觉现象，无法从录屏判明网络、平台、解码器或显卡谁是根因。

MIT · [License](LICENSE)
