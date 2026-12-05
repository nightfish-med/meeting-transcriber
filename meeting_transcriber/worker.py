"""One model per process; the parent receives JSON progress on stdout."""
from __future__ import annotations

import argparse
import contextlib
import json
import os
import sys
import wave
from pathlib import Path

MODELS = {
    "whisper": "openai/whisper-large-v3-turbo",
    "breeze": "MediaTek-Research/Breeze-ASR-25",
    "qwen": "Qwen/Qwen3-ASR-1.7B",
}
LABELS = {"whisper": "Whisper", "breeze": "聯發科 Breeze", "qwen": "阿里 Qwen"}
os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")


def emit(**data):
    print(json.dumps(data, ensure_ascii=False), flush=True)


def stamp(seconds):
    seconds = max(0, int(seconds))
    return f"{seconds // 60:02d}:{seconds % 60:02d}"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--folder", type=Path, required=True)
    parser.add_argument("--model", choices=MODELS, required=True)
    parser.add_argument("--device", choices=["auto", "cpu", "mps", "cuda"], default="auto")
    parser.add_argument("--language", choices=["auto", "zh", "en"], default="auto")
    args = parser.parse_args()
    folder = args.folder.resolve()
    key = args.model
    emit(event="loading", model=key, label="準備模型；初次使用會從官方來源下載")
    # Library logging goes to stderr, keeping stdout a machine-readable channel.
    with contextlib.redirect_stdout(sys.stderr):
        import numpy as np
        import torch
        from opencc import OpenCC

        torch.set_num_threads(max(1, min(4, os.cpu_count() or 4)))

        if args.device == "auto":
            # Qwen uses the upstream Transformers wrapper. Start conservatively
            # on CPU on Apple silicon; do not claim unmeasured MPS acceleration.
            device = "cuda:0" if torch.cuda.is_available() else (
                "mps" if key != "qwen" and torch.backends.mps.is_available() else "cpu")
        else:
            device = "cuda:0" if args.device == "cuda" else args.device
        dtype = torch.float16 if device.startswith("cuda") else torch.float32
        if key == "qwen":
            from qwen_asr import Qwen3ASRModel
            model = Qwen3ASRModel.from_pretrained(
                MODELS[key], dtype=dtype, device_map=device,
                max_inference_batch_size=1, max_new_tokens=512)
            processor = None
        else:
            from transformers import AutoModelForSpeechSeq2Seq, AutoProcessor
            processor = AutoProcessor.from_pretrained(MODELS[key])
            model = AutoModelForSpeechSeq2Seq.from_pretrained(
                MODELS[key], torch_dtype=dtype, low_cpu_mem_usage=True,
                attn_implementation="eager").to(device)
            model.eval()
        converter = OpenCC("s2twp")
    emit(event="ready", model=key, device=device)
    rows = []
    output = folder / f"{key}.json"
    if output.exists():
        old = json.loads(output.read_text(encoding="utf-8"))
        if (old.get("model") == MODELS[key] and old.get("language") == args.language
                and isinstance(old.get("segments"), list)):
            rows = old["segments"]
    wav_path = folder / "audio.wav"
    with wave.open(str(wav_path), "rb") as wav:
        sr, frames = wav.getframerate(), wav.getnframes()
        if wav.getnchannels() != 1 or wav.getsampwidth() != 2 or sr != 16000:
            raise ValueError("需要 16kHz、單聲道、16-bit PCM WAV")
        total = frames / sr
        position = int(float(rows[-1]["end"]) * sr) if rows else 0
        wav.setpos(min(position, frames))
        while position < frames:
            start = position / sr
            # Keep inputs inside Whisper's 30-second receptive window. These are
            # segment timestamps, never advertised as word-level alignment.
            raw = wav.readframes(min(28 * sr, frames - position))
            audio = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
            position += len(audio)
            end = position / sr
            with contextlib.redirect_stdout(sys.stderr), torch.inference_mode():
                if key == "qwen":
                    result = model.transcribe(audio=(audio, sr), language={
                        "auto": None, "zh": "Chinese", "en": "English"}[args.language])
                    text = result[0].text.strip() if result else ""
                else:
                    features = processor(audio, sampling_rate=sr, return_tensors="pt")
                    features = {k: v.to(device=device, dtype=dtype) if v.is_floating_point()
                                else v.to(device=device) for k, v in features.items()}
                    options = {"task": "transcribe", "max_new_tokens": 440,
                               "return_timestamps": False}
                    if args.language != "auto":
                        options["language"] = "chinese" if args.language == "zh" else "english"
                    generated = model.generate(**features, **options)
                    text = processor.batch_decode(generated, skip_special_tokens=True)[0].strip()
            text = converter.convert(text)
            # Keep empty segments in the JSON so silence and possible omissions
            # are visible; do not silently erase rejected or empty windows.
            rows.append({"start": round(start, 3), "end": round(end, 3), "text": text})
            data = {"model": MODELS[key], "language": args.language, "device": device,
                    "duration": total, "segments": rows,
                    "timestamp_kind": "segment_start_not_word_alignment"}
            temporary = output.with_suffix(".tmp")
            temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            temporary.replace(output)
            (folder / f"{key}.md").write_text(
                "\n".join(f"[{stamp(r['start'])}] {r['text'] or '〔無辨識文字〕'}" for r in rows) + "\n",
                encoding="utf-8")
            emit(event="progress", model=key, done=end, total=total, text=text)
    emit(event="done", model=key, done=total, total=total, rows=len(rows))


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        emit(event="error", message=f"{type(error).__name__}: {error}")
        raise SystemExit(1)
