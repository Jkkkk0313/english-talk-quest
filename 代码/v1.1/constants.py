"""全局常量与配置。

按任务书"常量集中配置"的要求，所有可调参数都放在这里，
其他模块只引用，不出现散落的魔法数字。
"""

from pathlib import Path

APP_NAME = "英语对话练习游戏"
APP_NAME_EN = "English Talk Quest"
VERSION = "1.1.0"

BASE_DIR = Path(__file__).resolve().parent
SCENE_FILE = BASE_DIR / "scenes.json"
SAVE_FILE = BASE_DIR / "save.json"
LEADERBOARD_FILE = BASE_DIR / "leaderboard.json"
LOG_FILE = BASE_DIR / "app.log"

# ---------- 计分 ----------
SCORE_BEST = 10          # 最贴切的说法
SCORE_GOOD = 7           # 能沟通，但不够地道/不够礼貌
SCORE_WEAK = 3           # 勉强听懂，容易造成误会
SCORE_BAD = 0            # 答非所问或语法错误严重
PASS_RATE = 0.6          # 达到该得分率视为通关，解锁下一场景

# ---------- 难度档位 ----------
# option_count：该档位每题出现几个选项（越少越难，因为干扰项变少）
# lives：本局允许的失误次数
# show_hint：是否允许用 h 看中文提示
DIFFICULTIES = {
    "1": {"name": "轻松", "option_count": 4, "lives": 4, "show_hint": True},
    "2": {"name": "标准", "option_count": 3, "lives": 3, "show_hint": True},
    "3": {"name": "挑战", "option_count": 2, "lives": 2, "show_hint": False},
}
DEFAULT_DIFFICULTY = "2"

# ---------- 练习模式 ----------
MODE_CHOICE = "choice"   # 选项模式：从给出的回应里挑
MODE_TYPING = "typing"   # 自由输入模式：自己写英文，程序纠错并评分
MODE_NAMES = {MODE_CHOICE: "选项模式", MODE_TYPING: "自由输入模式"}

# ---------- 排行榜 ----------
LEADERBOARD_SIZE = 5

# ---------- 显示 ----------
LINE_WIDTH = 66
OPTION_LETTERS = ("A", "B", "C", "D")

# ---------- AI 增强（可选） ----------
AI_KEY_ENV = "ARK_API_KEY"
AI_MODEL_ENV = "ARK_MODEL"
AI_BASE_URL = "https://ark.cn-beijing.volces.com/api/v3/chat/completions"
AI_TIMEOUT = 20          # 秒
AI_MAX_TURNS = 8         # 自由对话最多轮次，避免无限调用