"""核心玩法模块。

一轮 = NPC 说一句 + 玩家从若干回应中选一个。
四个回应按"是否贴合场景、是否礼貌、语法是否准确"分别计 10 / 7 / 3 / 0 分；
选中 0 分扣一次机会，机会耗尽本局提前结束。
"""

import ui
from constants import MAX_LIVES, OPTION_LETTERS, PASS_RATE


def play_scene(scene):
    """跑完一个场景，返回本局结果字典；玩家中途输入 q 则返回 None。"""
    _show_scene_intro(scene)

    lives = MAX_LIVES
    total_score = 0
    max_score = 0
    records = []

    for index, turn in enumerate(scene["turns"], start=1):
        show_npc(turn, index, len(scene["turns"]))
        choice = read_choice(len(turn["options"]))

        while choice == "h":  # 看提示不扣分，也不消耗机会
            print(ui.color("  💡 提示：" + turn["hint"], "yellow"))
            choice = read_choice(len(turn["options"]))

        if choice == "q":
            print(ui.color("  已退出本局，本局成绩不计入存档。", "grey"))
            return None

        score, comment, best_text = judge_choice(turn, choice)
        show_feedback(score, comment, best_text)

        total_score += score
        max_score += max(option["score"] for option in turn["options"])
        records.append(
            {
                "turn": index,
                "npc": turn["npc"],
                "chosen": turn["options"][choice]["text"],
                "score": score,
            }
        )

        if score == 0:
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
    }


def _show_scene_intro(scene):
    ui.title(f"{scene['icon']}  {scene['name']}  ·  {scene['name_en']}")
    print(ui.wrap("情境：" + scene["setting"]))
    print(ui.wrap("目标：" + scene["goal"]))
    print(f"  对话对象：{scene['npc']}　难度：{scene['level']}")
    print(ui.color("  小贴士：随时输入 h 看提示，输入 q 退出本局。", "grey"))
    print()


def show_npc(turn, index, total):
    """打印当前轮次与 NPC 台词。"""
    print(ui.color(f"  第 {index}/{total} 轮", "grey"))
    print("  " + ui.color(f"{'NPC'}：", "cyan"))
    print(ui.wrap(turn["npc"], indent="    "))
    render_options(turn["options"])


def render_options(options):
    """打印选项列表，字母与选项一一对应。"""
    print()
    for letter, option in zip(OPTION_LETTERS, options):
        print(f"   {letter}. {option['text']}")
    print()


def read_choice(count):
    """读取玩家输入：返回选项下标（int），或 'h' / 'q' 两个控制指令。

    非法输入（空、乱敲、超出范围的字母）不会让程序崩溃，只会提示重输。
    """
    letters = "/".join(OPTION_LETTERS[:count])
    valid = OPTION_LETTERS[:count]
    while True:
        try:
            raw = input(f"  你的回应 {letters}（h=提示，q=退出）：").strip().upper()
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


def judge_choice(turn, choice):
    """按选项自带的分数判分，返回 (得分, 点评, 最佳说法)。"""
    option = turn["options"][choice]
    best = max(turn["options"], key=lambda item: item["score"])
    return option["score"], option["comment"], best["text"]


def show_feedback(score, comment, best_text):
    """打印判分结果：分数 + 点评 + 参考说法。"""
    if score >= 10:
        head = ui.color(f"  ✔ 很地道！ +{score} 分", "green")
    elif score >= 7:
        head = ui.color(f"  ○ 能沟通，但可以更好。 +{score} 分", "yellow")
    elif score >= 3:
        head = ui.color(f"  △ 容易造成误会。 +{score} 分", "yellow")
    else:
        head = ui.color(f"  ✘ 答非所问。 +{score} 分", "red")
    print(head)
    print(ui.wrap("点评：" + comment, indent="    "))
    if score < 10:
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
    print(f"  场景：{result['scene_name']}")
    print(f"  得分：{result['score']} / {result['max_score']}（得分率 {rate:.0%}）")
    print(f"  评级：{rating_stars(rate)}")
    if rate >= PASS_RATE:
        print(ui.color("  结论：通关！", "green"))
    else:
        print(ui.color("  结论：未达通关线（60%），建议再练一次。", "yellow"))
    ui.hr()