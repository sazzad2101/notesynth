"""PaddleOCR-VL 1.6, run inside .venv_ocr. Prints the page as text between markers."""
import glob
import os
import sys
import tempfile

from paddleocr import PaddleOCRVL

img = sys.argv[1]
url = os.getenv("PADDLE_MLX_URL", "")
kw = {}
if url:  # Apple Silicon fast path: the VLM step runs on MLX (official Mac route)
    kw = dict(vl_rec_backend="mlx-vlm-server", vl_rec_server_url=url,
              vl_rec_api_model_name="PaddlePaddle/PaddleOCR-VL-1.6")
pipe = PaddleOCRVL(**kw)
out_dir = tempfile.mkdtemp()
texts = []
for res in pipe.predict(img):
    try:
        md = res.markdown
        if isinstance(md, dict) and md.get("markdown_texts"):
            texts.append(md["markdown_texts"])
            continue
    except Exception:
        pass
    res.save_to_markdown(save_path=out_dir)
for f in sorted(glob.glob(os.path.join(out_dir, "**", "*.md"), recursive=True)):
    texts.append(open(f, encoding="utf-8").read())
print("<<<OCR>>>")
print("\n".join(texts))
print("<<<END>>>")
