#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
校验 data/books.json（顺带对一下 data/themes.json）。

规则：
  - 本数必须是 98
  - id 必须是 AA-01 到 AA-98，连续、无重、无缺
  - 每本 words 非空，word_count 与 words 长度一致
  - 每本的 theme 必须能在 themes.json 里找到
  - 打印全量词位数和主题分布

用法：python3 scripts/validate.py
全部通过退出码 0，任何一项不过退出码 1。
只用标准库。
"""

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BOOKS = ROOT / "data" / "books.json"
THEMES = ROOT / "data" / "themes.json"
SCRIPTS = ROOT / "data" / "scripts.json"

EXPECTED = 98


def main():
    errors = []

    try:
        books = json.loads(BOOKS.read_text(encoding="utf-8"))
    except Exception as e:
        print(f"FAIL 读不了 {BOOKS}：{e}")
        return 1
    try:
        themes = json.loads(THEMES.read_text(encoding="utf-8"))
    except Exception as e:
        print(f"FAIL 读不了 {THEMES}：{e}")
        return 1

    # 本数
    if len(books) != EXPECTED:
        errors.append(f"本数应为 {EXPECTED}，实际 {len(books)}")

    # id 连续无重
    ids = [b.get("id") for b in books]
    if len(set(ids)) != len(ids):
        errors.append("id 有重复")
    expected_ids = [f"AA-{i + 1:02d}" for i in range(EXPECTED)]
    if ids != expected_ids:
        errors.append("id 不是 AA-01 到 AA-98 的连续序列")

    # 每本 words 非空且计数一致
    for b in books:
        words = b.get("words") or []
        if not words:
            errors.append(f"{b.get('id')} words 为空")
        if b.get("word_count") != len(words):
            errors.append(
                f"{b.get('id')} word_count={b.get('word_count')} 与 words 长度 {len(words)} 对不上"
            )
        for w in words:
            if not w.get("word"):
                errors.append(f"{b.get('id')} 有词条缺 word 字段")
            if w.get("tier") not in (1, 2):
                errors.append(f"{b.get('id')} 词 {w.get('word')} 的 tier 不是 1 或 2")

    # 主题都能在 themes.json 找到
    for b in books:
        if b.get("theme") not in themes:
            errors.append(f"{b.get('id')} 的 theme={b.get('theme')} 不在 themes.json 里")

    # scripts.json 逐字稿校验
    total_segments = 0
    try:
        scripts = json.loads(SCRIPTS.read_text(encoding="utf-8"))
    except Exception as e:
        scripts = None
        errors.append(f"读不了 {SCRIPTS}：{e}")
    if scripts is not None:
        if len(scripts) != EXPECTED:
            errors.append(f"scripts 本数应为 {EXPECTED}，实际 {len(scripts)}")
        if [s.get("id") for s in scripts] != ids:
            errors.append("scripts 的 id 与 books.json 不是一一对应")
        for s in scripts:
            for field in ("goal", "prep", "watch"):
                if not (s.get(field) or "").strip():
                    errors.append(f"{s.get('id')} 的 {field} 为空")
            segs = s.get("script") or []
            if len(segs) < 5:
                errors.append(f"{s.get('id')} 的 script 只有 {len(segs)} 段，少于 5")
            if any(not (ln or "").strip() for ln in segs):
                errors.append(f"{s.get('id')} 的 script 里有空行")
            total_segments += len(segs)

    total_words = sum(len(b.get("words") or []) for b in books)
    dist = Counter(b.get("theme") for b in books)

    print(f"books: {len(books)}")
    print(f"total word slots: {total_words}")
    print(f"scripts: {len(scripts) if scripts else 0} 本，台词总段数 {total_segments}")
    print("theme distribution:")
    for key in sorted(dist):
        name = themes.get(key, {}).get("name_zh", "")
        print(f"  {key} ({name}): {dist[key]}")

    if errors:
        print(f"\nFAIL {len(errors)} 项不过：")
        for e in errors:
            print(f"  - {e}")
        return 1
    print("\nOK 全部校验通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
