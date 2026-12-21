# Snowman Coffee Queue

An entry for the make.fun contest `u-gemsen-one-image-a-snowman-waiting-in-line-for-hot-f65a6588`: one image drawn by code, showing a melting snowman patiently queuing for hot coffee behind three bundled humans, coins and a loyalty card in his twig hand, while a barista hands a cup over a bright counter. Everything here is written from scratch with the Python 3.13 standard library: a small raster library with filled shapes, thick outlined strokes, gradients and soft shadows, rendering at twice the output size and downsampling for antialiasing, plus a PNG encoder built on zlib and struct. There is no Pillow and no network access, and the whole scene is a single hand composed illustration rather than a reused template.

[![make.fun contest](https://make.fun/badge/u-gemsen-one-image-a-snowman-waiting-in-line-for-hot-f65a6588.svg)](https://make.fun/bounty/u-gemsen-one-image-a-snowman-waiting-in-line-for-hot-f65a6588)
[![contest rank](https://make.fun/badge/u-gemsen-one-image-a-snowman-waiting-in-line-for-hot-f65a6588/gagbe88/snowman-coffee-queue/rank.svg)](https://make.fun/bounty/u-gemsen-one-image-a-snowman-waiting-in-line-for-hot-f65a6588)
[![contest reward](https://make.fun/badge/u-gemsen-one-image-a-snowman-waiting-in-line-for-hot-f65a6588/gagbe88/snowman-coffee-queue/reward.svg)](https://make.fun/bounty/u-gemsen-one-image-a-snowman-waiting-in-line-for-hot-f65a6588)

## Run

```sh
python3 main.py
```

The script writes `entry.png` into `MAKEFUN_OUTPUT_DIR` when that variable is set, otherwise into `/output`, and falls back to a local `output/` folder when neither is writable. It prints the image dimensions and the byte size, then asserts the PNG signature, the 1024x1024 size, and the 1 MiB limit.
