"""
Baidu Unlimited-OCR, run inside .venv_unl. The official code targets NVIDIA GPUs
and calls .cuda(); here .cuda() is redirected to Apple's MPS (or CPU). Whether it
runs at all on a Mac is part of what this spike finds out.
"""
import glob
import io
import os
import sys
import tempfile
from contextlib import redirect_stdout

import torch

dev = "mps" if torch.backends.mps.is_available() else "cpu"
torch.Tensor.cuda = lambda self, *a, **k: self.to(dev)
torch.nn.Module.cuda = lambda self, *a, **k: self.to(dev)

from transformers import AutoModel, AutoTokenizer  # noqa: E402

name = "baidu/Unlimited-OCR"
tok = AutoTokenizer.from_pretrained(name, trust_remote_code=True)
model = AutoModel.from_pretrained(name, trust_remote_code=True, use_safetensors=True,
                                  torch_dtype=torch.bfloat16).eval().to(dev)
out_dir = tempfile.mkdtemp()
buf = io.StringIO()
with redirect_stdout(buf):
    res = model.infer(tok, prompt="<image>document parsing.", image_file=sys.argv[1],
                      output_path=out_dir, base_size=1024, image_size=640, crop_mode=True,
                      max_length=8192, no_repeat_ngram_size=35, ngram_window=128, save_results=True)
text = res if isinstance(res, str) and res.strip() else ""
if not text:
    for pat in ("*.mmd", "*.md", "*.txt"):
        for f in glob.glob(os.path.join(out_dir, "**", pat), recursive=True):
            text += open(f, encoding="utf-8").read() + "\n"
if not text:
    text = buf.getvalue()
print("<<<OCR>>>")
print(text)
print("<<<END>>>")
