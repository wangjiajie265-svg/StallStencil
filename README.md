# StallStencil

**Find the video that stopped behind a moving overlay.** A local screen-recording analyzer with an interactive timeline, 160-tile evidence maps and a separate list of timestamp gaps. Reports contain no source frames, file names or audio.

看直播时，主画面停住了，角标和弹幕却还在动。将录屏交给 StallStencil，点击疑似停滞片段，查看哪些区域从运动变为静止，哪些仍然在动。

![An overlay on the right stays active while the rest of the video holds](docs/preview.png)

## 复看和导出

[下载可交互的离线示例](https://github.com/wangjiajie265-svg/StallStencil/releases/download/v0.3.0/StallStencil.html)，直接用浏览器打开。示例来自仓库的合成片段，包含六处人为停滞。

- 上方时间轴显示相邻采样点之间亮度变化超过阈值的格子数。长视频自动按相邻采样分组取均值，屏幕像素不足时每列保留最大值。橙色时间区段表示采样缺口。
- 点击时间轴或片段列表切换事件。点击网格或用方向键移动选区。每格曲线展示该段起点前至多 4 次、起点后至多 8 次的相邻帧亮度差，使用对数刻度。
- 点击「关联本地视频」选择原始录屏，浏览器会从片段开始前 1 秒复看，结束约 1 秒后暂停。需使用浏览器支持的编码。时长检查只能发现明显选错的文件，不能确认两份视频相同。
- 导出 CSV 包含事件和采样缺口。网页使用本地文件对象进行复看，关闭页面后需重新关联。原片和声音不会写入报告。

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
- 统计此前约 0.75 秒每格运动幅度的中位数。中位数至少达到 quiet 的 45% 才算先前活跃，至少 15% 的格子活跃才启动判定。每个活跃格的静止阈值取 quiet 和该格运动中位数的四分之一中较小者。相邻帧和停滞起点同时作为参照，减少持续的缓慢漂移带来的误判。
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

### 实拍片段上的回归测试

开发时发现，[Small waterfall](https://commons.wikimedia.org/wiki/File:Small_waterfall.webm) 中只有局部水流变化明显。对解码后的灰度采样注入 6 段停滞，同时让顶部 10% 区域保持滚动。旧版固定阈值漏掉全部 6 段。[旧版记录](docs/field-v0.1.0.json)和[自适应阈值结果](docs/field.json)都保留供复查。随后保持参数不变，另测 [Madeira 海岸](https://commons.wikimedia.org/wiki/File:Northern_Shore_of_Madeira_near_Porto_Moniz_2.webm)。

| 素材 | 原片检出段数 | 只叠加滚动条 | 叠加滚动条及人为停滞 |
|---|---:|---:|---:|
| 瀑布，初版 | 0 | 0 | 0 / 6 |
| 瀑布，当前版 | 0 | 0 | 6 / 6 |
| [海岸，当前版](docs/coast.json) | 0 | 0 | 6 / 6 |

下载以上页面中的原始 WebM 后运行以下命令。测试使用真实拍摄素材和人工故障，未经历真实直播网络、播放器或滚动条二次压缩。仓库只含数值结果，未附原片。脚本会校验输入文件指纹。

```sh
python field_case.py Small_waterfall.webm --out waterfall.json
python field_case.py Northern_Shore_of_Madeira_near_Porto_Moniz_2.webm --out coast.json
```

### 已知边界

只分析第一个视频流，不监听直播，不用麦克风。静态课件、主动暂停和刻意定格也可能触发。开头已经停住、运动面积过小、密集全屏弹幕、重度压缩或低帧率可能漏检。结果定位视觉现象，无法从录屏判明网络、平台、解码器或显卡谁是根因。

MIT · [License](LICENSE)
