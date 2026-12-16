import os
import sys
import time
import threading
import numpy as np
import torch

HERE = os.path.dirname(os.path.abspath(__file__))
IMG_MODEL_DIR = os.path.join(HERE, "sd_turbo")
DEFAULT_FRAMES = 24
DEFAULT_FPS = 8
DEFAULT_STEPS = 3

_pipe = None
_lock = threading.Lock()


def get_pipe():
    global _pipe
    if _pipe is None:
        from diffusers import AutoPipelineForText2Image
        dev = "cuda" if torch.cuda.is_available() else "cpu"
        dtype = torch.float16 if dev == "cuda" else torch.float32
        _pipe = AutoPipelineForText2Image.from_pretrained(IMG_MODEL_DIR, dtype=dtype, safety_checker=None)
        _pipe.to(dev)
        _pipe.set_progress_bar_config(disable=True)
    return _pipe


def release_pipe():
    global _pipe
    with _lock:
        _pipe = None
    try:
        import gc
        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:
        pass


def encode(pipe, text, device):
    ids = pipe.tokenizer(
        text, padding="max_length", max_length=pipe.tokenizer.model_max_length,
        truncation=True, return_tensors="pt",
    ).input_ids.to(device)
    with torch.no_grad():
        return pipe.text_encoder(ids)[0]


def generate_video(prompt_a, prompt_b=None, frames=DEFAULT_FRAMES, fps=DEFAULT_FPS,
                   steps=DEFAULT_STEPS, seed=42, out_path=None):
    with _lock:
        pipe = get_pipe()
        device = "cuda" if torch.cuda.is_available() else "cpu"
        if not prompt_b:
            prompt_b = prompt_a
        ea = encode(pipe, prompt_a, device)
        eb = encode(pipe, prompt_b, device)
        if out_path is None:
            out_path = os.path.join(HERE, "renders", "ponb_%d.mp4" % int(time.time() * 1000))
        os.makedirs(os.path.dirname(out_path), exist_ok=True)

        import imageio.v2 as imageio
        writer = imageio.get_writer(
            out_path, fps=fps, codec="libx264", quality=7,
            macro_block_size=1, ffmpeg_log_level="error",
        )
        t0 = time.time()
        for i in range(frames):
            t = i / max(1, frames - 1)
            emb = ea * (1.0 - t) + eb * t
            gen = torch.Generator(device=device).manual_seed(seed)
            img = pipe(
                prompt_embeds=emb, num_inference_steps=steps, guidance_scale=0.0, generator=gen,
            ).images[0]
            writer.append_data(np.array(img.convert("RGB")))
        writer.close()
        return out_path, round(time.time() - t0, 1)


def main():
    a = sys.argv[1] if len(sys.argv) > 1 else "a cute robot assistant, digital art"
    b = sys.argv[2] if len(sys.argv) > 2 else "a cute robot assistant, watercolor painting"
    frames = int(sys.argv[3]) if len(sys.argv) > 3 else 16
    out = os.path.join(HERE, "renders", "test_video.mp4")
    path, secs = generate_video(a, b, frames=frames, out_path=out)
    print("saved", path, os.path.getsize(path), "bytes in", secs, "s")


if __name__ == "__main__":
    main()