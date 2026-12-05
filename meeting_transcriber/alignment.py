"""Adapted from the existing transcript alignment and joining workflow.

No voting on truth: alignment only puts competing readings next to one another.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

LABELS = {"whisper": "Whisper", "breeze": "聯發科 Breeze", "qwen": "阿里 Qwen"}


def stamp(seconds):
    seconds = max(0, int(float(seconds)))
    return f"{seconds // 60:02d}:{seconds % 60:02d}"


def read_versions(folder: Path):
    versions = {}
    for key in LABELS:
        path = folder / f"{key}.json"
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            versions[key] = data.get("segments", [])
    return versions


def prepare(folder: Path, duration: float, minutes: int = 15):
    versions = read_versions(folder)
    if not versions:
        raise ValueError("還沒有可用的轉錄稿")
    size = minutes * 60
    end = max(1, int(duration + 0.999))
    bounds = list(range(0, end, size)) + [end]
    if len(bounds) > 2 and bounds[-1] - bounds[-2] < 8 * 60:
        bounds.pop(-2)
    parts = []
    for index, (start, finish) in enumerate(zip(bounds, bounds[1:]), 1):
        lines = [f"# 第 {index} 段：{stamp(start)}–{stamp(finish)}",
                 "只輸出指定範圍，前後一分鐘標成參考，不要重複寫入成品。",
                 "時間只精確到來源片段；三份均由模型辨識，可能一起錯。", ""]
        for block in range(max(0, start - 60) // 120, (finish + 60) // 120 + 1):
            block_start = block * 120
            block_rows = []
            for key, rows in versions.items():
                chosen = [r for r in rows if start - 60 <= float(r["start"]) < finish + 60
                          and block_start <= float(r["start"]) < block_start + 120]
                if chosen:
                    block_rows.append(f"### {LABELS[key]}")
                    for row in chosen:
                        point = float(row["start"])
                        ref = "（參考）" if point < start or point >= finish else ""
                        block_rows.append(f"[{stamp(point)}]{ref} {row['text'] or '〔無辨識文字〕'}")
            if block_rows:
                lines.extend([f"\n## {stamp(block_start)}–{stamp(block_start + 120)}", *block_rows])
        text = "\n".join(lines)
        (folder / f"part-{index:03d}.md").write_text(text + "\n", encoding="utf-8")
        parts.append({"index": index, "start": start, "end": finish, "text": text})
    return parts


def parse_result(text: str, start: float, end: float):
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text).strip()
    result = json.loads(text)
    if not isinstance(result, dict) or not isinstance(result.get("transcript"), list):
        raise ValueError("校正結果缺少 transcript 清單；原回覆已保留")
    rows = result["transcript"]
    if not rows:
        raise ValueError("校正結果沒有任何段落；原回覆已保留")
    previous = start
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("校正段落格式不正確")
        point = float(row["time"])
        if not start <= point < end or point < previous:
            raise ValueError("校正時間超出範圍或倒退；請查看原回覆")
        if not isinstance(row.get("text"), str) or not isinstance(row.get("speaker"), str):
            raise ValueError("校正段落缺少講者或文字")
        previous = point
    for key in ("changes", "uncertainties"):
        if not isinstance(result.get(key, []), list):
            raise ValueError(f"{key} 必須是清單")
    return result


def save_combined(folder: Path, results: list[dict]):
    rows = [row for part in results for row in part["transcript"]]
    changes = [row for part in results for row in part.get("changes", [])]
    uncertain = [row for part in results for row in part.get("uncertainties", [])]
    data = {"transcript": rows, "changes": changes, "uncertainties": uncertain,
            "summary": "\n\n".join(str(p.get("summary", "")) for p in results)}
    (folder / "corrected.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    (folder / "corrected.md").write_text("\n\n".join(
        f"[{stamp(row['time'])}] {row['speaker']}：{row['text']}" for row in rows) + "\n", encoding="utf-8")
    (folder / "changes.md").write_text("# 修改紀錄\n\n" + "\n\n".join(
        json.dumps(item, ensure_ascii=False) for item in changes) + "\n", encoding="utf-8")
    (folder / "uncertainties.md").write_text("# 待回聽的疑點\n\n" + "\n\n".join(
        json.dumps(item, ensure_ascii=False) for item in uncertain) + "\n", encoding="utf-8")
    return data
