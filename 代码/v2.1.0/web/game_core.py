"""Web 版核心规则：与 CLI 版共用 scenes.json、grammar.py 和 constants.py。

这一层只做纯函数计算，不碰文件、不碰 HTTP，方便单独测试。
"""

import difflib
import random

import constants
import grammar


def pick_options(turn, count):
    """按难度取前 N 个高分选项并打乱顺序。"""
    count = max(2, min(count, len(turn["options"])))
    ranked = sorted(turn["options"], key=lambda item: item["score"], reverse=True)[:count]
    random.shuffle(ranked)
    return [{"text": item["text"]} for item in ranked], ranked


def judge_choice(options, index):
    """选项模式判分，options 为 pick_options 返回的原始选项列表。"""
    if index < 0 or index >= len(options):
        return None
    option = options[index]
    best = max(options, key=lambda item: item["score"])
    return {
        "score": option["score"],
        "comment": option["comment"],
        "best": best["text"],
        "answer": option["text"],
    }


def judge_typing(turn, text):
    """自由输入判分：相似度 + 关键词 + 语法扣分。"""
    best_option = max(turn["options"], key=lambda item: item["score"])
    reference = best_option["text"]
    lowered = text.lower()
    similarity = difflib.SequenceMatcher(None, lowered, reference.lower()).ratio()
    hits = sum(1 for keyword in turn["keywords"] if keyword.lower() in lowered)

    if similarity >= 0.7:
        base, comment = constants.SCORE_BEST, "表达与参考说法高度接近，可以直接用到真实场景里。"
    elif hits >= 2:
        base, comment = constants.SCORE_GOOD, "关键信息都说到了，再打磨一下用词会更地道。"
    elif hits == 1 or similarity >= 0.35:
        base, comment = constants.SCORE_WEAK, "部分信息对得上，但表达和场景要求还有距离。"
    else:
        base, comment = constants.SCORE_BAD, "没抓住本轮的关键信息，先看看参考说法再试。"

    issues = grammar.check(text)
    penalty = min(len(issues), 3)
    score = max(0, base - penalty)
    if penalty:
        comment += f"（{penalty} 处语法问题，扣 {penalty} 分）"

    return {
        "score": score,
        "comment": comment,
        "best": reference,
        "answer": text,
        "issues": [{"wrong": wrong, "right": right, "explain": explain} for wrong, right, explain in issues],
    }


def rating_stars(rate):
    if rate >= 0.95:
        return 5
    if rate >= 0.8:
        return 4
    if rate >= 0.65:
        return 3
    if rate >= 0.45:
        return 2
    return 1


def difficulty_config(key):
    return constants.DIFFICULTIES.get(key, constants.DIFFICULTIES[constants.DEFAULT_DIFFICULTY])