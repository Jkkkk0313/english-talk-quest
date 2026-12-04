"""程序入口：菜单循环 + 功能分发。

启动链路：
    main() -> storage.load_save() 读存档
           -> content.load_scenes() 读场景
           -> 循环 show_main_menu()，按用户选择调用
              start_practice() / show_scene_list() / show_scoreboard() /
              show_leaderboard() / ai_free_talk() / show_help()
退出：输入 0、输入流结束或 Ctrl+C 时返回 0，程序正常退出。
"""

import sys

# 兼容 PyCharm / Windows GBK 控制台：编码不了的字符（如 emoji）降级成 ?，避免 UnicodeEncodeError。
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(errors="replace")
    except (AttributeError, ValueError):
        pass

import ai_coach
import content
import game
import storage
import ui
from constants import (
    AI_MAX_TURNS,
    APP_NAME,
    APP_NAME_EN,
    DEFAULT_DIFFICULTY,
    DIFFICULTIES,
    MODE_CHOICE,
    MODE_NAMES,
    PASS_RATE,
    VERSION,
)


def main():
    save_data = storage.load_save()
    scenes = content.load_scenes()
    if not scenes:
        print("没有可用场景，程序退出。请检查 scenes.json 是否存在且格式正确。")
        return 1

    print(f"\n  {APP_NAME} {APP_NAME_EN} 正在启动…… 版本 v{VERSION}")
    storage.append_log("程序启动", f"版本 {VERSION}，已解锁 {len(save_data['unlocked'])} 个场景")

    while True:
        show_main_menu(save_data, scenes)
        try:
            choice = input("  请选择功能（0-6，h=帮助）：").strip().lower()
        except EOFError:
            print("\n  输入流已结束，程序退出。")
            return 0

        if choice == "1":
            start_practice(scenes, save_data)
        elif choice == "2":
            show_scene_list(scenes, save_data)
        elif choice == "3":
            show_scoreboard(scenes, save_data)
        elif choice == "4":
            show_leaderboard()
        elif choice == "5":
            ai_free_talk(scenes, save_data)
        elif choice == "6" or choice == "h":
            show_help()
        elif choice in ("0", "q"):
            storage.append_log("退出程序", f"总场次 {save_data['total_rounds']}")
            print("  进度已保存，再见！See you next time!")
            return 0
        else:
            print(ui.color("  请输入 0-6 之间的数字（h 查看帮助）。", "red"))


def show_main_menu(save_data, scenes):
    """主菜单：显示版本号、进度概览与功能列表。"""
    print()
    ui.title(f"{APP_NAME}  {APP_NAME_EN}  v{VERSION}")
    unlocked = len(save_data["unlocked"])
    print(f"  场景进度：已解锁 {unlocked}/{len(scenes)}　总练习场次：{save_data['total_rounds']}")
    if save_data["last_played"]:
        print(f"  上次练习：{save_data['last_played']}")
    print()
    print("  1. 开始练习")
    print("  2. 查看场景与解锁进度")
    print("  3. 查看成绩")
    print("  4. 查看排行榜")
    print("  5. AI 陪练（角色扮演对话，需配置 API Key）")
    print("  6. 玩法说明")
    print("  0. 退出")
    print()


def start_practice(scenes, save_data):
    """选场景 -> 选难度与模式 -> 开局 -> 结算 -> 存档 -> 可重开。"""
    scene = choose_scene(scenes, save_data)
    if scene is None:
        return
    difficulty = choose_difficulty()
    mode = choose_mode()

    while True:
        result = game.play_scene(scene, difficulty, mode)
        if result is None:
            return

        rate = game.show_result(result)
        new_scene = storage.record_result(save_data, scenes, result)
        storage.add_leaderboard_entry(result, result["difficulty_name"])
        storage.append_log(
            "本局结算",
            f"{scene['name']} {result['score']}/{result['max_score']} "
            f"难度 {result['difficulty_name']} 模式 {result['mode_name']}",
        )

        print(f"  该场景最高分：{save_data['best_scores'].get(scene['id'], 0)}")
        if new_scene:
            print(ui.color(f"  🎉 解锁新场景：{new_scene['name']}（{new_scene['name_en']}）", "green"))
        if rate >= 0.95:
            print(ui.color("  🏆 满分表现，已记入排行榜。", "green"))
        print()

        if ai_coach.is_available():
            offer_ai_review(scene, result)

        try:
            again = input("  输入 r 重开本场景（难度与模式不变），其他键返回主菜单：").strip().lower()
        except EOFError:
            return
        if again != "r":
            return
        storage.append_log("重新开始", scene["name"])


