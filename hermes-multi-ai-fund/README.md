# Hermes Multi-AI Fund Terminal

一个本地优先的基金/ETF 短线观察终端，面向场外基金、ETF 联接和指数基金的看盘、提醒、搜索添加和 AI 辅助分析。

> 仅用于个人研究与提醒，不构成投资建议。

## 功能

- 我的基金侧边栏：按自定义优先级展示关注基金。
- 走势图终端：支持 `60分钟 / 日线 / 周线 / 月线` 切换。
- 图表交互：滚轮缩放、左键拖拽平移、双击重置。
- 添加基金：在侧边栏内搜索基金名称/代码，不遮挡主图表。
- 候选基金：可从搜索或新闻推荐中加入临时观察。
- 国际新闻判断：从新闻缓存/分析中生成宏观影响摘要。
- AI 问答：可配置 OpenAI 兼容接口，用于基金问答和分析。
- 本地服务：默认运行在 `http://127.0.0.1:8765/dashboard.html`。

## 项目结构

```text
config/                  配置文件
  targets.yaml           基金观察列表与刷新间隔
  models.example.yaml    模型配置示例
prompts/                 AI 提示词
src/                     Python 源码
reports/                 运行时生成的 dashboard/report，不提交到 Git
cache/                   数据缓存，不提交到 Git
start.sh                 Linux/WSL 一键启动
start_windows.bat        Windows 双击启动入口
requirements.txt         Python 依赖
```

## 快速开始

### 1. 安装依赖

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

如果你在中国大陆网络较慢，可以换 pip 镜像，例如：

```bash
pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
```

### 2. 启动本地服务

```bash
./start.sh
```

或者直接运行：

```bash
PYTHONPATH=src python3 src/app.py --serve --open --refresh-seconds 1800
```

打开：

```text
http://127.0.0.1:8765/dashboard.html
```

Windows + WSL 用户也可以双击：

```text
start_windows.bat
```

## 配置基金列表

编辑：

```text
config/targets.yaml
```

示例：

```yaml
strategy:
  refresh_seconds: 1800

funds:
  - id: gf-ndaq100
    fund_code: '270042'
    display_name: 广发纳斯达克100ETF联接人民币A
    market: us
    category: us_equity
    role: primary
    priority_rank: 1
```

## AI 配置

应用支持两层配置：

1. 页面右侧“设置”里保存的本应用模型配置。
2. 如果页面配置为空，可回退读取 Hermes 配置：`~/.hermes/config.yaml`。

也可以通过环境变量指定 Hermes 配置位置：

```bash
HERMES_CONFIG_PATH=/path/to/config.yaml ./start.sh
```

注意：

- 不要把真实 API Key 提交到 GitHub。
- `reports/frontend_model_settings.json` 会被 `.gitignore` 忽略。
- `config/models.example.yaml` 只是示例，不含真实密钥。

## 生成一次报告

```bash
PYTHONPATH=src python3 src/app.py
```

生成文件位于：

```text
reports/latest_report.json
reports/latest_telegram.txt
reports/dashboard.html
```

这些属于运行时产物，默认不提交到 Git。

## GitHub 发布建议

发布前建议执行：

```bash
python3 -m py_compile src/*.py
PYTHONPATH=src python3 src/app.py --no-html
```

然后提交：

```bash
git init
git add .
git commit -m "Initial release"
```

## 免责声明

本项目只做信息整理、图表展示和辅助分析，不保证数据实时性、完整性或准确性，不构成任何投资建议。
