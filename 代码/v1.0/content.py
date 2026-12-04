"""场景数据层：从 scenes.json 读出场景列表，并做基本校验。

把"数据"和"逻辑"分开的好处：以后加场景只改 JSON，不碰代码，
也方便同伴接手维护。
"""

import json

from constants import SCENE_FILE

SCENE_KEYS = ("id", "name", "name_en", "icon", "level", "setting", "goal", "npc", "turns")
TURN_KEYS = ("npc", "hint", "options")
OPTION_KEYS = ("text", "score", "comment")


def load_scenes(path=SCENE_FILE):
    """读取全部场景；文件缺失或损坏时返回空列表，由调用方决定如何提示。"""
    try:
        with open(path, encoding="utf-8") as file:
            raw = json.load(file)
    except FileNotFoundError:
        print(f"[错误] 找不到场景文件：{path}")
        return []
    except (json.JSONDecodeError, OSError) as error:
        print(f"[错误] 场景文件无法解析：{error}")
        return []

    if not isinstance(raw, dict) or not isinstance(raw.get("scenes"), list):
        print("[错误] 场景文件缺少 scenes 列表。")
        return []

    scenes = []
    for item in raw["scenes"]:
        if _valid_scene(item):
            scenes.append(item)
        else:
            name = item.get("id") if isinstance(item, dict) else item
            print(f"[警告] 已跳过格式不完整的场景：{name}")
    return scenes


def _valid_scene(scene):
    """检查一个场景对象是否包含必要字段，缺字段的场景直接跳过而不是崩溃。"""
    if not isinstance(scene, dict):
        return False
    if any(key not in scene for key in SCENE_KEYS):
        return False
    turns = scene["turns"]
    if not isinstance(turns, list) or not turns:
        return False
    for turn in turns:
        if any(key not in turn for key in TURN_KEYS):
            return False
        options = turn["options"]
        if not isinstance(options, list) or len(options) < 2:
            return False
        for option in options:
            if any(key not in option for key in OPTION_KEYS):
                return False
    return True


def get_scene(scenes, scene_id):
    """按 id 取场景，找不到返回 None。"""
    for scene in scenes:
        if scene["id"] == scene_id:
            return scene
    return None