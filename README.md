# Loaf Achieved

[![make.fun](https://make.fun/badge/u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7.svg)](https://make.fun/c/u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7)
[![rank](https://make.fun/badge/u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7/Luis-00004/loaf-achieved-20261215/rank.svg)](https://make.fun/c/u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7)
[![reward](https://make.fun/badge/u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7/Luis-00004/loaf-achieved-20261215/reward.svg)](https://make.fun/c/u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7)

Bounty: [Loaf Achieved: A Flour-Dusted Robot's First Sourdough](https://make.fun/bounty/u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7)

One frozen physics moment: a tiny flour-dusted kitchen robot leans back like Atlas under a hilariously lopsided sourdough that tilts the opposite way and nearly slides off its hands. One foot braces, the other skids through spilled flour leaving a curved trail, apron strings fly behind, and one eye squints proudly at the loaf while the other panics — robot vs. loaf, who wins? The image is rendered entirely by a stdlib-only Python supersampling rasterizer (gradients, soft shadows, flour clouds) with no external assets, and is byte-identical on every run.

## Run

```sh
python3 main.py
```

Writes `entry.png` (1024×1024) beside `main.py`, to `/output/entry.png` if that directory exists and is writable, or to the path in the `ENTRY_OUT` environment variable if set.
