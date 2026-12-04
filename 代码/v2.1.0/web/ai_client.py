"""大模型增强（Web 版）：逐句点评、NPC 角色扮演、生成新场景。

接的是 OpenAI 兼容的 /chat/completions 协议，所以火山方舟、DeepSeek、通义、
OpenAI 都能用，换服务只改环境变量，不改代码：

    AI_BASE_URL=https://ark.cn-beijing.volces.com/api/v3/chat/completions
    ARK_API_KEY=你的密钥
    ARK_MODEL=doubao-seed-1-6-250615

没配密钥时 available() 为 False，所有 AI 接口返回 503，离线玩法不受任何影响。
"""

import json
import os
import urllib.error
import urllib.request

import content

DEFAULT_BASE_URL = "https://ark.cn-beijing.volces.com/api/v3/chat/completions"
DEFAULT_MODEL = "doubao-seed-1-6-250615"
TIMEOUT = 25


class AiError(RuntimeError):
    """上游模型调用失败，由接口层翻译成 502。"""


def api_key():
    return os.environ.get("ARK_API_KEY") or os.environ.get("OPENAI_API_KEY") or ""


def model():
    return os.environ.get("ARK_MODEL") or DEFAULT_MODEL


def base_url():
    return os.environ.get("AI_BASE_URL") or DEFAULT_BASE_URL


def available():
    return bool(api_key())


def chat(messages, temperature=0.7, max_tokens=500):
    """调用一次对话补全，返回纯文本；失败抛 AiError。"""
    if not available():
        raise AiError("未配置 API Key")

    payload = {
        "model": model(),
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    request = urllib.request.Request(
        base_url(),
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key()}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            data = json.loads(response.read().decode("utf-8"))
        return data["choices"][0]["message"]["content"].strip()
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", "ignore")[:200]
        raise AiError(f"模型返回 {error.code}：{detail}")
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise AiError(f"网络异常：{error}")
    except (KeyError, IndexError, ValueError) as error:
        raise AiError(f"返回格式异常：{error}")


def review(scene_name, npc_line, answer, reference=""):
    """点评一句回答。"""
    system = (
        "你是中国大学英语口语课的助教。用中文点评学生的英文回答，80 字以内，"
        "先表扬一个具体优点，再给一条可执行的改进建议，最后给一句更地道的表达。"
        "不要用 Markdown，不要换行。"
    )
    user = f"场景：{scene_name}\n对方说：{npc_line}\n学生回答：{answer}\n参考说法：{reference}"
    return chat([{"role": "system", "content": system}, {"role": "user", "content": user}])


def roleplay(scene, history):
    """以 NPC 身份继续自由对话，history 为 [{role, content}]。"""
    system = (
        f"You are {scene['npc']} in this situation: {scene['setting']}. "
        "The user is practising spoken English. Reply in English, at most two sentences, "
        "stay in character, and end with a short question. "
        f"Scene goal: {scene['goal']}"
    )
    messages = [{"role": "system", "content": system}] + history[-10:]
    return chat(messages, temperature=0.8, max_tokens=220)


SCENE_PROMPT = (
    "你是英语口语教材编写者。只输出一个 JSON 对象，不要任何解释文字。结构："
    '{"id":"英文小写标识","name":"中文场景名","name_en":"英文场景名","icon":"一个 emoji",'
    '"level":难度整数,"setting":"中文情境描述","goal":"中文练习目标","npc":"NPC 英文身份",'
    '"turns":[{"npc":"NPC 英文台词","hint":"中文提示","keywords":["关键词1","关键词2"],'
    '"options":[{"text":"英文回应","score":10,"comment":"中文点评"},{"text":"...","score":7,"comment":"..."},'
    '{"text":"...","score":3,"comment":"..."},{"text":"...","score":0,"comment":"..."}]}]}。'
    "要求：3 轮对话；每轮 4 个选项；分值只能是 10、7、3、0 且各一条；"
    "keywords 是回答里应该出现的关键词，2 到 3 个；comment 用中文，一句话。"
)


def generate_scene(theme, level=2):
    """按主题生成一个场景，结构不合法直接抛错，绝不把坏数据写进题库。"""
    raw = chat(
        [{"role": "system", "content": SCENE_PROMPT}, {"role": "user", "content": f"主题：{theme}；难度：{level}（1 简单 3 较难）"}],
        temperature=0.9,
        max_tokens=1600,
    )
    text = raw.strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:]
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise AiError("模型没有返回 JSON")
    try:
        scene = json.loads(text[start : end + 1])
    except json.JSONDecodeError as error:
        raise AiError(f"JSON 解析失败：{error}")

    scene = normalize_scene(scene, theme, level)
    if not content._valid_scene(scene):
        raise AiError("生成的场景缺少必要字段")
    return scene


def normalize_scene(scene, theme="", level=2):
    """补齐缺省字段并把分值归一到 10/7/3/0，容忍模型的小幅跑偏。"""
    if not isinstance(scene, dict):
        raise AiError("生成的不是 JSON 对象")

    scene.setdefault("name", f"AI 场景：{theme}" if theme else "AI 生成场景")
    scene.setdefault("name_en", "AI Generated Scene")
    scene.setdefault("icon", "🤖")
    scene.setdefault("level", level)
    scene.setdefault("setting", "由大模型生成的练习场景")
    scene.setdefault("goal", "自由练习")
    scene.setdefault("npc", "Partner")
    scene.setdefault("turns", [])

    for index, turn in enumerate(scene["turns"]):
        if not isinstance(turn, dict):
            continue
        turn.setdefault("npc", "Hello!")
        turn.setdefault("hint", "按场景自然回应即可")
        turn.setdefault("keywords", [])
        options = [item for item in turn.get("options") or [] if isinstance(item, dict)]
        for position, option in enumerate(options):
            option.setdefault("text", f"Option {position + 1}")
            option.setdefault("comment", "按场景语境判断。")
            try:
                option["score"] = int(option.get("score", 0))
            except (TypeError, ValueError):
                option["score"] = 0
        # 分值统一成 10/7/3/0：按模型给的相对高低重排，避免出现 8、5 这类分数
        options.sort(key=lambda item: item["score"], reverse=True)
        for option, score in zip(options, (10, 7, 3, 0)):
            option["score"] = score
        turn["options"] = options
    return scene