"""程序入口：菜单循环 + 功能分发。

启动链路：main() -> storage.load_save() 读存档
                    -> content.load_scenes() 读场景
                    -> 循环 show_main_menu()，按用户选择调用
                       start_practice() / show_scene_list() / show_scoreboard() / show_help()
退出：用户输入 0（或输入流结束、Ctrl+C）时返回 0，程序正常退出。
"""

import sys

# 兼容 PyCharm / Windows GBK 控制台：编码不了的字符（如 emoji）降级成 ?，避免 UnicodeEncodeError。
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(errors="replace")
    except (AttributeError, ValueError):
        pass

import content
import game
import storage
import ui
from constants import APP_NAME, APP_NAME_EN, VERSION


def main():
    save_data = storage.load_save()
    scenes = content.load_scenes()
    if not scenes:
        print("没有可用场景，程序退出。请检查 scenes.json 是否存在且格式正确。")
        return 1

    while True:
        show_main_menu(save_data, scenes)
        try:
            choice = input("  请选择功能（0-4）：").strip()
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
            show_help()
        elif choice in ("0", "q", "Q"):
            print("  进度已保存，再见！See you next time!")
            return 0
        else:
            print(ui.color("  请输入 0-4 之间的数字。", "red"))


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
    print("  4. 玩法说明")
    print("  0. 退出")
    print()


def start_practice(scenes, save_data):
    """选场景 -> 开局 -> 结算 -> 存档。"""
    scene = choose_scene(scenes, save_data)
    if scene is None:
        return

    result = game.play_scene(scene)
    if result is None:
        return

    game.show_result(result)
    new_scene = storage.record_result(save_data, scenes, result)
    best = save_data["best_scores"].get(scene["id"], 0)
    print(f"  该场景最高分：{best}")
    if new_scene:
        print(ui.color(f"  🎉 解锁新场景：{new_scene['name']}（{new_scene['name_en']}）", "green"))
    print()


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
        print(f"   {index}. {scene['icon']} {scene['name']}（难度 {scene['level']}，最高分 {best}）")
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


def show_scene_list(scenes, save_data):
    """场景总览：锁定状态、难度、最高分。"""
    print()
    ui.hr("·")
    print("  场景列表")
    for scene in scenes:
        if scene["id"] in save_data["unlocked"]:
            best = save_data["best_scores"].get(scene["id"], 0)
            status = f"最高分 {best}"
        else:
            status = ui.color("未解锁", "grey")
        print(f"   {scene['icon']} {scene['name']:<10} 难度 {scene['level']}   {status}")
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
        print(f"   {scene['name']:<10} {best:>3} / {full:<3} {game.rating_stars(rate)}")
    if not save_data["best_scores"]:
        print("  还没有成绩，先去练一局吧。")
    print()


def show_help():
    """玩法说明。"""
    print()
    ui.hr("·")
    print("  玩法说明")
    print("  1) 每局是一个真实场景（咖啡店、机场、酒店……），NPC 会先开口。")
    print("  2) 每轮从 4 个英文回应里挑一个，程序按贴合度给你 10 / 7 / 3 / 0 分。")
    print("  3) 选到 0 分会扣一次机会，一局只有 3 次机会，用完本局结束。")
    print("  4) 单局得分率 ≥ 60% 视为通关，解锁下一个场景。")
    print("  5) 输入 h 可以看中文提示，输入 q 可以中途退出本局。")
    print("  6) 成绩自动保存在同目录的 save.json，下次启动自动读取。")
    print()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\n  已中断，进度已保存。")
        sys.exit(0)