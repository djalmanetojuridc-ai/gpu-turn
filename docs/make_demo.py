"""Runs three real jobs through the queue and draws their output in docs/demo.png. Needs Pillow."""
import os, subprocess, sys, tempfile, time
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

root = Path(__file__).resolve().parents[1]
env = {**os.environ, "PYTHONPATH": str(root / "src"), "GPU_TURN_DIR": tempfile.mkdtemp()}
cli = [sys.executable, "-m", "gpu_turn"]
log = tempfile.TemporaryFile("w+")
lines, jobs = [], []
for name, secs in (("render", 7), ("transcribe", 1), ("upscale", 1)):
    lines.append(f"$ gpu-turn run --name {name} -- python {name}.py &")
    jobs.append(subprocess.Popen(cli + ["run", "--name", name, "--", sys.executable, "-c",
                                        f"import time; time.sleep({secs})"], env=env, stderr=log))
    time.sleep(1.2)
lines += ["", "$ gpu-turn status"]
lines += subprocess.run(cli + ["status"], env=env, capture_output=True, text=True).stdout.splitlines()
assert [j.wait() for j in jobs] == [0, 0, 0]
log.seek(0)
lines += ["", *log.read().splitlines()]

font = ImageFont.truetype("consola.ttf" if os.name == "nt" else "DejaVuSansMono.ttf", 26)
img = Image.new("RGB", (int(max(font.getlength(x) for x in lines)) + 80, 38 * len(lines) + 70), "#14171c")
draw = ImageDraw.Draw(img)
for i, text in enumerate(lines):
    color = "#ffffff" if text.startswith("$") else "#7ee0a1" if "has the GPU" in text and "waiting" not in text \
        or text.startswith("RUNNING") else "#a9b2bf"
    draw.text((40, 35 + 38 * i), text, font=font, fill=color)
img.save(root / "docs" / "demo.png")
