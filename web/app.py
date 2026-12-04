"""Web 版：FastAPI 后端 + 原生前端。

启动方式（开发）：
    uvicorn web.app:app --reload --port 8000
访问 http://127.0.0.1:8000

生产部署见仓库根目录《部署说明.md》。
"""

import json
import os
import re
import secrets
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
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
import content  # noqa: E402
import grammar  # noqa: E402
import game_core  # noqa: E402
import ai_client  # noqa: E402

WEB_VERSION = "2.1.0"
SCENES_FILE = Path(os.environ.get("SCENES_FILE", ROOT / "scenes.json"))
DATA_DIR = Path(os.environ.get("DATA_DIR", Path(__file__).resolve().parent / "data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
PROGRESS_FILE = DATA_DIR / "progress.json"
LEADERBOARD_FILE = DATA_DIR / "leaderboard.json"
AI_SCENES_FILE = DATA_DIR / "ai_scenes.json"
SESSION_TTL = 2 * 3600          # 会话保留 2 小时
LEADERBOARD_SIZE = 20
AI_LIMIT_PER_HOUR = int(os.environ.get("AI_LIMIT_PER_HOUR", "40"))

app = FastAPI(title="英语对话练习游戏 API", version=WEB_VERSION, description="场景对话练习的 REST 接口，含大模型点评、角色扮演与场景生成。")
# 允许 GitHub Pages 静态版（不同源）直接调用接口；接口本身不依赖 Cookie，所以放开来源即可
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.mount("/static", StaticFiles(directory=Path(__file__).resolve().parent / "static"), name="static")

_lock = threading.Lock()
_sessions = {}
_ai_hits = {}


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


def merge_ai_scenes():
    """把大模型生成的场景并入题库。AI 场景默认解锁，生成后立刻能玩。"""
    saved = read_json(AI_SCENES_FILE, [])
    if not isinstance(saved, list):
        return
    for scene in saved:
        if not isinstance(scene, dict) or scene.get("id") in SCENE_INDEX:
            continue
        if not content._valid_scene(scene):
            continue
        scene["ai"] = True
        SCENES.append(scene)
        SCENE_INDEX[scene["id"]] = scene


merge_ai_scenes()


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
        "ai": bool(scene.get("ai")),
        "unlocked": scene["id"] in progress["unlocked"] or bool(scene.get("ai")),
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
        "ai_enabled": ai_client.available(),
        "ai_limit": AI_LIMIT_PER_HOUR,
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
    if scene["id"] not in progress["unlocked"] and not scene.get("ai"):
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


# ---------------------------------------------------------------- 大模型增强


def ai_ready(player_id):
    """AI 接口的统一守卫：没配密钥直接 503，配了就按玩家限流。"""
    if not ai_client.available():
        raise HTTPException(status_code=503, detail="服务端没有配置大模型密钥，AI 功能暂不可用，离线练习不受影响")
    now = time.time()
    hits = [stamp for stamp in _ai_hits.get(player_id, []) if now - stamp < 3600]
    if len(hits) >= AI_LIMIT_PER_HOUR:
        raise HTTPException(status_code=429, detail=f"AI 调用超过每小时 {AI_LIMIT_PER_HOUR} 次，歇一会儿再试")
    hits.append(now)
    _ai_hits[player_id] = hits


@app.post("/api/ai/review")
def ai_review(body: AiReviewRequest, x_player_id: str = Header(default="")):
    require_player(x_player_id)
    ai_ready(x_player_id)
    scene = SCENE_INDEX.get(body.scene_id)
    try:
        text = ai_client.review(scene["name"] if scene else "英语对话", body.npc_line, body.answer, body.reference)
    except ai_client.AiError as error:
        raise HTTPException(status_code=502, detail=f"大模型调用失败：{error}")
    return {"review": text}


@app.post("/api/ai/roleplay")
def ai_roleplay(body: AiRoleplayRequest, x_player_id: str = Header(default="")):
    require_player(x_player_id)
    ai_ready(x_player_id)
    scene = SCENE_INDEX.get(body.scene_id)
    if not scene:
        raise HTTPException(status_code=404, detail="场景不存在")
    history = [
        {"role": item.get("role"), "content": str(item.get("content", ""))[:500]}
        for item in body.messages[-10:]
        if isinstance(item, dict) and item.get("role") in ("user", "assistant")
    ]
    try:
        reply = ai_client.roleplay(scene, history)
    except ai_client.AiError as error:
        raise HTTPException(status_code=502, detail=f"大模型调用失败：{error}")
    return {"reply": reply}


@app.post("/api/ai/scene")
def ai_scene(body: AiSceneRequest, x_player_id: str = Header(default="")):
    require_player(x_player_id)
    ai_ready(x_player_id)
    theme = body.theme.strip()
    if not theme:
        raise HTTPException(status_code=400, detail="请先写一个主题，比如“在药店买感冒药”")
    try:
        scene = ai_client.generate_scene(theme, body.level)
    except ai_client.AiError as error:
        raise HTTPException(status_code=502, detail=f"场景生成失败：{error}")

    # 模型爱给重复 id，这里统一去重，避免覆盖已有场景
    base = re.sub(r"[^a-z0-9]+", "-", str(scene.get("id", "")).lower()).strip("-") or "ai-scene"
    scene_id, suffix = base, 2
    while scene_id in SCENE_INDEX:
        scene_id = f"{base}-{suffix}"
        suffix += 1
    scene["id"] = scene_id
    scene["ai"] = True
    scene["theme"] = theme

    saved = read_json(AI_SCENES_FILE, [])
    if not isinstance(saved, list):
        saved = []
    saved.append(scene)
    write_json(AI_SCENES_FILE, saved)

    SCENES.append(scene)
    SCENE_INDEX[scene_id] = scene
    # detail 给静态版前端用：它需要完整 turns 才能在本机复玩，brief 只有摘要
    return {"scene": scene_brief(scene, get_progress(x_player_id)), "detail": scene}


@app.exception_handler(404)
def not_found(request: Request, exc):
    if request.url.path.startswith("/api"):
        return JSONResponse(status_code=404, content={"detail": "接口不存在"})
    return FileResponse(Path(__file__).resolve().parent / "static" / "index.html")