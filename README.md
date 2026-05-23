# linggongMVP

> 当前版本：`v0.1.0`
> 状态：MVP 封版。后续优化、更多语言解析、调用图、向量检索、Web UI、hook 等能力都属于下一个版本。

linggongMVP 是一个给 AI 编程助手使用的“代码事实查询工具”。

它会扫描一个目标项目的源码，把类、函数、字段、接口、组件、Hook、继承关系等事实写入项目本地的 SQLite 数据库。之后 AI 在改代码前可以先查询这些事实，减少“凭记忆猜字段、猜函数、猜文件位置”的问题。

English version: [README.en.md](README.en.md)

---

## 1. 它能解决什么问题

AI 写代码时常见问题：

- 以为某个类、字段、函数存在，但实际上不存在。
- 把 Python 模型、TypeScript 类型、React 组件的名字或位置记错。
- 修改代码前没有先定位真实实体，导致改错文件。
- 修改后没有重新同步事实，后续继续用旧信息。

linggongMVP 的作用是提供一个可查询的代码事实层：

- `search_code`：搜索实体是否存在、在哪里、是什么类型。
- `get_entity_detail`：查看实体详情，包括签名、字段、关系和文件位置。
- `sync_codebase`：重新扫描项目源码，刷新知识库。

---

## 2. 当前支持范围

支持解析：

- Python：`class`、`model`、`enum`、`function`、`method`、`field`、`api_endpoint`、本地 `import`
- TypeScript / TSX：`interface`、`type_alias`、`enum`、`function`、`component`、`hook`、`field`、本地 `import`
- 关系：`has_field`、`inherits`

不支持，也不承诺支持：

- 自动接口一致性证明
- 调用图、影响范围分析
- 向量检索
- Web UI
- 自动安装 Claude Code 配置
- 自动安装 git hook
- 全局共享知识库
- Markdown / YAML / JSON 的语义索引

---

## 3. 安装

进入 linggongMVP 本体目录：

```powershell
cd D:\study\AIProject\20260521LingGongMVP\linggongmvp
```

安装：

```powershell
pip install -e .
```

确认安装成功：

```powershell
linggong-mvp --help
```

应该看到三个命令：

```text
Commands:
  init-project
  serve
  sync
```

如果命令不存在，说明当前 Python 环境没有安装本项目。请确认你激活的是正确环境，然后重新执行 `pip install -e .`。

---

## 4. 初始化一个目标项目

假设你要让 linggongMVP 扫描这个项目：

```text
D:\study\AIProject\20260507myselfAgentDesign\linggong
```

执行：

```powershell
linggong-mvp init-project --project-root D:\study\AIProject\20260507myselfAgentDesign\linggong
```

会在目标项目里生成：

```text
CLAUDE.md
.claude/
  rules/
    linggongMVP-core.md
    project-context.md
.linggongMVP/
  config.yaml
  prompts/
    role-implementer.md
    role-reviewer.md
    phase-context.md
    git-policy.md
```

说明：

- 已存在的文件不会被覆盖。
- `.linggongMVP/knowledge.db` 是同步生成物，不建议提交到 git。
- `CLAUDE.md` 和 `.claude/rules/*.md` 是给 Claude Code / AI 助手看的项目规则。

---

## 5. 配置扫描范围

打开目标项目的：

```text
.linggongMVP/config.yaml
```

默认模板适合 `src/` 布局。如果你的项目不是 `src/` 布局，需要手动调整。

例如目标项目代码结构是：

```text
linggong/
dashboard/src/
tests/
```

可以配置为：

```yaml
project:
  root: "."

parse:
  include:
    - "linggong/**/*.py"
    - "tests/**/*.py"
    - "dashboard/src/**/*.ts"
    - "dashboard/src/**/*.tsx"
  exclude:
    - "**/.git/**"
    - "**/.venv/**"
    - "**/node_modules/**"
    - "**/__pycache__/**"
    - "**/.pytest_cache/**"
    - "**/.tmp/**"
    - "**/dist/**"
    - "**/build/**"
    - "**/*.egg-info/**"

storage:
  db_path: ".linggongMVP/knowledge.db"
```

如果同步后 `files_scanned` 是 `0`，通常就是 include 写错了。

---

## 6. 同步代码事实

执行：

```powershell
linggong-mvp sync --project-root D:\study\AIProject\20260507myselfAgentDesign\linggong
```

成功时会输出 JSON：

