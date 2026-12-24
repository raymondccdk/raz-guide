#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
从 index.html 里把书目数据抽成结构化 JSON。

页面里的数据是写在内嵌 JS 里的几个结构：
  AA    98 本书的主表 [英文名, 中文名, 主题键, tag, 核验来源码, 核心词逗号串]
  CATS  主题分类 [['animal','动物与自然'], ...]
  CATZH 主题键 -> 中文名
  AUX   按主题键分的辅助信息（道具/场景/难度/备课/配歌/介绍/观察点）
  SRC   核验来源码 -> 来源说明
  ZH    英文词 -> 中文意思词典，逐词中文靠 zhOf() 的规则查它

逐词的 tier 是页面运行时按词序定的：每本前 3 个词是第一梯队，其余是混耳熟。
逐词的话术（say/act）是 guideFor() 用模板现场拼的，页面里没有静态表，
本脚本不复刻模板，只抽词、中文和 tier，详见 data/schema.md。

用法：python3 scripts/extract_books.py
只读 index.html，只写 data/books.json 和 data/themes.json，可重复运行。
"""

import ast
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HTML = ROOT / "index.html"
OUT_BOOKS = ROOT / "data" / "books.json"
OUT_THEMES = ROOT / "data" / "themes.json"


def extract_bracket(text, start_marker):
    """从 start_marker 处开始，按括号配平截出 [...] 或 {...} 的原文。"""
    i = text.find(start_marker)
    if i < 0:
        raise ValueError(f"找不到 {start_marker}")
    j = text.find("[", i)
    k = text.find("{", i)
    if j < 0 or (0 <= k < j):
        j = k
    open_c = text[j]
    close_c = "]" if open_c == "[" else "}"
    depth = 0
    in_str = None
    esc = False
    for p in range(j, len(text)):
        c = text[p]
        if in_str:
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == in_str:
                in_str = None
            continue
        if c in ("'", '"'):
            in_str = c
        elif c == open_c:
            depth += 1
        elif c == close_c:
            depth -= 1
            if depth == 0:
                return text[j : p + 1]
    raise ValueError(f"{start_marker} 括号不配平")


def parse_js_string_dict(block):
    """解析 {key:'值', ...} 形式的 JS 对象，key 可以是标识符或数字，值是单引号字符串。"""
    out = {}
    for m in re.finditer(r"([A-Za-z_$][\w$]*|\d+)\s*:\s*'((?:[^'\\]|\\.)*)'", block):
        key = m.group(1)
        val = m.group(2).replace("\\'", "'").replace("\\\\", "\\")
        out[key] = val
    return out


def parse_aux(block):
    """AUX 是 {主题键:{字段:'值',...}, ...} 两层结构，逐主题解析。"""
    out = {}
    # 顶层键出现的位置
    keys = [m for m in re.finditer(r"([A-Za-z_$][\w$]*)\s*:\s*\{", block)]
    for idx, m in enumerate(keys):
        theme = m.group(1)
        start = m.end() - 1
        sub = extract_bracket_at(block, start)
        out[theme] = parse_js_string_dict(sub)
    return out


def extract_bracket_at(text, j):
    open_c = text[j]
    close_c = "]" if open_c == "[" else "}"
    depth = 0
    in_str = None
    esc = False
    for p in range(j, len(text)):
        c = text[p]
        if in_str:
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == in_str:
                in_str = None
            continue
        if c in ("'", '"'):
            in_str = c
        elif c == open_c:
            depth += 1
        elif c == close_c:
            depth -= 1
            if depth == 0:
                return text[j : p + 1]
    raise ValueError("括号不配平")


def zh_of(word, zh_dict):
    """复刻页面 zhOf() 的查词规则：原词 -> ies变y/去es/去s -> 去s。"""
    if word in zh_dict:
        return zh_dict[word]
    s = re.sub(r"ies$", "y", word)
    s = re.sub(r"es$", "", s)
    s = re.sub(r"s$", "", s)
    if s in zh_dict:
        return zh_dict[s]
    s2 = re.sub(r"s$", "", word)
    return zh_dict.get(s2, "")


def main():
    text = HTML.read_text(encoding="utf-8")

    aa = ast.literal_eval(extract_bracket(text, "var AA="))
    cats = ast.literal_eval(extract_bracket(text, "var CATS="))
    catzh = parse_js_string_dict(extract_bracket(text, "var CATZH="))
    aux = parse_aux(extract_bracket(text, "var AUX="))
    src = parse_js_string_dict(extract_bracket(text, "var SRC="))
    zh_dict = parse_js_string_dict(extract_bracket(text, "var ZH="))

    theme_names = {k: v for k, v in cats if k != "all"}
    # CATZH 与 CATS 对照，以 CATS 为准，CATZH 补缺
    for k, v in catzh.items():
        theme_names.setdefault(k, v)

    books = []
    for i, row in enumerate(aa):
        title, title_zh, theme, tag, source_code, words_csv = row
        # 页面运行时有一步修正：pets 的首字母大写，跟页面保持一致
        if title == "pets":
            title = "Pets"
        words = []
        for wi, w in enumerate(w.strip() for w in words_csv.split(",")):
            if not w:
                continue
            words.append(
                {
                    "word": w,
                    "zh": zh_of(w, zh_dict),
                    "tier": 1 if wi < 3 else 2,
                }
            )
        books.append(
            {
                "id": f"AA-{i + 1:02d}",
                "title": title,
                "title_zh": title_zh,
                "theme": theme,
                "theme_zh": theme_names.get(theme, ""),
                "tag": tag,
                "source_code": source_code,
                "source_label": src.get(str(source_code), ""),
                "pages": None,
                "words": words,
                "word_count": len(words),
            }
        )

    counts = Counter(b["theme"] for b in books)
    themes = {}
    for key, name in theme_names.items():
        a = aux.get(key, {})
        themes[key] = {
            "name_zh": name,
            "book_count": counts.get(key, 0),
            "props": a.get("props", ""),
            "scene": a.get("scene", ""),
            "difficulty": a.get("diff", ""),
            "prep": a.get("prep", ""),
            "song": a.get("song", ""),
            "intro": a.get("intro", ""),
            "watch": a.get("watch", ""),
        }

    OUT_BOOKS.parent.mkdir(parents=True, exist_ok=True)
    OUT_BOOKS.write_text(
        json.dumps(books, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    OUT_THEMES.write_text(
        json.dumps(themes, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    total_words = sum(b["word_count"] for b in books)
    empty_zh = sum(1 for b in books for w in b["words"] if not w["zh"])
    print(f"books: {len(books)} -> {OUT_BOOKS}")
    print(f"themes: {len(themes)} -> {OUT_THEMES}")
    print(f"total word slots: {total_words}")
    print(f"words with empty zh: {empty_zh}")
    if len(books) != 98:
        print("警告：本书数不是 98", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
