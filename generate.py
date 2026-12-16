import os
import sys
import torch
from model import GPTConfig, MiniGPT

CKPT_PATH = os.path.join(os.path.dirname(__file__), "ponb.pt")


def main():
    ckpt = torch.load(CKPT_PATH, map_location="cpu", weights_only=False)
    chars = ckpt["chars"]
    stoi = {c: i for i, c in enumerate(chars)}
    itos = {i: c for i, c in enumerate(chars)}
    cfg = GPTConfig(**ckpt["config"])
    model = MiniGPT(cfg)
    model.load_state_dict(ckpt["model"])
    model.eval()
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model.to(device)

    prompt = sys.argv[1] if len(sys.argv) > 1 else "def hello"
    max_new = int(sys.argv[2]) if len(sys.argv) > 2 else 300
    temperature = float(sys.argv[3]) if len(sys.argv) > 3 else 0.8

    if not prompt:
        prompt = chars[0]
    ids = [stoi.get(c, 0) for c in prompt]
    x = torch.tensor([ids], dtype=torch.long, device=device)
    out = model.generate(x, max_new_tokens=max_new, temperature=temperature, top_k=20)
    print("".join(itos[i] for i in out[0].tolist()))


if __name__ == "__main__":
    main()