```json
{
  "ok": true,
  "sync_version": "20260524T000000.000000Z",
  "stats": {
    "files_scanned": 100,
    "nodes_count": 500,
    "edges_count": 100,
    "errors_count": 0
  },
  "errors": [],
  "duration_ms": 1234
}
```

重点看：

- `ok` 是否为 `true`
- `files_scanned` 是否大于 `0`
- `nodes_count` 是否大于 `0`
- 是否生成 `.linggongMVP/knowledge.db`

---

## 7. 不接 MCP，先用脚本验证查询

同步完成后，可以直接用 Python 脚本调用工具函数。

在目标项目根目录执行：

```powershell
@'
from pathlib import Path
from linggong_mvp.tools import search_code_tool

root = Path(".")

result = search_code_tool({"name": "ProjectManager"}, root)
print(result)
'@ | python
```

如果能看到 `items` 里有实体，说明知识库可查。

按类型过滤：

```python
search_code_tool({"name": "ProjectManager", "type": "class"}, root)
```

查详情：

```powershell
@'
from pathlib import Path
from pprint import pprint
from linggong_mvp.tools import search_code_tool, get_entity_detail_tool

root = Path(".")

search = search_code_tool({"name": "ProjectManager", "type": "class"}, root)
entity_id = search["items"][0]["id"]

detail = get_entity_detail_tool({"entity_id": entity_id}, root)
pprint(detail)
'@ | python
```

---

## 8. 接入 Claude Code MCP

在目标项目根目录创建 `.mcp.json`：

```json
{
  "mcpServers": {
    "linggongMVP": {
      "type": "stdio",
      "command": "python",
      "args": [
        "-m",
        "linggong_mvp",
        "serve",
        "--project-root",
        "D:\\study\\AIProject\\20260507myselfAgentDesign\\linggong"
      ],
      "env": {}
    }
  }
}
```

如果 Claude Code 找不到 `python` 或找不到包，建议把 `command` 改成你的 Python 解释器完整路径，例如：

```json
"command": "D:\\AI\\Miniconda\\miniconda3\\envs\\linggongAgent\\python.exe"
```

然后在目标项目根目录启动 Claude Code：

```powershell
claude
```

进入 Claude Code 后执行：

```text
/mcp
```

应该能看到 `linggongMVP`。

注意：`linggong-mvp serve` 是 MCP stdio server。手动在终端运行时没有输出、一直等待是正常现象；它应该由 MCP 客户端启动。

---

## 9. 推荐 AI 使用规则

建议把下面规则写入目标项目的 `.claude/rules/linggongMVP-core.md`：

```markdown
# linggongMVP Core Rules

在修改代码前：

1. 先调用 linggongMVP 的 `search_code` 查询相关类、函数、字段、组件或类型。
2. 对将要使用的实体调用 `get_entity_detail`，确认签名、字段和文件位置。
3. 如果查询不到，不要猜测；先说明缺失事实，再决定新增或改用现有实体。
4. 如果代码事实库可能过期，运行 `sync_codebase`。
5. 修改代码后运行 `linggong-mvp sync --project-root <目标项目路径>`。
6. 同步后重新查询被修改的实体，确认知识库已刷新。
```

---

## 10. 常见问题

### `linggong-mvp --help` 看不到 `serve`

说明安装的不是最新版本。重新安装：

```powershell
pip install -e .
```

### `DATABASE_NOT_FOUND`

说明还没有同步，先执行：

```powershell
linggong-mvp sync --project-root <目标项目路径>
```

### 搜不到实体

按顺序排查：

1. 实体是否真的存在。
2. 文件后缀是否是 `.py`、`.ts`、`.tsx`。
3. `.linggongMVP/config.yaml` 的 include 是否覆盖该文件。
4. 文件是否被 exclude 排除了。
5. 是否重新运行过 `sync`。

### `python -m pytest` 因 Temp 权限失败

指定项目内临时目录：

```powershell
New-Item -ItemType Directory -Force .tmp | Out-Null
python -m pytest --basetemp .tmp\pytest
```

---

## 11. 仓库状态

本版本已冻结为 `v0.1.0`。

本仓库只保留源码、测试、模板和文档，不提交以下产物：

- `__pycache__/`
- `.pytest_cache/`
- `.tmp/`
- `*.egg-info/`
- `build/`
- `dist/`
- `.linggongMVP/knowledge.db`

后续如需继续优化，请新开版本，不直接在 `v0.1.0` 语义上追加功能。
