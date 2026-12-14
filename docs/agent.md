# 从异常记录到确认工单

[工作台](https://lpx443.github.io/tracebench-edge/) · [返回 README](../README.md) · [评测数据](../reports/agent.json)

## 请求如何执行

```mermaid
flowchart TD
  A[用户问题与上轮摘要] --> B[本机模型提出函数调用]
  B --> C[参数校验与权限检查]
  A -->|未启用模型或超时| C
  C --> D[查询合成事件]
  D --> E[指令回放]
  C --> E
  E --> F[检索手册与补入依赖章节]
  C --> F
  C --> G[追问或说明范围]
  F --> H[确定性事实与带依据的建议]
  H -->|用户要求记录| I[待确认草稿]
  C -->|已有诊断且要求开单| I
  I -->|单独确认请求| J[本机 SQLite 工单]
  I -->|取消或新一轮对话| K[草稿失效]
```

[规划器](../tracebench/planner.py)只向模型开放四个工具，以及追问和范围外两种动作。每轮只接受一个函数调用，后续工具由[执行器](../tracebench/agent.py)按依赖顺序调用。在页面展开“工具调用”查看参数，在“查看决策”对照原始提案和最终动作。模型不可用时，规则可处理编号、模拟指令、常见手册话题和建单请求。

| 工具 | 输入 | 数据来源和限制 |
| --- | --- | --- |
| `event` | 事件编号 | SQLite 参数化查询，包含 [6 条合成事件](../data/incidents.json)。不存在的编号要求核对 |
| `replay` | 有序指令列表 | 最多 16 条。保留重复与越界值，按顺序计算状态、鸣响、亮度和事件时长 |
| `manual` | 手册话题或上游计算的章节依赖 | 对 9 个内置段落使用 BM25，启用 BGE 时按 RRF 融合。分别显示检索排名与必需章节 |
| `draft` | 当前会话中已有的诊断 | 复用事实、原始指令、手册引用、处理建议。模型无法指定其他会话或直接提交 |

**E102 的关键差异**　第一条 `LIGHT 512` 将光照来源切到手动，亮度为 1 + ⌊9 × 512 / 1023⌋ = 5%。第二条 `LIGHT 1024` 越界，设备保留原值。对比 E105，模拟 ADC 读数无效后切回实测，才会采用 3%。可在本机追问“接着发 LIGHT 1023”，观察最后一步是否变成 10%。

**回退和边界**　模型建议须给出可用章节编号，新增数字应来自事实或被引用片段。服务还检查格式和部分与已知行为冲突的说法。建议校验不能验证所有语义。模拟输入可重放，真实设备操作、外部派单和跨会话查询均不在模型能力内。

## 本地接口

启动本地版后，访问 `http://127.0.0.1:8710`。示例仅用 Python 标准库，最后一步取消草稿，不会创建正式工单。

```python
import json
from urllib.request import Request, urlopen

def call(path, body=None, method=None):
    data = None if body is None else json.dumps(body).encode()
    req = Request("http://127.0.0.1:8710/api/agent/" + path, data=data,
                  headers={"Content-Type": "application/json"}, method=method)
    with urlopen(req, timeout=150) as res:
        return json.load(res)

chat = "chats/" + call("chats", {})["id"]
for question in ("查 E102", "接着发 LIGHT 1023", "生成工单草稿"):
    turn = call(chat + "/ask", {"question": question, "use_model": True})
    print(turn["text"], turn["trace"])
call(chat + "/drafts/" + turn["draft_id"], {"decision": "cancel"})
print(call(chat)["tickets"])  # []
```

| HTTP | 路径（省略 /api/agent） | 行为 |
| --- | --- | --- |
| GET | `/info`、`/report` | 当前模型配置、示例事件或随仓库附带的评测报告 |
| POST | `/chats` | 创建会话 |
| GET | `/chats/{sid}` | 最近 30 轮、待确认草稿和本会话工单 |
| POST | `/chats/{sid}/ask` | 输入 1–320 字，`use_model=false` 可单次跳过模型 |
| POST | `/chats/{sid}/drafts/{did}` | `decision` 可选 `submit` 或 `cancel` |
| PATCH | `/chats/{sid}/tickets/{tid}` | `state` 取 `resolved` 或 `open` |

[存储层](../tracebench/cases.py)用版本号拒绝旧轮次覆盖新状态。确认采用 SQLite 写事务及草稿唯一约束，重复提交返回同一工单编号。新问题会使本会话旧草稿过期。接口按会话校验归属，未实现多用户身份认证。仅限本机单用户使用，请勿暴露到公网。浏览器保存最近会话入口，本机数据库保留完整记录。请用虚构数据测试。

## 本机模型与复现

Windows x64 安装步骤见 [本地运行](../README.md#本地运行)。[下载脚本](../tools/setup_agent.py)固定 llama.cpp b13265 Windows Vulkan 构建与 Qwen3-4B-Instruct-2507 的 Q4_K_M 量化权重并核对文件摘要。[启动器](../tracebench/runtime.py)使用 4096 上下文、单槽、仅回环地址。生成温度为 0，单次模型请求最多生成 220 个 token。权重与本机数据库均不随仓库分发。

如果已有支持 OpenAI 兼容 Chat Completions 的本机推理服务，请启用工具调用和 JSON 对象输出。将 `TRACE_AGENT_PORT` 设为端口，`TRACE_AGENT_MODEL` 设为模型别名，执行 `python -m tracebench --open`。应用只请求 `127.0.0.1`，浏览器不能指定目标地址。基础 Docker 镜像使用规则和 BM25，不带模型服务。

**复现报告**　保持 `start-agent.cmd` 运行，在同一仓库新开 PowerShell 窗口。评测创建独立的临时数据库，不读取用户会话。

```powershell
$env:TRACE_AGENT_PORT="18763"
.\.venv\Scripts\python.exe -m tracebench.agent_eval --model --bge --out .local/experiment.json --scenarios .local/scenarios.json
```

- 只验证规则分支时运行 `python -m tracebench.agent_eval`。退出码非零表示回归失败。模型评测要求显式指定 `--model`，若一次有效提案都未收到将终止。
- [报告](../reports/agent.json)使用本机 Qwen3 4B、Vulkan 和 CPU 上的 BGE ONNX。单轮延迟从接收问题开始，涵盖规划、工具和建议生成，不含服务启动、HTTP 往返和最终数据库写入。P95 使用最近秩方法。结果会随硬件与缓存变化。
- [单轮标注](../data/agent_cases.json)每题记录期望动作、参数和关键事实。工具参数匹配要求动作同名且参数完全一致，重复指令不能去重。多轮检查另计，覆盖补编号、追加越界输入、错误编号更正、重复提交与解决，以及拒绝跳过确认。
- 维护者更新公开回放时，将输出指向 `reports/agent.json` 与 `reports/scenarios.json`。检查结果只含合成问题和设备资料，再运行 `python -m tools.demo` 重建单文件演示。页面中的评测为随版本发布的记录。
