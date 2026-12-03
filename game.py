"""核心玩法模块。

一轮 = NPC 说一句 + 玩家作答（选项模式：挑一句；自由输入模式：自己写英文）。
四个备选回应按"贴合场景、礼貌程度、语法准确"分别计 10 / 7 / 3 / 0 分；
选中 0 分扣一次机会，机会耗尽本局提前结束。

v1.1 新增：难度档位（选项数量/机会数/提示开关）、自由输入模式、
逐句语法纠错、连击统计。
"""

import difflib
import random

import grammar
import ui
from constants import (
    DIFFICULTIES,
    MODE_NAMES,
    OPTION_LETTERS,
    PASS_RATE,
    SCORE_BAD,
    SCORE_BEST,
    SCORE_GOOD,
    SCORE_WEAK,
)


def play_scene(scene, difficulty_key, mode):
    """跑完一个场景，返回本局结果字典；玩家中途输入 q 则返回 None。"""
    config = DIFFICULTIES[difficulty_key]
    _show_scene_intro(scene, config, mode)

    lives = config["lives"]
    total_score = 0
    max_score = 0
    combo = 0
    best_combo = 0
    records = []

    for index, turn in enumerate(scene["turns"], start=1):
        show_npc(turn, index, len(scene["turns"]))
        if mode == "typing":
            outcome = play_typing_turn(turn, config)
        else:
            outcome = play_choice_turn(turn, config)
        if outcome is None:
            print(ui.color("  已退出本局，本局成绩不计入存档。", "grey"))
            return None

        score, comment, best_text, answer = outcome
        show_feedback(score, comment, best_text)

        total_score += score
        max_score += max(option["score"] for option in turn["options"])
        records.append(
            {
                "turn": index,
                "npc": turn["npc"],
                "score": score,
                "answer": answer,
                "best": best_text,
            }
        )

        if score >= SCORE_BEST:
            combo += 1
            best_combo = max(best_combo, combo)
        else:
            combo = 0

        if score == SCORE_BAD:
            lives -= 1
            if lives > 0:
                print(ui.color(f"  还剩 {lives} 次机会。", "yellow"))
            else:
                print(ui.color("  机会用完，本局提前结束。", "red"))
                break
        print()

    return {
        "scene_id": scene["id"],
        "scene_name": scene["name"],
        "score": total_score,
        "max_score": max_score,
        "records": records,
        "lives_left": lives,
        "best_combo": best_combo,
        "mode": mode,
        "mode_name": MODE_NAMES.get(mode, mode),
        "difficulty": difficulty_key,
        "difficulty_name": config["name"],
    }


def _show_scene_intro(scene, config, mode):
    ui.title(f"{scene['icon']}  {scene['name']}  ·  {scene['name_en']}")
    print(ui.wrap("情境：" + scene["setting"]))
    print(ui.wrap("目标：" + scene["goal"]))
    print(
        f"  对话对象：{scene['npc']}　难度：{config['name']}　模式：{MODE_NAMES.get(mode, mode)}"
    )
    tip = "随时输入 h 看提示，输入 q 退出本局。" if config["show_hint"] else "挑战模式不给提示，凭语感作答；输入 q 可退出。"
    print(ui.color("  小贴士：" + tip, "grey"))
    print()


def show_npc(turn, index, total):
    """打印当前轮次与 NPC 台词。"""
    print(ui.color(f"  第 {index}/{total} 轮", "grey"))
    print("  " + ui.color("NPC：", "cyan"))
    print(ui.wrap(turn["npc"], indent="    "))


def pick_options(turn, count):
    """按难度取前 N 个高分选项并打乱顺序，让每局选项位置不固定。"""
    count = max(2, min(count, len(turn["options"])))
    ranked = sorted(turn["options"], key=lambda option: option["score"], reverse=True)[:count]
    random.shuffle(ranked)
    return ranked


def render_options(options):
    """打印选项列表，字母与选项一一对应。"""
    print()
    for letter, option in zip(OPTION_LETTERS, options):
        print(f"   {letter}. {option['text']}")
    print()


def read_action(count, label="你的回应"):
    """读取玩家输入：返回选项下标（int），或 'h' / 'q'。

    非法输入（空、乱敲、越界字母）只提示重输，不会崩溃。
    """
    letters = "/".join(OPTION_LETTERS[:count])
    valid = OPTION_LETTERS[:count]
    while True:
        try:
            raw = input(f"  {label} {letters}（h=提示，q=退出）：").strip().upper()
        except EOFError:
            raise
        if raw == "":
            print(ui.color("  输入不能为空，请输入选项字母。", "red"))
            continue
        if raw in ("H", "Q"):
            return raw.lower()
        if raw in valid:
            return valid.index(raw)
        print(ui.color(f"  只能输入 {letters} 中的一个字母。", "red"))


