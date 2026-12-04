# 用 PyCharm 打开并运行

答辩电脑上只要装了 PyCharm 和 Python 3.10+，按下面三步就能跑，不需要联网。

## 一、打开项目

PyCharm → `File → Open`，选**解压后的项目根目录**（里面有 `main.py`、`代码/`、`文档/` 的那一层），不要单独打开 `代码/v1.1` 这种子目录，否则路径引用会找不到。

## 二、配置解释器

`File → Settings → Project: 英语对话练习游戏 → Python Interpreter`，选本机的 `python.exe`（3.10 及以上，因为代码里用了 `int | None` 这种写法）。

只有网站版 v2.1.0 需要装第三方库，在 PyCharm 底部的 Terminal 里执行一次：

```
pip install -r 代码/v2.1.0/web/requirements.txt
```

终端版 v1.0 / v1.1 纯标准库，静态版 v3.x 只要浏览器，都不用装东西。

## 三、运行

项目里已经带好 5 个运行配置，PyCharm 右上角的下拉框里直接能选：

| 配置名 | 跑什么 | 说明 |
| --- | --- | --- |
| 终端版 v1.1（改进版） | `代码/v1.1/main.py` | 演示主推，8 个场景、三种难度、自由输入判分与语法纠错 |
| 终端版 v1.0（初版） | `代码/v1.0/main.py` | 老师要看"改动前"，用这个 |
| 终端版 最新（根目录 main.py） | 根目录 `main.py` | 和 v1.1 功能一致，随仓库主线更新 |
| 网站版后端 v2.1.0（8000 端口） | `uvicorn web.app:app` | 起来后浏览器开 http://127.0.0.1:8000/ |
| 静态版 v3.1 本地预览（8001 端口） | `python -m http.server` | 起来后浏览器开 http://127.0.0.1:8001/ |

选中配置点绿色三角即可。也可以直接打开某个 `main.py`，右键 `Run 'main'`。

## 四、跑起来以后怎么操作

主菜单输入数字回车；进入场景后按提示输入选项字母（A/B/C…），自由输入模式直接打英文；`h` 看提示，`q` 退出本局，`0` 回主菜单或退出程序。

## 五、可能遇到的情况

- **控制台里 ☕ 之类的符号变成 `?`**：正常现象。`main.py` 顶部那四行会把当前控制台编不了的字符降级成 `?`，避免 PyCharm 默认 GBK 控制台报 `UnicodeEncodeError`，功能不受影响。
- **中文乱码**：`Settings → Editor → File Encodings`，把 Global / Project / Default 三处都设成 UTF-8。
- **报 `FileNotFoundError: scenes.json`**：把 `main.py` 单独复制出去跑了。每个版本目录要整份保留，`scenes.json` 和代码是同级的。
- **端口被占用**：改运行配置里的 `--port`，网站版记得同时改访问地址。
- **网站版白屏**：用 `http://127.0.0.1:8000/` 打开，不要直接双击 `web/static/index.html`，那个页面要靠后端接口取数据。