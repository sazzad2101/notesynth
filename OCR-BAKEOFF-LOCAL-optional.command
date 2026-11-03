#!/bin/bash
# OPTIONAL, for the report only: the web version will use an API for OCR.
# Double-click. Runs the OCR bake-off on spikes/hw1 and hw2.
#   Step 1: DeepSeek and Gemini (online, a few minutes)
#   Step 2: installs the two open-source readers (first time only, ~10 GB download, 20-40 min)
#   Step 3: PaddleOCR-VL and Unlimited-OCR on your Mac
# Results: spikes/OCR-BAKEOFF.md   Install log: spikes/OCR-SETUP.log
cd "$(dirname "$0")" || exit 1
clear
LOG=spikes/OCR-SETUP.log
echo "OCR bake-off" ; echo "============"

echo; echo "STEP 1/3  DeepSeek and Gemini"
.venv/bin/python spikes/spike_08_ocr_bakeoff.py deepseek gemini

echo; echo "STEP 2/3  Installing the open-source readers (first time only - leave this window open)"
echo "install log: $LOG"
{
  date
  .venv/bin/python -m pip install -q uv || true
  UV=.venv/bin/uv
  if [ ! -x .venv_ocr/bin/python ]; then
    echo "--- creating .venv_ocr (Python 3.12) for PaddleOCR-VL"
    $UV venv --seed --python 3.12 .venv_ocr
    .venv_ocr/bin/python -m pip install -q paddlepaddle==3.2.1 -i https://www.paddlepaddle.org.cn/packages/stable/cpu/
    .venv_ocr/bin/python -m pip install -q -U "paddleocr[doc-parser]" "mlx-vlm>=0.3.11"
  fi
  if [ ! -x .venv_unl/bin/python ]; then
    echo "--- creating .venv_unl (Python 3.12) for Unlimited-OCR"
    $UV venv --seed --python 3.12 .venv_unl
    .venv_unl/bin/python -m pip install -q torch==2.10.0 torchvision==0.25.0 transformers==4.57.1 Pillow==12.1.1 \
        matplotlib==3.10.8 einops==0.8.2 addict==2.4.0 easydict==1.13 pymupdf==1.27.2.2 psutil==7.2.2 accelerate
  fi
  date
} >> "$LOG" 2>&1
if [ -x .venv_ocr/bin/python ]; then echo "  PaddleOCR-VL environment ready"; else echo "  PaddleOCR-VL install FAILED (see log)"; fi
if [ -x .venv_unl/bin/python ]; then echo "  Unlimited-OCR environment ready"; else echo "  Unlimited-OCR install FAILED (see log)"; fi

echo; echo "STEP 3/3  Open-source readers on your Mac (first run downloads the models)"
.venv/bin/python spikes/spike_08_ocr_bakeoff.py paddle
.venv/bin/python spikes/spike_08_ocr_bakeoff.py unlimited

echo; echo "All done. Results: spikes/OCR-BAKEOFF.md"
read -n 1 -s -r -p "Press any key to close this window."
