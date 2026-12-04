# 英语对话练习游戏（English Talk Quest）

《Python程序设计》期末大作业 · 选题 70 号「英语对话练习游戏」

一个英语口语练习游戏：玩家在咖啡店、机场、酒店、面试等真实场景中与 NPC 对话，
可以"挑一句"也可以"自己写一句"，程序即时打分、逐句纠错，成绩自动存档并计入排行榜。

项目有三套入口，共用同一份题库与规则：

- **在线版（v3.1，推荐）**：纯前端静态站，托管在 GitHub Pages，**手机电脑打开链接就能玩，不需要任何服务器**。判分、解锁、排行榜全部在浏览器里完成，AI 可以接自己的后端，也可以在页面里直接填模型接口。
- **网站版（v2.1）**：FastAPI + 原生前端，本地或服务器运行，带完整 REST 接口。
- **终端版（v1.1）**：纯标准库命令行程序，`python main.py` 直接跑，期末作业的原始交付形态。

### 在线版

**https://jkkkk0313.github.io/english-talk-quest/**

改动前的界面留了一份归档，可以对照看：<https://jkkkk0313.github.io/english-talk-quest/versions/v3.0/>　　版本差异见 [版本说明.md](版本说明.md)。

手机上直接把上面这个地址加进浏览器书签或「添加到主屏幕」，就跟装了个 App 一样。
进度、最高分、排行榜存在本机浏览器；换设备会是一份新进度（服务器版才是跨设备同步）。

想用 AI 点评 / 和 NPC 自由聊 / 生成新场景，在页面「我的 → AI 接入设置」里填接口地址与密钥（可直接填方舟的 `chat/completions` 地址，也可以填自己跑的后端地址），不填就一直纯离线。

### 网站版（本地或服务器）

```bash
pip install -r web/requirements.txt
python -m uvicorn web.app:app --reload --port 8000
```

打开 <http://127.0.0.1:8000> 即可游玩，接口文档在 `/docs`。
部署到云服务器、加域名与 HTTPS、开放的 API 清单，见 [部署说明.md](部署说明.md)。

## 运行环境

- Python 3.8 及以上（开发环境 Python 3.13）
- 只使用标准库：`json`、`pathlib`、`textwrap`、`unicodedata`、`difflib`、`random`、`re`、`ctypes`、`datetime`、`urllib`
- **不需要安装任何第三方库**，拷贝整个文件夹即可运行

## 运行方式

```bash
cd 英语对话练习游戏
python main.py
```

Windows 下如遇中文乱码，可先执行 `chcp 65001` 再运行。

## 目录结构

```
英语对话练习游戏/
├── main.py        入口：菜单循环与功能分发
├── game.py        核心玩法：出题、判分、连击、结算
├── grammar.py     离线语法纠错规则表
├── ai_coach.py    可选的大模型增强（点评 / 角色扮演 / 生成场景）
├── content.py     场景数据读取与格式校验
├── storage.py     存档、排行榜、操作日志
├── ui.py          终端显示（分隔线、配色、中英文对齐、英文折行）
├── constants.py   全局常量（计分、难度、文件路径、AI 配置）
├── scenes.json    场景与台词数据（8 个场景 / 27 轮对话）
├── web/           网站版
│   ├── app.py         FastAPI 应用：REST 接口、会话管理、静态页面挂载
│   ├── game_core.py   与 CLI 共用的判分规则（选项判分、自由输入判分、星级）
│   ├── static/        index.html / style.css / app.js（移动优先单页）
│   └── requirements.txt
├── deploy/        云服务器部署
│   ├── Dockerfile
│   ├── docker-compose.yml
│   ├── nginx.conf     域名 + 反代 + HTTPS
│   ├── deploy.sh      一键部署脚本
│   └── .env.example   密钥与口令模板
├── docs/          GitHub Pages 静态版（index.html / app.js / style.css / scenes.json）
├── tools/         维护脚本（sync_docs.py：同步题库与样式到 docs/）
├── 部署说明.md
├── 文档/          实现报告、玩家说明书、答辩准备手册、同伴试玩反馈表
├── save.json      存档（首次运行自动生成）
├── leaderboard.json  排行榜（首次结算后生成）
└── app.log        操作日志（追加写入）
```

