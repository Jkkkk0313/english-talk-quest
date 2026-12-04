"""全局常量与配置。

按任务书"常量集中配置"的要求，所有可调参数都放在这里，
其他模块只引用，不出现散落的魔法数字。
"""

from pathlib import Path

APP_NAME = "英语对话练习游戏"
APP_NAME_EN = "English Talk Quest"
VERSION = "1.0.0"

BASE_DIR = Path(__file__).resolve().parent
SCENE_FILE = BASE_DIR / "scenes.json"
SAVE_FILE = BASE_DIR / "save.json"

# ---------- 计分 ----------
SCORE_BEST = 10          # 最贴切的说法
SCORE_GOOD = 7           # 能沟通，但不够地道/不够礼貌
SCORE_WEAK = 3           # 勉强听懂，容易造成误会
SCORE_BAD = 0            # 答非所问或语法错误严重
PASS_RATE = 0.6          # 达到该得分率视为通关，解锁下一场景

# ---------- 每局规则 ----------
MAX_LIVES = 3            # 每局允许的失误次数
OPTION_LETTERS = ("A", "B", "C", "D")

# ---------- 显示 ----------
LINE_WIDTH = 66