def play_choice_turn(turn, config):
    """选项模式的一轮：显示选项 -> 读输入 -> 判分。返回 (分数, 点评, 参考说法)。"""
    options = pick_options(turn, config["option_count"])
    render_options(options)
    while True:
        action = read_action(len(options))
        if action == "q":
            return None
        if action == "h":
            if config["show_hint"]:
                print(ui.color("  💡 提示：" + turn["hint"], "yellow"))
            else:
                print(ui.color("  挑战模式下不提供提示，请相信自己的语感。", "yellow"))
            continue
        return judge_choice(options, action)


def play_typing_turn(turn, config):
    """自由输入模式的一轮：读英文 -> 纠错 -> 判分。返回 (分数, 点评, 参考说法)。"""
    print(ui.color("  请用英文写出你的回应（h=提示，q=退出）：", "grey"))
    while True:
        try:
            raw = input("  你说：").strip()
        except EOFError:
            raise
        if raw.lower() == "q":
            return None
        if raw.lower() == "h":
            if config["show_hint"]:
                print(ui.color("  💡 提示：" + turn["hint"], "yellow"))
            else:
                print(ui.color("  挑战模式下不提供提示，请相信自己的语感。", "yellow"))
            continue
        if not raw:
            print(ui.color("  不能提交空内容。", "red"))
            continue
        if grammar.has_chinese(raw):
            print(ui.color("  这一轮请用英文作答。", "red"))
            continue
        break

    issues = grammar.check(raw)
    score, comment, best_text = judge_typing(turn, raw, issues)
    if issues:
        print(ui.color("  ✎ 语法检查：", "yellow"))
        for wrong, right, explain in issues:
            print(f"     · {wrong} → {right}　{explain}")
    return score, comment, best_text, raw


def judge_choice(options, index):
    """选项模式判分：直接取选项自带的分数，返回 (分数, 点评, 参考说法, 玩家原句)。"""
    option = options[index]
    best = max(options, key=lambda item: item["score"])
    return option["score"], option["comment"], best["text"], option["text"]


def judge_typing(turn, text, issues):
    """自由输入判分：先看与参考说法的相似度，再看关键词覆盖，最后按语法问题扣分。"""
    best_option = max(turn["options"], key=lambda item: item["score"])
    reference = best_option["text"]
    lowered = text.lower()
    similarity = difflib.SequenceMatcher(None, lowered, reference.lower()).ratio()
    hits = sum(1 for keyword in turn["keywords"] if keyword.lower() in lowered)

    if similarity >= 0.7:
        base, comment = SCORE_BEST, "表达与参考说法高度接近，可以直接用到真实场景里。"
    elif hits >= 2:
        base, comment = SCORE_GOOD, "关键信息都说到了，再打磨一下用词会更地道。"
    elif hits == 1 or similarity >= 0.35:
        base, comment = SCORE_WEAK, "部分信息对得上，但表达和场景要求还有距离。"
    else:
        base, comment = SCORE_BAD, "没抓住本轮的关键信息，先看看参考说法再试。"

    penalty = min(len(issues), 3)
    score = max(0, base - penalty)
    if penalty:
        comment += f"（{penalty} 处语法问题，扣 {penalty} 分）"
    return score, comment, reference


def show_feedback(score, comment, best_text):
    """打印判分结果：分数 + 点评 + 参考说法。"""
    if score >= SCORE_BEST:
        head = ui.color(f"  ✔ 很地道！ +{score} 分", "green")
    elif score >= SCORE_GOOD:
        head = ui.color(f"  ○ 能沟通，但可以更好。 +{score} 分", "yellow")
    elif score >= SCORE_WEAK:
        head = ui.color(f"  △ 容易造成误会。 +{score} 分", "yellow")
    else:
        head = ui.color(f"  ✘ 答非所问。 +{score} 分", "red")
    print(head)
    print(ui.wrap("点评：" + comment, indent="    "))
    if score < SCORE_BEST:
        print(ui.wrap("参考说法：" + best_text, indent="    "))


def rating_stars(rate):
    """把得分率换算成五星评级。"""
    if rate >= 0.95:
        return "★★★★★"
    if rate >= 0.8:
        return "★★★★☆"
    if rate >= 0.65:
        return "★★★☆☆"
    if rate >= 0.45:
        return "★★☆☆☆"
    return "★☆☆☆☆"


def show_result(result):
    """本局结算面板。"""
    rate = result["score"] / result["max_score"] if result["max_score"] else 0
    ui.hr()
    print("  本局结算")
    print(f"  场景：{result['scene_name']}　难度：{result['difficulty_name']}　模式：{result['mode_name']}")
    print(f"  得分：{result['score']} / {result['max_score']}（得分率 {rate:.0%}）")
    print(f"  评级：{rating_stars(rate)}　最高连击：{result['best_combo']}")
    if rate >= PASS_RATE:
        print(ui.color("  结论：通关！", "green"))
    else:
        print(ui.color("  结论：未达通关线（60%），建议再练一次。", "yellow"))
    ui.hr()
    return rate