def choose_scene(scenes, save_data):
    """让玩家从已解锁的场景里挑一个，返回场景字典或 None。"""
    unlocked = [scene for scene in scenes if scene["id"] in save_data["unlocked"]]
    if not unlocked:
        print(ui.color("  没有已解锁的场景，请检查存档。", "red"))
        return None

    print()
    ui.hr("·")
    print("  可选场景：")
    for index, scene in enumerate(unlocked, start=1):
        best = save_data["best_scores"].get(scene["id"], 0)
        name = ui.pad(f"{scene['icon']} {scene['name']}", 16)
        print(f"   {index}. {name} 难度 {scene['level']}  最高分 {best}")
    print("   0. 返回主菜单")
    print()

    while True:
        try:
            raw = input("  输入场景序号（回车=第 1 个）：").strip()
        except EOFError:
            return None
        if raw == "":
            return unlocked[0]
        try:
            number = int(raw)
        except ValueError:
            print(ui.color("  请输入数字序号。", "red"))
            continue
        if number == 0:
            return None
        if 1 <= number <= len(unlocked):
            return unlocked[number - 1]
        print(ui.color(f"  序号需在 1-{len(unlocked)} 之间。", "red"))


def choose_difficulty():
    """选择难度档位，返回档位键；非法输入回到默认档。"""
    print("  选择难度：")
    for key, config in DIFFICULTIES.items():
        hint = "可用中文提示" if config["show_hint"] else "无提示"
        print(f"   {key}. {config['name']}（{config['option_count']} 个选项，{config['lives']} 次机会，{hint}）")
    while True:
        try:
            raw = input(f"  难度 1-3（回车 = {DIFFICULTIES[DEFAULT_DIFFICULTY]['name']}）：").strip()
        except EOFError:
            return DEFAULT_DIFFICULTY
        if raw == "":
            return DEFAULT_DIFFICULTY
        if raw in DIFFICULTIES:
            return raw
        print(ui.color("  请输入 1、2 或 3。", "red"))


def choose_mode():
    """选择练习模式：选项模式 / 自由输入模式。"""
    print("  选择模式：1. 选项模式（从备选回应中挑选）　2. 自由输入模式（自己写英文，程序纠错）")
    while True:
        try:
            raw = input("  模式 1-2（回车 = 选项模式）：").strip()
        except EOFError:
            return MODE_CHOICE
        if raw == "" or raw == "1":
            return MODE_CHOICE
        if raw == "2":
            return "typing"
        print(ui.color("  请输入 1 或 2。", "red"))


def show_scene_list(scenes, save_data):
    """场景总览：锁定状态、难度、最高分。"""
    print()
    ui.hr("·")
    print("  场景列表")
    for scene in scenes:
        name = ui.pad(f"{scene['icon']} {scene['name']}", 16)
        if scene["id"] in save_data["unlocked"]:
            status = f"最高分 {save_data['best_scores'].get(scene['id'], 0)}"
        else:
            status = ui.color("未解锁", "grey")
        print(f"   {name} 难度 {scene['level']}   {status}")
    print()
    print(ui.color("  提示：单局得分率达到 60% 即可解锁下一个场景。", "grey"))
    print()


