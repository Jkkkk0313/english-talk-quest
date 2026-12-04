# 各版本完整代码（可直接对照）

这里按版本各存一份**完整可运行的代码**，不是截图，也不是只留改动片段。每个目录就是当时那一版仓库的全部源码，双击/解压出来就能跑。

| 目录 | 对应 Git 标签 | 说明 | 怎么运行 |
| --- | --- | --- | --- |
| `v1.0/` | `v1.0` | 终端版第一版：8 个模块、选项模式、存档、排行榜 | `python main.py` |
| `v1.1/` | `v1.1` | 终端版改进版：加语法纠错、三档难度、自由输入判分、连击 | `python main.py` |
| `v2.1.0/` | `v2.1.0` | 网站版：FastAPI 后端 + 9 个接口 + 手机页面 + 三个 AI 能力 | `pip install -r web/requirements.txt` 后 `python -m uvicorn web.app:app` |
| `v3.0/` | `v3.0.0` | 静态网页版：判分搬到浏览器，GitHub Pages 上线 | 打开 `index.html` |
| `v3.1/` | `v3.1.0` | 现在线上这一版：深绿配色 + AI 接入设置表单 | 打开 `index.html` |

`v3.0` 与 `v3.1` 这两个目录只放网页版四个文件（`index.html`、`app.js`、`style.css`、`scenes.json`），因为后面版本的终端部分没有变；要完整仓库请用 Git 切标签。

## 差异文件

每个 `.diff` 是相邻两版的统一差异（unified diff），用 VS Code、GitHub 网页或 `git apply --stat` 都能看：

- `改动_v1.0到v1.1.diff` — 老师要的两个版本，重点看 `grammar.py`（新增语法规则）、`game.py`（难度与连击）、`main.py`（自由输入流程）
- `改动_v1.1到v2.1.0.diff` — 从命令行到网站
- `改动_v2.1.0到v3.0.0.diff` — 后端判分用 JS 复刻，搬进浏览器
- `改动_v3.0到v3.1.diff` — 这次改版：配色 + AI 设置表单 + 直连模型

## 用 Git 自己核对（答辩现场最稳的一种）

```bash
git log --oneline --decorate          # 能看到 v1.0 / v1.1 / v2.1.0 / v3.0.0 / v3.1.0 五个标签
git diff v1.0 v1.1                    # 直接看两个版本的全部代码差异
git diff v1.0 v1.1 -- game.py         # 只看某一个文件
git show v1.0:game.py                 # 看某一版里某个文件的原始内容
git checkout v1.0                     # 切到旧版本，跑 python main.py
git checkout main                     # 切回来
```

一句话说明：v1.0 是"能玩"，v1.1 是"能判对、能纠错、能自由输入"，v2.1.0 加了网站和 AI，v3.0 变成不用服务器的静态站，v3.1 是界面改版。每一版都能单独跑起来。