## 玩法

1. 每局是一个场景，NPC 先开口；玩家选择难度（轻松/标准/挑战）和模式（选项/自由输入）。
2. 按"贴合场景、礼貌程度、语法准确"计 10 / 7 / 3 / 0 分。
3. 选到 0 分扣一次机会，机会用完本局提前结束；结算后输入 `r` 可原设置重开。
4. 单局得分率 ≥ 60% 视为通关，解锁下一个场景。
5. 输入 `h` 查看帮助/提示，输入 `q` 中途退出。

## 难度与模式

| 档位 | 选项数 | 机会数 | 中文提示 |
| --- | --- | --- | --- |
| 轻松 | 4 | 4 | 可用 |
| 标准 | 3 | 3 | 可用 |
| 挑战 | 2 | 2 | 不可用 |

自由输入模式下，玩家自己写英文句子，程序先用 `grammar.py` 的规则做纠错提示，
再用 `difflib` 计算与参考说法的相似度、并结合关键词命中数判分，每处语法问题扣 1 分（最多扣 3 分）。

## AI 增强（可选，不配置也能完整游玩）

| 功能 | 说明 |
| --- | --- |
| AI 陪练 | 模型以 NPC 身份与玩家自由英文对话，最多 8 轮 |
| 逐句点评 | 结算后对最薄弱的一句给出中文点评与更地道的说法 |
| 生成场景 | 按主题生成 3 轮新场景（JSON），经字段校验后才可游玩 |

配置方式（Windows）：

```bash
set ARK_API_KEY=你的密钥
set ARK_MODEL=你的推理接入点 ID
python main.py
```

未配置时主菜单仍显示入口，进入后提示配置方法，离线玩法不受任何影响；
所有网络异常都会被捕获并提示"本局继续使用离线模式"，不会导致程序崩溃。

## 网站版接口

业务接口需要请求头 `X-Player-Id`（前端自动生成并存在 localStorage）。

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/meta` | 版本、场景数、难度档位、AI 是否可用 |
| GET | `/api/scenes` | 场景列表、解锁状态、最高分 |
| POST | `/api/session` | 开局 `{scene_id, difficulty, mode}` |
| POST | `/api/answer` | 答题 `{session_id, choice_index}` 或 `{session_id, text}` |
| GET | `/api/progress` | 我的进度 |
| GET | `/api/leaderboard` | 排行榜前 20 |
| POST | `/api/ai/review` | 大模型点评一句回答 |
| POST | `/api/ai/roleplay` | 大模型扮演 NPC 自由对话 |
| POST | `/api/ai/scene` | 按主题生成新场景 |

AI 接口"配了才开"：`deploy/.env` 填了 `ARK_API_KEY` 才可用，否则返回 503，主流程不受影响。

## 数据文件

- `scenes.json`：场景、台词、选项、点评、关键词，全部离线存储；新增场景只需追加一个对象。
- `save.json`：解锁进度、各场景最高分、练习场次、最后练习时间。
- `leaderboard.json`：按得分率排序的前 5 条本地记录。
- `app.log`：`时间 | 动作 | 详情`，记录启动、开局、结算、重开、AI 陪练与退出。

## 版本记录

- **v1.0.0**（2026-12-04）：6 个场景、选项模式、计分点评、机会机制、场景解锁、JSON 存档。
- **v1.1.0**（2026-12-04）：新增难度档位、自由输入模式与语法纠错、连击统计、排行榜、
  操作日志、AI 陪练与逐句点评、`h` 帮助；场景扩充到 8 个并按难度重排解锁顺序；
  修复 v1.0 中中文场景名在列表里对不齐的问题（`ui.pad`）；补充"输入非法值不崩溃"的统一入口。

- **v2.0.0**（2026-12-04）：新增网站版。FastAPI 提供 REST 接口与会话管理，前端为移动优先单页，
  手机和电脑都能访问；进度按玩家 ID 落盘；接入 `review / roleplay / scene` 三个大模型接口，
  补充 Docker 与云服务器部署方案。

## 仓库

<https://github.com/Jkkkk0313/english-talk-quest>

## 作者

江开 · 青岛城市学院 人工智能 262 班