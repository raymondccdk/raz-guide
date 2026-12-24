#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
生成 data/scripts.json，每本书一份家长逐字稿（教案口径）。

结构，每本一个对象：
  id / title / goal（一句）/ prep（一行）/ watch（一行）/ script（逐行台词数组）

script 内部三段：导入、逐词带读、收尾复现。
script 里只有两类行：
  - 父母开口念的台词（中文口语，带口水词和互动问句）
  - 动作提示行，整行用方括号包住，如 [指着图学一声吼]
不写解释句，不写设计说明。

硬规矩（生成后自带校对，不过就报错退出）：
  - 每个词必须有一句台词同时含 books.json 里的原词和原中文，一字不差
  - 台词里出现的英文单词只能是这本书词表里的词（拆词比对）
  - tier 1 的词给 3 行（主句、互动、回应），tier 2 给 2 行（主句、互动），不许错位
  - 没有中文的短语（zh 为空）不编意思，走无释义句式
  - 开场句式 8 种轮换，同一主题内不许连续三本用同一种

用法：python3 scripts/gen_scripts.py
只用标准库，可重复运行，结果确定性一致。
"""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BOOKS = ROOT / "data" / "books.json"
THEMES = ROOT / "data" / "themes.json"
OUT = ROOT / "data" / "scripts.json"

# ---------- 词义分类 ----------

SOUNDS = {
    "lion": "嗷呜——", "tiger": "嗷呜——", "bear": "吼——", "wolf": "嗷呜——",
    "dog": "汪汪汪", "cat": "喵喵喵", "duck": "嘎嘎嘎", "cow": "哞——",
    "pig": "哼哼哼", "frog": "呱呱呱", "bird": "叽叽叽", "sheep": "咩咩咩",
    "goat": "咩咩咩", "horse": "咴咴——", "chicken": "咯咯咯", "monkey": "吱吱吱",
    "snake": "嘶嘶嘶", "owl": "咕咕咕", "bee": "嗡嗡嗡", "mouse": "吱吱吱",
    "crow": "哇哇哇", "turkey": "咕咕咕", "elephant": "呜——",
}

NUMBERS = {"one", "two", "three", "four", "five", "six", "seven",
           "eight", "nine", "ten", "eleven", "twelve", "number"}
COLORS = {"red", "blue", "green", "yellow", "black", "white",
          "pink", "purple", "orange", "colorful"}
BODY = {"head", "eye", "eyes", "hand", "feet", "foot", "legs", "leg",
        "tail", "beak", "wings", "wing", "body", "belly"}
VERBS = {"go", "jumps", "jump", "draw", "paint", "drive", "hang", "pat",
         "lick", "tuck", "walk", "singing", "smile", "kiss", "hug", "help"}
FOODS = {"apple", "apples", "pie", "cookie", "cookies", "cupcake",
         "cupcakes", "pasta", "brownie", "bread", "cereal", "meat",
         "fruits", "vegetables", "popcorn", "snack", "snacks", "milk",
         "noodles", "pears", "pepper", "potato", "potatoes", "tomatoes",
         "onions", "peas", "beans", "corn", "melons", "lemons",
         "strawberries", "strawberry", "cherry", "carrots", "beet",
         "beets", "radish", "foods", "food", "lunch", "lunches",
         "meal", "eggnog", "chocolates", "candy", "egg", "eggs"}
FOOD_THEMES = {"food", "home", "place", "school", "color"}
POSITIONS = {"in", "on", "out", "off"}

# 没有中文的短语，逐个配动作，不编释义
PHRASE_ACTIONS = {
    "ice skates": "[假装在地上滑两下]",
    "seat belt": "[假装把安全带扣上，咔哒一声]",
    "back cover": "[把书翻到最后一页，指一指]",
    "front cover": "[指一指书的封面]",
    "ice cream": "[假装舔一口，眯起眼睛]",
    "hot dogs": "[假装咬一大口]",
    "candy bars": "[假装剥开糖纸]",
    "flip-flop": "[指一指脚上的拖鞋]",
    "ice pop": "[假装舔一口冰棍]",
    "cookie jar": "[假装伸手进罐子掏一掏]",
    "trash can": "[假装把东西丢进去]",
}


def base_form(word):
    w = word.lower()
    if w.endswith("s") and not w.endswith("ss"):
        w = w[:-1]
    return w


def classify(book, entry):
    """按词义选互动类型。"""
    word = entry["word"]
    w = word.lower()
    b = base_form(word)
    if w in PHRASE_ACTIONS:
        return "phrase"
    if b in SOUNDS or w in SOUNDS:
        return "sound"
    if w in NUMBERS:
        return "count"
    if w in COLORS:
        return "color"
    if b in BODY or w in BODY:
        return "body"
    if w in POSITIONS:
        return "do"
    if w in VERBS or b in VERBS:
        return "do"
    if (w in FOODS or b in FOODS) and book["theme"] in FOOD_THEMES:
        return "eat"
    return "point"


# ---------- 句式库 ----------

OPENINGS = [
    ["来啦来啦，今天我们读《{T}》。", "你看，封面上有什么呀？"],
    ["嗯，坐好啦，我们来看一本新书，《{T}》。"],
    ["哇，这本是讲{T}的，我们翻开看看。"],
    ["宝宝，过来，我们读《{T}》啦。", "[把宝宝抱到腿上坐好]"],
    ["嘘，听好啦，《{T}》要开始咯。"],
    ["你看呀，这本书叫《{T}》，我们一起看。", "[指一指封面再翻开]"],
    ["好啦，抱抱坐好，今天读《{T}》。"],
    ["当当当，《{T}》来啦，翻开第一页。"],
]

MAIN_FRAMES = [
    "你看，{W}，{Z}。",
    "哇，这个是 {W}，{Z}呀。",
    "听好啦，{W}，就是{Z}。",
    "这一页是 {W}，{Z}。",
    "嗯？这个是什么呀，{W}，{Z}！",
    "快看快看，{W}，{Z}。",
]

RESPONSES = [
    "对啦，就是它！",
    "哇，你找到了！",
    "嗯嗯，真棒。",
    "哈哈，对对对。",
    "好厉害，指对啦。",
    "嗯，记住啦。",
]

CLOSINGS = {
    "animal": [
        ["好啦，读完啦。下次看到{Z}，我们再学它的叫声。"],
        ["这本读完咯。等会儿玩的时候，你学一声{Z}的叫给我听，好不好？"],
    ],
    "color": [
        ["合上书，我们在屋里找一找{Z}，看看藏在哪儿。", "[起身一起找一圈]"],
        ["读完啦。等会儿穿衣服的时候，我们找一找{Z}的颜色。"],
    ],
    "concept": [
        ["好啦，我们把玩具拿出来，真玩一次，边玩边说。"],
        ["读完咯。我们躲猫猫的时候，再把这些词说一遍。"],
    ],
    "daily": [
        ["读完啦，我们到地毯上动一动，像书里一样。", "[站起来活动一下]"],
        ["好啦，这本读完。等会儿玩球的时候，我们再说一遍{Z}。"],
    ],
    "food": [
        ["读完啦，等会儿吃东西的时候，我们再说一遍{Z}。"],
        ["好啦，合上书。等会儿看到真的{Z}，你指给我看哦。"],
    ],
    "home": [
        ["这本书里的东西家里都有，我们去摸一摸真的{Z}。", "[牵着手去找一找]"],
        ["读完啦。下次走到{Z}旁边，我们再说一遍它的名字。"],
    ],
    "place": [
        ["好啦，下次出门，我们看看路上有没有{Z}。"],
        ["读完咯。出门的时候，你帮我找一找{Z}，好不好？"],
    ],
    "school": [
        ["好啦，把书放好，明天我们再读一遍。"],
        ["读完啦。等会儿收拾东西的时候，我们再说一遍{Z}。"],
    ],
    "season": [
        ["我们看看窗外，今天有没有{Z}。", "[走到窗边看一看]"],
        ["好啦，读完咯。等天气对上的那天，我们再把这本翻出来。"],
    ],
}

GOALS = {
    "animal": "这本练认动物，{Z}，听到名字能指图、能学叫。",
    "color": "这本练认词，{Z}，听到能指图，能在屋里找出来。",
    "concept": "这本练位置和大小，{Z}，边读边做动作体会。",
    "daily": "这本练动作和物品，{Z}，听到能跟着做出来。",
    "food": "这本练吃的东西，{Z}，看到实物能对上号。",
    "home": "这本练家里的人和物，{Z}，在生活里能指认。",
    "place": "这本练外面的地方和车，{Z}，出门能指认。",
    "school": "这本练学校里的东西，{Z}，先混耳熟、能指图。",
    "season": "这本练季节里的东西，{Z}，跟窗外对着认。",
}

WATCHES = {
    "animal": ["看孩子会不会自己学叫、主动指下一只，指对两只以上算到位。",
               "看孩子听到动物名字会不会去指图，指对算到位。"],
    "color": ["看孩子能不能在屋里找出对应的东西，指对一次算到位。",
              "看孩子听到词会不会指图或指实物，指对算到位。"],
    "concept": ["看孩子会不会跟着做动作，位置做对了算到位。",
                "看孩子听到词会不会自己挪位置，挪对算到位。"],
    "daily": ["看孩子会不会跟着动起来，做出动作算到位。",
              "看孩子听到词会不会指图或做动作，做出算到位。"],
    "food": ["看孩子会不会张嘴假装吃，认得吃的东西算到位。",
             "看孩子看到实物会不会指、会不会看你，指对算到位。"],
    "home": ["看孩子能不能在家里指出真的东西，指对算到位。",
             "看孩子听到词会不会往实物那边看，指认一次算到位。"],
    "place": ["看孩子出门时会不会指着实物看，指认一次算到位。",
              "看孩子听到词会不会指图，指对算到位。"],
    "school": ["看孩子能不能指对文具和书的部位，指对算到位。",
               "看孩子听到词会不会指图，指对算到位。"],
    "season": ["看孩子会不会指窗外对应的东西，指对算到位。",
               "看孩子听到词会不会指图或看窗外，指对算到位。"],
}


def interaction(book, entry, kind, count_act_used=False):
    """返回 (台词或 None, 动作行或 None)。"""
    word, zh = entry["word"], entry["zh"]
    if kind == "sound":
        s = SOUNDS.get(word.lower()) or SOUNDS[base_form(word)]
        return f"它怎么叫呀？我们一起学，{s}！", None
    if kind == "count":
        act = None if count_act_used else "[掰着宝宝的手指数一遍]"
        return f"伸出小手，我们一起数，{word}。", act
    if kind == "color":
        return f"我们找一找，屋里哪里有{zh}？", "[环顾四周，一起找一找]"
    if kind == "body":
        return f"摸摸你自己的{zh}，对，就是这里。", None
    if kind == "do":
        return f"我们也来试一次，{word}！", "[跟着做一遍这个动作]"
    if kind == "eat":
        return f"张嘴，啊——呜，假装吃一口{zh}。", "[做咬一口的动作]"
    if kind == "phrase":
        return "你指一指，它在哪里呀？", PHRASE_ACTIONS[word.lower()]
    return f"宝宝，指一指，{zh}在哪里呀？", None


def word_block(book, entry, pos, count_act_used=False):
    """一个词的台词组。tier 1 三行，tier 2 两行。"""
    word, zh, tier = entry["word"], entry["zh"], entry["tier"]
    kind = classify(book, entry)
    lines = []
    if not zh:
        lines.append(f"这个念 {word}，跟我一起说，{word}。")
    else:
        frame = MAIN_FRAMES[pos % len(MAIN_FRAMES)]
        lines.append(frame.format(W=word, Z=zh))
    say, act = interaction(book, entry, kind, count_act_used)
    if say:
        lines.append(say)
    if act:
        lines.append(act)
    if tier == 1:
        if pos % 2 == 0:
            lines.append(RESPONSES[pos % len(RESPONSES)])
        else:
            lines.append(f"你也说一遍，{word}。")
    return lines


def gen_book(book, theme_aux, theme_counter):
    words = book["words"]
    # 开场，同一主题内步长 5 轮换 8 种句式，不会连续重复
    pat = (theme_counter * 5 + 2) % len(OPENINGS)
    opening = [line.format(T=book["title_zh"]) for line in OPENINGS[pat]]

    body = []
    blocks = []
    count_act_used = False
    for pos, entry in enumerate(words):
        blk = word_block(book, entry, pos, count_act_used)
        if any("掰着宝宝的手指" in line for line in blk):
            count_act_used = True
        blocks.append(blk)
        body.extend(blk)

    first_zh = next((w["zh"] for w in words if w["zh"]), book["theme_zh"])
    closers = CLOSINGS[book["theme"]]
    closing = [line.format(Z=first_zh)
               for line in closers[theme_counter % len(closers)]]

    tier1_zh = [w["zh"] for w in words if w["tier"] == 1 and w["zh"]][:3]
    goal = GOALS[book["theme"]].format(Z="、".join(tier1_zh) or book["theme_zh"])
    prep = f"道具：{theme_aux['props']}；场景：{theme_aux['scene']}"
    watch = WATCHES[book["theme"]][theme_counter % 2]

    return {
        "id": book["id"],
        "title": book["title"],
        "goal": goal,
        "prep": prep,
        "watch": watch,
        "script": opening + body + closing,
        "_opening_pat": pat,
        "_blocks": blocks,
    }


# ---------- 逐本校对 ----------

EN_TOKEN = re.compile(r"[A-Za-z]+")


def proofread(book, item):
    errs = []
    words = book["words"]
    lines = item["script"]

    # 英文只能是本书词表的词（按拆词比对），书名本身的词也算书里的
    allowed = set()
    for w in words:
        allowed.update(EN_TOKEN.findall(w["word"].lower()))
    allowed.update(EN_TOKEN.findall(book["title"].lower()))
    allowed.update(EN_TOKEN.findall(book["title_zh"].lower()))
    for line in lines:
        for tok in EN_TOKEN.findall(line):
            if tok.lower() not in allowed:
                errs.append(f"{book['id']} 台词出现书外英文词 {tok}：{line}")

    # 每个词，原词和原中文必须同句出现
    for entry in words:
        hit = [ln for ln in lines if entry["word"] in ln]
        if not hit:
            errs.append(f"{book['id']} 词 {entry['word']} 没进台词")
        elif entry["zh"] and not any(entry["zh"] in ln for ln in hit):
            errs.append(f"{book['id']} 词 {entry['word']} 的中文 {entry['zh']} 没对上")

    # tier 不许错位：tier 1 的块必须带回应行，tier 2 的块不许带
    for entry, blk in zip(words, item["_blocks"]):
        has_reply = any(
            ln in RESPONSES or ln.startswith("你也说一遍") for ln in blk)
        if entry["tier"] == 1 and not has_reply:
            errs.append(f"{book['id']} 词 {entry['word']} 是 tier 1 却没有回应行")
        if entry["tier"] == 2 and has_reply:
            errs.append(f"{book['id']} 词 {entry['word']} 是 tier 2 却混进回应行")
        if len(blk) < 2:
            errs.append(f"{book['id']} 词 {entry['word']} 的块只有 {len(blk)} 行")
    return errs


def main():
    books = json.loads(BOOKS.read_text(encoding="utf-8"))
    themes = json.loads(THEMES.read_text(encoding="utf-8"))

    items = []
    errors = []
    theme_counters = {}
    theme_last_pats = {}
    for book in books:
        theme = book["theme"]
        counter = theme_counters.get(theme, 0)
        theme_counters[theme] = counter + 1
        item = gen_book(book, themes[theme], counter)

        # 开场轮换，同主题不许连续三本同句式
        pats = theme_last_pats.setdefault(theme, [])
        pats.append(item["_opening_pat"])
        if len(pats) >= 3 and pats[-1] == pats[-2] == pats[-3]:
            errors.append(f"{book['id']} 开场句式在主题 {theme} 内连续三本相同")

        errors.extend(proofread(book, item))
        item.pop("_opening_pat")
        item.pop("_blocks")
        items.append(item)

    if errors:
        print(f"FAIL 校对不过 {len(errors)} 项：")
        for e in errors[:30]:
            print(f"  - {e}")
        return 1

    OUT.write_text(json.dumps(items, ensure_ascii=False, indent=1),
                   encoding="utf-8")
    total = sum(len(it["script"]) for it in items)
    print(f"scripts: {len(items)} 本，台词总段数 {total}")
    print(f"已写入 {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