def show_scoreboard(scenes, save_data):
    """成绩页：总场次、总得分、各场景最佳。"""
    print()
    ui.hr("·")
    print("  成绩单")
    total_best = sum(save_data["best_scores"].values())
    print(f"  总练习场次：{save_data['total_rounds']}")
    print(f"  各场景最高分合计：{total_best}")
    print(f"  上次练习：{save_data['last_played'] or '暂无记录'}")
    print()
    for scene in scenes:
        best = save_data["best_scores"].get(scene["id"])
        if best is None:
            continue
        full = sum(max(option["score"] for option in turn["options"]) for turn in scene["turns"])
        rate = best / full if full else 0
        print(f"   {ui.pad(scene['name'], 12)}{best:>3} / {full:<3} {game.rating_stars(rate)}")
    if not save_data["best_scores"]:
        print("  还没有成绩，先去练一局吧。")
    print()


def show_leaderboard():
    """排行榜：按得分率取前 5 条。"""
    entries = storage.load_leaderboard()
    print()
    ui.hr("·")
    print("  本地排行榜（按得分率排序，取前 5）")
    if not entries:
        print("  还没有记录，打一局就会出现在这里。")
    else:
        for index, entry in enumerate(entries, start=1):
            print(
                f"   {index}. {ui.pad(entry['scene'], 14)}"
                f"{entry['score']:>3}/{entry['max_score']:<3} "
                f"{entry['rate'] * 100:>5.0f}%  {entry['difficulty']}·{entry['mode']}  {entry['time']}"
            )
    print()


def ai_free_talk(scenes, save_data):
    """AI 角色扮演陪练：模型以 NPC 身份与玩家自由对话。"""
    if not ai_coach.is_available():
        print()
        print(ui.color("  未检测到 ARK_API_KEY，AI 陪练不可用。", "yellow"))
        print("  配置方法：set ARK_API_KEY=你的密钥，再 set ARK_MODEL=你的推理接入点 ID。")
        print("  不配置也不影响离线玩法。")
        print()
        return

    scene = choose_scene(scenes, save_data)
    if scene is None:
        return

    print()
    ui.hr("·")
    print(f"  AI 陪练：{scene['name']}（对话对象 {scene['npc']}）")
    print("  直接用英文聊，最多 8 轮，输入 q 结束。")
    ui.hr("·")
    history = []
    for _ in range(AI_MAX_TURNS):
        try:
            raw = input("  你：").strip()
        except EOFError:
            break
        if raw.lower() in ("q", "quit", "exit", ""):
            break
        history.append({"role": "user", "content": raw})
        reply = ai_coach.roleplay_reply(scene, history)
        if reply is None:
            break
        print("  " + ui.color(f"{scene['npc']}：", "cyan") + reply)
        history.append({"role": "assistant", "content": reply})
    storage.append_log("AI 陪练", f"{scene['name']} 共 {len(history) // 2} 轮")
    print()


def offer_ai_review(scene, result):
    """结算后可选：让 AI 点评本局最薄弱的一句。"""
    records = result.get("records") or []
    if not records:
        return
    worst = min(records, key=lambda item: item["score"])
    try:
        raw = input("  输入 a 让 AI 助教点评本局最需要改进的一句（其他键跳过）：").strip().lower()
    except EOFError:
        return
    if raw != "a":
        return
    review = ai_coach.review_answer(scene["name"], worst["npc"], worst["answer"], worst["best"])
    if review:
        print()
        print(ui.color("  AI 点评：", "cyan") + review)
        print()


def show_help():
    """玩法说明与操作一览（h 随时可调）。"""
    print()
    ui.hr("·")
    print("  玩法说明")
    print("  1) 每局是一个真实场景（咖啡店、机场、酒店……），NPC 会先开口。")
    print("  2) 选项模式：从备选回应里挑一句；自由输入模式：自己写英文，程序会纠错。")
    print("  3) 按贴合度计 10 / 7 / 3 / 0 分；选到 0 分扣一次机会，机会用完本局结束。")
    print("  4) 单局得分率 ≥ 60% 视为通关，解锁下一个场景。")
    print("  5) 难度 1-3：选项数量、机会数、能否看提示都会变化。")
    print("  6) 输入 h 看提示，输入 q 中途退出，结算后输入 r 可重开本场景。")
    print("  7) 成绩存在 save.json，排行榜存在 leaderboard.json，操作日志写到 app.log。")
    print()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\n  已中断，进度已保存。")
        sys.exit(0)