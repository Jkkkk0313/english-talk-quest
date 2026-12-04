"""存档层：负责 save.json / leaderboard.json / app.log 的读写。

存档结构（JSON）：
{
  "app_version": "1.1.0",
  "unlocked": ["cafe", "campus"],
  "best_scores": {"cafe": 37},
  "total_rounds": 5,
  "last_played": "2026-12-04 10:20:31"
}
排行榜结构（JSON）：按得分率倒序保存前 5 条记录。
日志结构（TXT）：时间 | 动作 | 详情，一行一条，追加写入。
"""

import json
from datetime import datetime

import constants


def default_save():
    """新玩家的初始存档：只解锁第一个场景。"""
    return {
        "app_version": constants.VERSION,
        "unlocked": ["cafe"],
        "best_scores": {},
        "total_rounds": 0,
        "last_played": "",
    }


def load_save():
    """读存档；文件不存在、内容损坏或字段缺失都回退到默认值，保证程序一定能启动。"""
    data = default_save()
    try:
        with open(constants.SAVE_FILE, encoding="utf-8") as file:
            loaded = json.load(file)
    except FileNotFoundError:
        return data
    except (json.JSONDecodeError, OSError) as error:
        print(f"[提示] 存档读取失败（{error}），已启用新存档。")
        return data

    if not isinstance(loaded, dict):
        print("[提示] 存档格式异常，已启用新存档。")
        return data

    for key, value in data.items():
        if key not in loaded:
            loaded[key] = value  # 版本升级后补齐新增字段，旧存档也能读
    if not loaded.get("unlocked"):
        loaded["unlocked"] = ["cafe"]
    if not isinstance(loaded.get("best_scores"), dict):
        loaded["best_scores"] = {}
    return loaded


def save_progress(data):
    """把存档写回磁盘，失败时只提示不崩溃。"""
    data["app_version"] = constants.VERSION
    try:
        with open(constants.SAVE_FILE, "w", encoding="utf-8") as file:
            json.dump(data, file, ensure_ascii=False, indent=2)
        return True
    except OSError as error:
        print(f"[提示] 存档写入失败：{error}")
        return False


def record_result(data, scenes, result):
    """记录一局结果并保存，返回本局新解锁的场景（没有则返回 None）。"""
    scene_id = result["scene_id"]
    if result["score"] > data["best_scores"].get(scene_id, 0):
        data["best_scores"][scene_id] = result["score"]
    data["total_rounds"] = data.get("total_rounds", 0) + 1
    data["last_played"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    rate = result["score"] / result["max_score"] if result["max_score"] else 0
    new_scene = None
    if rate >= constants.PASS_RATE:
        new_scene = unlock_next_scene(data, scenes, scene_id)

    save_progress(data)
    return new_scene


def unlock_next_scene(data, scenes, scene_id):
    """按场景顺序解锁下一个场景；已是最后一关或已解锁则返回 None。"""
    ids = [scene["id"] for scene in scenes]
    if scene_id not in ids:
        return None
    position = ids.index(scene_id)
    if position + 1 >= len(ids):
        return None

    next_scene = scenes[position + 1]
    if next_scene["id"] in data["unlocked"]:
        return None
    data["unlocked"].append(next_scene["id"])
    return next_scene


# ---------------------------------------------------------------- 排行榜


def load_leaderboard():
    """读排行榜；文件缺失或损坏时返回空列表。"""
    try:
        with open(constants.LEADERBOARD_FILE, encoding="utf-8") as file:
            data = json.load(file)
    except FileNotFoundError:
        return []
    except (json.JSONDecodeError, OSError):
        print("[提示] 排行榜文件损坏，已重置。")
        return []
    return data if isinstance(data, list) else []


def add_leaderboard_entry(result, difficulty_name):
    """写入一条排行榜记录，按得分率、得分倒序保留前 N 条。"""
    entries = load_leaderboard()
    rate = result["score"] / result["max_score"] if result["max_score"] else 0
    entries.append(
        {
            "scene": result["scene_name"],
            "score": result["score"],
            "max_score": result["max_score"],
            "rate": round(rate, 3),
            "difficulty": difficulty_name,
            "mode": result["mode_name"],
            "time": datetime.now().strftime("%Y-%m-%d %H:%M"),
        }
    )
    entries.sort(key=lambda item: (item.get("rate", 0), item.get("score", 0)), reverse=True)
    entries = entries[: constants.LEADERBOARD_SIZE]
    try:
        with open(constants.LEADERBOARD_FILE, "w", encoding="utf-8") as file:
            json.dump(entries, file, ensure_ascii=False, indent=2)
    except OSError as error:
        print(f"[提示] 排行榜写入失败：{error}")
    return entries


# ---------------------------------------------------------------- 操作日志


def append_log(action, detail=""):
    """把关键操作追加到 app.log，带时间戳；写日志失败不影响游戏主流程。"""
    line = "{} | {} | {}\n".format(datetime.now().strftime("%Y-%m-%d %H:%M:%S"), action, detail)
    try:
        with open(constants.LOG_FILE, "a", encoding="utf-8") as file:
            file.write(line)
    except OSError:
        pass