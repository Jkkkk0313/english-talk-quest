"""可选的大模型增强：接火山方舟（豆包）API，做角色扮演、逐句点评、生成新场景。

设计原则：
1. 全部走标准库 urllib，不引入第三方依赖；
2. 没有配置 API Key 时 is_available() 返回 False，主程序自动隐藏相关功能，
   离线基础玩法完全不受影响；
3. 任何网络/解析异常都被兜住并打印提示，绝不让程序崩掉。

配置方式（答辩电脑上不配置也能正常运行）：
    set ARK_API_KEY=你的密钥
    set ARK_MODEL=你的推理接入点 ID
"""

import json
import os
import urllib.error
import urllib.request

import constants


def is_available():
    """是否配置了 API Key，决定主菜单要不要显示 AI 功能。"""
    return bool(os.environ.get(constants.AI_KEY_ENV))


def _chat(messages, temperature=0.7, max_tokens=500):
    """调用一次对话接口，成功返回文本，失败返回 None。"""
    api_key = os.environ.get(constants.AI_KEY_ENV)
    model = os.environ.get(constants.AI_MODEL_ENV, "doubao-seed-1-6-250615")
    if not api_key:
        return None

    payload = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    request = urllib.request.Request(
        constants.AI_BASE_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=constants.AI_TIMEOUT) as response:
            data = json.loads(response.read().decode("utf-8"))
        return data["choices"][0]["message"]["content"].strip()
    except (urllib.error.URLError, TimeoutError, OSError, KeyError, ValueError) as error:
        print(f"[AI] 调用失败（{error}），本局继续使用离线模式。")
        return None


def review_answer(scene_name, npc_line, user_answer, reference):
    """让大模型点评一句回答，返回中文点评文本。"""
    system = (
        "你是中国大学英语口语课的助教。请用中文点评学生的英文回答，"
        "控制在 80 字以内，先指出最值得表扬的一点，再给出一条可执行的改进建议，"
        "最后给出一句更地道的表达。不要输出 Markdown。"
    )
    user = (
        f"场景：{scene_name}\n"
        f"对方说：{npc_line}\n"
        f"学生回答：{user_answer}\n"
        f"参考说法：{reference}"
    )
    return _chat([{"role": "system", "content": system}, {"role": "user", "content": user}])


def roleplay_reply(scene, history):
    """角色扮演：模型始终以 NPC 身份用英文回应，保持场景人设。"""
    system = (
        f"You are {scene['npc']} in this situation: {scene['setting']} "
        f"The user is practising English conversation. Reply in English, "
        f"at most two sentences, stay in character, and end with a question "
        f"to keep the conversation going. Scene goal: {scene['goal']}"
    )
    messages = [{"role": "system", "content": system}] + history
    return _chat(messages, temperature=0.8, max_tokens=200)


def generate_scene(theme, level=2):
    """让模型生成一个新场景，返回通过校验的场景字典；失败返回 None。"""
    system = (
        "你是英语口语教材编写者。请输出一个 JSON 对象，不要输出多余文字，"
        "结构为：{\"id\":\"英文小写标识\",\"name\":\"中文场景名\",\"name_en\":\"英文场景名\","
        "\"icon\":\"一个 emoji\",\"level\":难度整数,\"setting\":\"中文情境描述\","
        "\"goal\":\"中文练习目标\",\"npc\":\"NPC 英文身份\","
        "\"turns\":[{\"npc\":\"NPC 英文台词\",\"hint\":\"中文提示\","
        "\"keywords\":[\"关键词\"],\"options\":[{\"text\":\"英文回应\",\"score\":10,"
        "\"comment\":\"中文点评\"}]}]}。要求 3 轮对话，每轮 4 个选项，"
        "分数分别为 10、7、3、0，只保留最贴切的一条为 10 分。"
    )
    user = f"主题：{theme}；难度：{level}（1 简单，3 较难）。"
    raw = _chat([{"role": "system", "content": system}, {"role": "user", "content": user}], temperature=0.9, max_tokens=1600)
    if not raw:
        return None

    text = raw.strip()
    if text.startswith("```"):  # 去掉模型可能加的代码块围栏
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:]
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        print("[AI] 生成的场景不是合法 JSON，已放弃本次生成。")
        return None
    try:
        scene = json.loads(text[start : end + 1])
    except json.JSONDecodeError as error:
        print(f"[AI] 生成的场景解析失败（{error}），已放弃本次生成。")
        return None

    if not isinstance(scene, dict) or not isinstance(scene.get("turns"), list):
        print("[AI] 生成的场景结构不完整，已放弃本次生成。")
        return None

    # 补齐缺省字段，避免后续流程因 KeyError 崩溃
    scene.setdefault("id", "ai_scene")
    scene.setdefault("name", "AI 生成场景")
    scene.setdefault("name_en", "AI Generated Scene")
    scene.setdefault("icon", "🤖")
    scene.setdefault("level", level)
    scene.setdefault("setting", "")
    scene.setdefault("goal", "自由练习")
    scene.setdefault("npc", "Partner")
    return scene