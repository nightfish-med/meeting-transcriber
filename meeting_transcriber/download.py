"""Optional official model prefetch; model weights never belong in this repo."""
import argparse
from huggingface_hub import snapshot_download
from .worker import MODELS


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("models", nargs="*", choices=list(MODELS), default=list(MODELS))
    args = parser.parse_args()
    for key in args.models:
        print("下載官方模型：" + MODELS[key], flush=True)
        snapshot_download(MODELS[key], allow_patterns=["*.json", "*.safetensors", "*.txt", "*.model", "*.tiktoken", "LICENSE*"])
    print("完成。模型存於 Hugging Face 本機快取，不在公開倉庫。")


if __name__ == "__main__":
    main()
