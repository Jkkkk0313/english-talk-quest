"""Web 版：FastAPI 后端 + 原生前端。

启动方式（开发）：
    uvicorn web.app:app --reload --port 8000
访问 http://127.0.0.1:8000

生产部署见仓库根目录《部署说明.md》。
"""

import json
import os
import secrets
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

# 复用 CLI 版的常量、语法规则和场景数据，保持单一数据源
ROOT = Path(__file__).resolve().parent.parent
HERE = Path(__file__).resolve().parent
for path in (ROOT, HERE):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import constants  # noqa: E402
import grammar  # noqa: E402
import game_core  # noqa: E402

WEB_VERSION = "2.0.0"
SCENES_FILE = Path(os.environ.get("SCENES_FILE", ROOT / "scenes.json"))
DATA_DIR = Path(os.environ.get("DATA_DIR", Path(__file__).resolve().parent / "data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
PROGRESS_FILE = DATA_DIR / "progress.json"
LEADERBOARD_FILE = DATA_DIR / "leaderboard.json"
SESSION_TTL = 2 * 3600          # 会话保留 2 小时
LEADERBOARD_SIZE = 20
ADMIN_TOKEN = os.environ.get("ADMIN_TOKEN", "")
ARK_KEY = os.environ.get("ARK_API_KEY", "")
ARK_MODEL = os.environ.get("ARK_MODEL", "doubao-seed-1-6-250615")
ARK_URL = "https://ark.cn-beijing.volces.com/api/v3/chat/completions"

app = FastAPI(title="英语对话练习游戏 API", version=WEB_VERSION, description="场景对话练习的 REST 接口，AI 相关接口为预留增强位。")
app.mount("/static", StaticFiles(directory=Path(__file__).resolve().parent / "static"), name="static")

_lock = threading.Lock()
_sessions = {}


# ---------------------------------------------------------------- 数据加载


def load_scenes():
    """读场景文件；损坏时返回空列表，由接口返回 503。"""
    try:
        with open(SCENES_FILE, encoding="utf-8") as file:
            raw = json.load(file)
    except (OSError, json.JSONDecodeError):
        return []
    scenes = raw.get("scenes") if isinstance(raw, dict) else None
    return scenes if isinstance(scenes, list) else []


SCENES = load_scenes()
SCENE_INDEX = {scene["id"]: scene for scene in SCENES}


def read_json(path, default):
    try:
        with open(path, encoding="utf-8") as file:
            return json.load(file)
    except (OSError, json.JSONDecodeError):
        return default


def write_json(path, data):
    """原子写入，避免进程被杀时留下半个 JSON 文件。"""
    temp = path.with_suffix(".tmp")
    with open(temp, "w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)
    temp.replace(path)


def default_progress():
    return {"unlocked": [SCENES[0]["id"]] if SCENES else [], "best_scores": {}, "total_rounds": 0, "last_played": ""}


def get_progress(player_id):
    data = read_json(PROGRESS_FILE, {})
    progress = data.get(player_id)
    if not isinstance(progress, dict):
        progress = default_progress()
    progress.setdefault("unlocked", default_progress()["unlocked"])
    progress.setdefault("best_scores", {})
    progress.setdefault("total_rounds", 0)
    progress.setdefault("last_played", "")
    return progress


def save_progress(player_id, progress):
    data = read_json(PROGRESS_FILE, {})
    data[player_id] = progress
    write_json(PROGRESS_FILE, data)


# ---------------------------------------------------------------- 请求模型


class SessionRequest(BaseModel):
    scene_id: str
    difficulty: str = Field(default=constants.DEFAULT_DIFFICULTY, pattern="^[123]$")
    mode: str = Field(default="choice", pattern="^(choice|typing)$")


class AnswerRequest(BaseModel):
    session_id: str
    choice_index: int | None = None
    text: str | None = None


class AiReviewRequest(BaseModel):
    scene_id: str
    npc_line: str
    answer: str
    reference: str = ""


class AiRoleplayRequest(BaseModel):
    scene_id: str
    messages: list[dict]


class AiSceneRequest(BaseModel):
    theme: str
    level: int = 2


# ---------------------------------------------------------------- 工具函数


def require_player(player_id):
    if not player_id:
        raise HTTPException(status_code=400, detail="缺少 X-Player-Id 请求头，前端会自动生成一个")


def scene_brief(scene, progress):
    best = progress["best_scores"].get(scene["id"], 0)
    full = sum(max(option["score"] for option in turn["options"]) for turn in scene["turns"])
    return {
        "id": scene["id"],
        "name": scene["name"],
        "name_en": scene["name_en"],
        "icon": scene["icon"],
        "level": scene["level"],
        "goal": scene["goal"],
        "setting": scene["setting"],
        "npc": scene["npc"],
        "turns": len(scene["turns"]),
        "best": best,
        "full": full,
        "unlocked": scene["id"] in progress["unlocked"],
    }


def build_turn(session):
    """生成本轮下发给前端的题目数据（不含分值与点评）。"""
    scene = SCENE_INDEX[session["scene_id"]]
    turn = scene["turns"][session["turn_index"]]
    payload = {
        "index": session["turn_index"] + 1,
        "total": len(scene["turns"]),
        "npc": turn["npc"],
        "hint": turn["hint"] if session["show_hint"] else None,
    }
    if session["mode"] == "choice":
        items, raw = game_core.pick_options(turn, session["option_count"])
        session["current_options"] = raw
        payload["options"] = items
    else:
        session["current_options"] = None
    return payload


def session_view(session):
    return {
        "session_id": session["id"],
        "scene_id": session["scene_id"],
        "scene_name": session["scene_name"],
        "difficulty": session["difficulty"],
        "difficulty_name": session["difficulty_name"],
        "mode": session["mode"],
        "score": session["score"],
        "max_score": session["max_score"],
        "lives": session["lives"],
        "combo": session["combo"],
        "best_combo": session["best_combo"],
        "turn": build_turn(session),
    }


def finish_session(session, player_id):
    """结算：写进度、排行榜，返回结果体。"""
    scene = SCENE_INDEX[session["scene_id"]]
    rate = session["score"] / session["max_score"] if session["max_score"] else 0
    progress = get_progress(player_id)
    if session["score"] > progress["best_scores"].get(scene["id"], 0):
        progress["best_scores"][scene["id"]] = session["score"]
    progress["total_rounds"] += 1
    progress["last_played"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    unlocked = None
    if rate >= constants.PASS_RATE:
        ids = [item["id"] for item in SCENES]
        if scene["id"] in ids:
            position = ids.index(scene["id"])
            if position + 1 < len(SCENES) and SCENES[position + 1]["id"] not in progress["unlocked"]:
                unlocked = SCENES[position + 1]
                progress["unlocked"].append(unlocked["id"])
    save_progress(player_id, progress)

    entries = read_json(LEADERBOARD_FILE, [])
    if not isinstance(entries, list):
        entries = []
    entries.append(
        {
            "scene": scene["name"],
            "score": session["score"],
            "max_score": session["max_score"],
            "rate": round(rate, 3),
            "difficulty": session["difficulty_name"],
            "mode": "自由输入" if session["mode"] == "typing" else "选项",
            "time": datetime.now().strftime("%Y-%m-%d %H:%M"),
        }
    )
    entries.sort(key=lambda item: (item.get("rate", 0), item.get("score", 0)), reverse=True)
    write_json(LEADERBOARD_FILE, entries[:LEADERBOARD_SIZE])

    return {
        "finished": True,
        "scene_name": scene["name"],
        "score": session["score"],
        "max_score": session["max_score"],
        "rate": round(rate, 3),
        "stars": game_core.rating_stars(rate),
        "best_combo": session["best_combo"],
        "passed": rate >= constants.PASS_RATE,
        "unlocked": {"id": unlocked["id"], "name": unlocked["name"], "icon": unlocked["icon"]} if unlocked else None,
        "best": progress["best_scores"].get(scene["id"], 0),
        "records": session["records"],
    }


def cleanup_sessions():
    now = time.time()
    expired = [key for key, value in _sessions.items() if now - value["created"] > SESSION_TTL]
    for key in expired:
        _sessions.pop(key, None)


# ---------------------------------------------------------------- 页面与元信息


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(Path(__file__).resolve().parent / "static" / "index.html")


@app.get("/api/meta")
def meta():
    return {
        "version": WEB_VERSION,
        "scene_count": len(SCENES),
        "turn_count": sum(len(scene["turns"]) for scene in SCENES),
        "ai_enabled": bool(ARK_KEY),
        "difficulties": [
            {
                "key": key,
                "name": value["name"],
                "option_count": value["option_count"],
                "lives": value["lives"],
                "show_hint": value["show_hint"],
            }
            for key, value in constants.DIFFICULTIES.items()
        ],
        "pass_rate": constants.PASS_RATE,
    }


@app.get("/api/scenes")
def list_scenes(x_player_id: str = Header(default="")):
    require_player(x_player_id)
    progress = get_progress(x_player_id)
    return {"scenes": [scene_brief(scene, progress) for scene in SCENES]}


@app.post("/api/session")
def create_session(body: SessionRequest, x_player_id: str = Header(default="")):
    require_player(x_player_id)
    cleanup_sessions()
    scene = SCENE_INDEX.get(body.scene_id)
    if not scene:
        raise HTTPException(status_code=404, detail="场景不存在")
    progress = get_progress(x_player_id)
    if scene["id"] not in progress["unlocked"]:
        raise HTTPException(status_code=403, detail="该场景尚未解锁，先把前一关练到 60%")

    config = game_core.difficulty_config(body.difficulty)
    session = {
        "id": secrets.token_urlsafe(12),
        "player_id": x_player_id,
        "scene_id": scene["id"],
        "scene_name": scene["name"],
        "difficulty": body.difficulty,
        "difficulty_name": config["name"],
        "mode": body.mode,
        "option_count": config["option_count"],
        "show_hint": config["show_hint"],
        "lives": config["lives"],
        "turn_index": 0,
        "score": 0,
        "max_score": 0,
        "combo": 0,
        "best_combo": 0,
        "records": [],
        "current_options": None,
        "created": time.time(),
    }
    with _lock:
        _sessions[session["id"]] = session
    view = session_view(session)
    view["setting"] = scene["setting"]
    view["goal"] = scene["goal"]
    view["npc"] = scene["npc"]
    return view


@app.post("/api/answer")
def answer(body: AnswerRequest, x_player_id: str = Header(default="")):
    require_player(x_player_id)
    with _lock:
        session = _sessions.get(body.session_id)
    if not session:
        raise HTTPException(status_code=404, detail="会话已过期，请重新开始一局")
    if session["player_id"] != x_player_id:
        raise HTTPException(status_code=403, detail="会话与当前玩家不匹配")

    scene = SCENE_INDEX[session["scene_id"]]
    turn = scene["turns"][session["turn_index"]]

    if session["mode"] == "choice":
        if body.choice_index is None:
            raise HTTPException(status_code=400, detail="选项模式需要传 choice_index")
        result = game_core.judge_choice(session["current_options"] or [], body.choice_index)
        if result is None:
            raise HTTPException(status_code=400, detail="选项下标超出范围")
    else:
        text = (body.text or "").strip()
        if not text:
            raise HTTPException(status_code=400, detail="提交内容不能为空")
        if grammar.has_chinese(text):
            raise HTTPException(status_code=400, detail="这一轮请用英文作答")
        result = game_core.judge_typing(turn, text)

    session["score"] += result["score"]
    session["max_score"] += max(option["score"] for option in turn["options"])
    session["records"].append(
        {
            "turn": session["turn_index"] + 1,
            "npc": turn["npc"],
            "answer": result["answer"],
            "score": result["score"],
            "best": result["best"],
        }
    )
    if result["score"] >= constants.SCORE_BEST:
        session["combo"] += 1
        session["best_combo"] = max(session["best_combo"], session["combo"])
    else:
        session["combo"] = 0
    if result["score"] == constants.SCORE_BAD:
        session["lives"] -= 1

    feedback = {
        "score": result["score"],
        "comment": result["comment"],
        "best": result["best"],
        "issues": result.get("issues", []),
        "lives": session["lives"],
        "combo": session["combo"],
    }

    session["turn_index"] += 1
    out_of_lives = session["lives"] <= 0
    done = session["turn_index"] >= len(scene["turns"]) or out_of_lives

    if done:
        feedback["result"] = finish_session(session, x_player_id)
        with _lock:
            _sessions.pop(session["id"], None)
        return feedback

    feedback["next"] = session_view(session)
    return feedback


@app.get("/api/progress")
def get_player_progress(x_player_id: str = Header(default="")):
    require_player(x_player_id)
    progress = get_progress(x_player_id)
    total_best = sum(progress["best_scores"].values())
    return {
        "unlocked": progress["unlocked"],
        "best_scores": progress["best_scores"],
        "total_rounds": progress["total_rounds"],
        "last_played": progress["last_played"],
        "total_best": total_best,
    }


@app.get("/api/leaderboard")
def leaderboard():
    entries = read_json(LEADERBOARD_FILE, [])
    return {"entries": entries if isinstance(entries, list) else []}


# ---------------------------------------------------------------- AI 预留接口


def ai_guard(admin_token):
    """AI 接口的统一保护：既要配置密钥，也要管理口令，避免被白嫖。"""
    if not ARK_KEY:
        raise HTTPException(status_code=503, detail="服务端未配置 ARK_API_KEY，AI 功能暂不可用")
    if ADMIN_TOKEN and admin_token != ADMIN_TOKEN:
        raise HTTPException(status_code=401, detail="X-Admin-Token 不正确")


def call_ark(messages, temperature=0.7, max_tokens=500):
    payload = {"model": ARK_MODEL, "messages": messages, "temperature": temperature, "max_tokens": max_tokens}
    request = urllib.request.Request(
        ARK_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {ARK_KEY}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=25) as response:
            data = json.loads(response.read().decode("utf-8"))
        return data["choices"][0]["message"]["content"].strip()
    except (urllib.error.URLError, TimeoutError, OSError, KeyError, ValueError) as error:
        raise HTTPException(status_code=502, detail=f"上游模型调用失败：{error}")


@app.post("/api/ai/review")
def ai_review(body: AiReviewRequest, x_admin_token: str = Header(default="")):
    ai_guard(x_admin_token)
    system = (
        "你是中国大学英语口语课的助教。用中文点评学生的英文回答，80 字以内，"
        "先表扬一个具体优点，再给一条可执行建议，最后给一句更地道的表达，不要用 Markdown。"
    )
    user = f"场景：{body.scene_id}\n对方说：{body.npc_line}\n学生回答：{body.answer}\n参考说法：{body.reference}"
    return {"review": call_ark([{"role": "system", "content": system}, {"role": "user", "content": user}])}


@app.post("/api/ai/roleplay")
def ai_roleplay(body: AiRoleplayRequest, x_admin_token: str = Header(default="")):
    ai_guard(x_admin_token)
    scene = SCENE_INDEX.get(body.scene_id)
    if not scene:
        raise HTTPException(status_code=404, detail="场景不存在")
    system = (
        f"You are {scene['npc']} in this situation: {scene['setting']}. "
        f"The user is practising English conversation. Reply in English, at most two sentences, "
        f"stay in character, and end with a question. Scene goal: {scene['goal']}"
    )
    messages = [{"role": "system", "content": system}] + body.messages[-10:]
    return {"reply": call_ark(messages, temperature=0.8, max_tokens=220)}


@app.post("/api/ai/scene")
def ai_scene(body: AiSceneRequest, x_admin_token: str = Header(default="")):
    ai_guard(x_admin_token)
    system = (
        "你是英语口语教材编写者。只输出 JSON：{\"id\":\"英文标识\",\"name\":\"中文名\",\"name_en\":\"英文名\","
        "\"icon\":\"一个 emoji\",\"level\":难度,\"setting\":\"中文情境\",\"goal\":\"中文目标\",\"npc\":\"NPC 身份\","
        "\"turns\":[{\"npc\":\"英文台词\",\"hint\":\"中文提示\",\"keywords\":[\"词\"],\"options\":[{\"text\":\"英文回应\","
        "\"score\":10,\"comment\":\"中文点评\"}]}]}。3 轮对话，每轮 4 个选项，分值 10/7/3/0。"
    )
    raw = call_ark([{"role": "system", "content": system}, {"role": "user", "content": f"主题：{body.theme}，难度：{body.level}"}], 0.9, 1600)
    text = raw.strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:]
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise HTTPException(status_code=502, detail="模型返回的不是合法 JSON")
    try:
        scene = json.loads(text[start : end + 1])
    except json.JSONDecodeError as error:
        raise HTTPException(status_code=502, detail=f"场景解析失败：{error}")
    return {"scene": scene}


@app.exception_handler(404)
def not_found(request: Request, exc):
    if request.url.path.startswith("/api"):
        return JSONResponse(status_code=404, content={"detail": "接口不存在"})
    return FileResponse(Path(__file__).resolve().parent / "static" / "index.html")