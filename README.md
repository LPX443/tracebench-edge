# TraceBench · 多工具设备排障 Agent

**光照指令从 `LIGHT 512` 改成 `LIGHT 1024`，为什么亮度还停在 5%？** 查询 E102，逐条查看指令和手册依据，最后决定是否把诊断转成工单。

[**在线演示 · 10 个场景**](https://lpx443.github.io/tracebench-edge/#agent)　[单文件演示](https://github.com/LPX443/tracebench-edge/raw/refs/heads/main/docs/demo.html)　[逐题评测](reports/agent.json)　[快速启动](#本地运行)　[API 与设计](docs/agent.md)

Python · FastAPI · SQLite · Qwen3 4B · llama.cpp · Function Calling · BGE · ONNX Runtime

![E102 的日志、亮度状态、越界输入与两条手册依据](docs/images/agent.png)

## 一分钟体验

1. **核对异常**　点上图对应页面右侧的两条 `LIGHT` 指令。512 对应 5%，1024 超出 0–1023 的允许范围，第二条指令无效。按 S7 保留上次设置，和 ADC 读取失败时采用 3% 的情况不同。
2. **跟进问题**　打开 S3、S7 原文，对照建议。生成工单草稿，先取消一次，再确认创建并标记解决。静态演示仅在当前页面演练，刷新即清空。
3. **看模型犯错**　在“Agent 评测”展开 A15。问题只说“刚才发的那串指令”，模型给出了用户没有发送的命令。校验层要求补充输入，避免把虚构的序列拿去回放。
4. **本机多轮对话**　启动本地版，依次输入“上次报警持续多久？”、“编号 E104”、“生成工单草稿”。核对报警持续 4 秒后再提交。待确认草稿和工单保存在本机 SQLite。

在线排障页面回放的是本机实测记录，支持交互查看每一步，浏览器不会运行 Qwen。任意问题、追加指令、会话恢复及持久工单需要本地服务。6 条日志与评测题均为合成样例，系统不操作真实硬件，也不向外部系统派单。

## LangGraph 工作流

[工作流源码](tracebench/agent.py) · [分支测试](tests/test_agent.py) · [逐轮节点路径与模型输出](reports/agent.json)

本机服务为每个 Agent 编译一次 StateGraph。每次调用使用独立状态，规划器核对上一轮上下文和参数后选择分支。可在工具调用面板查看本轮路径。静态网页展示这次本机运行的回放。

```mermaid
flowchart LR
  A[plan 规划与校验] --> B[event 查日志]
  A --> C[replay 指令回放]
  A --> D[manual 手册问答]
  A --> E[clarify 追问或拒答]
  A --> F[draft 复用上次诊断]
  B -->|有记录| C
  B -->|编号无效| H[persist 保存本轮]
  D -->|缺证据| H
  D -->|有依据| G[compose 组织事实与建议]
  C --> G
  E --> H
  F --> H
  G --> H
```

例如 E102 走 plan → event → replay → compose → persist。E999 在日志查询后直接记录澄清信息，跳过模拟。工作流可保存草稿，只有图外独立的确认接口能创建工单。会话版本冲突由 SQLite 持久化层处理。

## 工具执行与评测

模型通过原生工具调用提出一个动作。服务端用 Pydantic 校验参数，核对事件编号、原始指令、顺序及上一轮上下文。日志查询会触发模拟回放和手册检索。亮度、鸣响与时长由状态机计算，模型根据证据提出核对建议。建议校验失败时显示规则建议。模型没有确认工单的工具。

| 自建回归集 | Qwen3 4B 原始提案 | 加入参数、上下文与权限校验后 |
| --- | ---: | ---: |
| 动作选择正确 | 16 / 20 | 20 / 20 |
| 工具和参数全部匹配 | 10 / 12 | 12 / 12 |

[20 道单轮题](data/agent_cases.json)中，12 道需要参数，另 8 道应追问或说明范围。动作含查事件、回放、查手册、追问、超出范围。5 组多轮流程另行测试工单等功能。实测 20/20 道通过单轮任务检查，5/5 组通过多轮流程检查。[查看原始输出、耗时和失败样例](reports/agent.json)。

任务完成要求最终动作和参数正确、执行路径符合预期、关键事实词命中、证据有无符合预期且无意外草稿。检查不涵盖每句建议的语义正确性。开发中已查看这些题目，以上是回归结果，不能外推为真实客服准确率。模型运行环境和复现命令见 [实验说明](docs/agent.md)。

## 其他工作台

- [设备问答](https://lpx443.github.io/tracebench-edge/#ask)　浏览器里可以输入 `SET 27 60 后灯是什么颜色，会响几次？`，查看 BM25 与规则计算。
- [指令回放](https://lpx443.github.io/tracebench-edge/#replay)　检查状态切换、LED 颜色及报警持续时间。本机可以编辑指令序列。
- [检索评测](https://lpx443.github.io/tracebench-edge/#evaluate)　选“仅看漏检”，打开 D02。混合检索找到了灯色和阈值，却漏掉蜂鸣器章节。查看设备规则如何补入依据。
- **资料库**　本机可上传自己的 TXT、Markdown 或文本型 PDF，在“设备问答”切换资料。排障助手仅使用内置手册和示例设备规则。

## 本地运行

推荐 Python 3.11–3.13。Windows 安装 Python 后可双击 `start.cmd` 启动基础版，或运行 `start.cmd bge` 下载并启用中文向量模型。首次安装依赖需要联网。

```bash
git clone https://github.com/LPX443/tracebench-edge.git
cd tracebench-edge
python -m venv .venv
# Windows PowerShell 使用 .\.venv\Scripts\Activate.ps1
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m tracebench --open
```

打开 [本机工作台](http://127.0.0.1:8710)。基础版使用 BM25、原文摘录和设备计算。要启用 BGE，请先停止服务，再执行下面三行。

```bash
python -m pip install -r requirements-bge.txt
python -m tracebench.embeddings
python -m tracebench --open
```

下载器固定 [BGE 中文小模型的 ONNX 版本](https://huggingface.co/Xenova/bge-small-zh-v1.5/tree/75c43b069aac4d136ba6bc1122f995fedcfd2781)，校验权重和分词器的 SHA-256。模型文件不随仓库分发。安装完成后，检索和评测均可用 CPU 离线运行。

### 本机模型版

按上面的命令准备虚拟环境并停止基础服务。Windows x64 可以运行以下命令下载本地模型，约需 2.6 GB 下载空间。默认使用 Vulkan，支持 `start-agent.cmd --cpu`。已有文件会校验后复用。

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-bge.txt
.\.venv\Scripts\python.exe -m tracebench.embeddings
.\.venv\Scripts\python.exe -m tools.setup_agent
.\start-agent.cmd
```

如果模型下载较慢，可给 `tools.setup_agent` 加 `--mirror`，改用 ModelScope 下载同一份 GGUF。脚本校验 llama.cpp 压缩包和权重的 SHA-256。BGE 可省略，此时检索只用 BM25。已有本机兼容服务的其他系统可参阅 [本地模型接口](docs/agent.md)。首次推理可能需要等待。退出时在服务窗口按 Ctrl+C。

<details><summary>可选的 Ollama 本地生成与 Docker 运行方式</summary>

若本机已有 Ollama 服务及已下载的模型，启动工作台前将 `TRACE_OLLAMA_MODEL` 设为本机模型名。PowerShell 可用 `$env:TRACE_OLLAMA_MODEL="本机模型名"`。在问答框勾选“本地生成”，服务才会向 `127.0.0.1:11434` 发送问题和候选段落。生成结果必须给出候选集合内的引用编号，格式错误、超时或引用越界时回退原文。引用存在不能保证生成内容正确。默认评测关闭生成。

Docker 基础版只发布到本机。容器销毁后，如需保留上传文字，应自行挂载数据目录。

```bash
docker build -t tracebench .
docker run --rm -p 127.0.0.1:8710:8710 tracebench
```

</details>

## 为什么先找证据，再做计算

| 部分 | 设计与取舍 |
| --- | --- |
| [检索](tracebench/search.py) | 中文字二元组加英文指令和数字做 BM25。BGE 的 512 维 CLS 向量经 L2 归一化，以点积计算余弦相似度。RRF 按名次融合两路候选，无需把分值当作同一量纲。 |
| [设备计算](tracebench/device.py) | 按指令顺序维护温湿度、光照来源、读数有效性和有限事件队列。计算所需的规则章节优先加入证据。|
| [回答](tracebench/answer.py) | 缺少必要输入时追问，已知资料空白时说明不足。其他问题默认返回原文，可选本机生成。设备规则只对内置手册生效。|
| [文档](tracebench/library.py) | 按页切分，每段最多 340 字符，相邻段重叠 36 字符。SQLite 存储抽取的文本和位置，最多缓存四份索引。|
| [评测](tracebench/evaluate.py) | 记录逐题检索、缺失章节、期望动作、参考答案与实际输出。运行问答时不按题号查询参考答案。|

![按题查看两种典型漏检](docs/images/evaluate.png)

## 复现实验

以下检索评测使用独立的题库，含 9 段设备说明和 20 道手工设计的回归题，含 12 道可答、4 道追问和 4 道资料不足。开发时已查看两组题目，`test` 是回归分组。以下数字只描述当前数据，无法反映新设备或真实用户的正确率。

| 方法 | 开发组 · 10 道可答 | 回归组 · 2 道可答 | 全部 · 12 道可答 |
| --- | ---: | ---: | ---: |
| 字符重叠 | 7 | 2 | 9 |
| BM25 | 7 | 2 | 9 |
| BGE 向量 | 8 | 2 | 10 |
| BM25 + BGE，RRF | 8 | 2 | 10 |
| 混合检索 + 设备规则 | 10 | 2 | 12 |

**完整证据覆盖 @3** 要求前三条中包含所有必需章节，多章节题缺任意一条即算漏检。最后一行允许计算模块补入依赖章节，所以单列为完整流程。基础版加规则也能覆盖这 12 道题。这里没有证据表明向量融合优于单独 BGE。动作判断在 20 道题上匹配 20 道，回答文本仍然需要逐题核对。

- D01 的前三条缺少 S2，能找到蜂鸣说明，却无法解释为什么恰好在 27 ℃、60% 时触发。
- D02 的前三条缺少 S6。识别出 `SET` 后，计算模块按问题中的灯色与声音需求引用 S2、S5、S6。
- [无模型报告](reports/lexical.json)与[含 BGE 报告](reports/bge.json)可对照。复现时不同 CPU 和推理库可能产生轻微排名变化。

```bash
python -m pip install httpx
python -m unittest discover -s tests -v
python -m tracebench.evaluate --mode lexical --out reports/lexical.json
python -m tracebench.agent_eval
# 以下两条需要安装 BGE 依赖和模型
python -m tracebench.evaluate --mode bge --out reports/bge.json
python -m tools.demo
```

## 指令与边界

![逐步回放无效指令和报警事件](docs/images/replay.png)

| 输入示例 | 语义 |
| --- | --- |
| `SET 27 60` | 手动温湿度，取值 0–60 ℃ 和 0–100% RH，越界保留上次设定 |
| `LIGHT 512`、`LIGHT AUTO` | 手动光照取 0–1023 的整数，或单独恢复光照实测 |
| `AUTO`、`LOG` | 两路恢复实测，或记录当前事件快照 |
| `SAMPLE 24 56`、`ADC 512`、`ADC ERR` | **模拟输入**，分别注入实测温湿度、光照和光照读数异常 |
| `WAIT 7` | **模拟输入**，将时钟推进 7 秒，在本次观测时检查读数是否过期 |

这是单用户本机原型。模拟器不向硬件发送任何指令。只处理有权使用的可信文件，每份限 3 MB、36,000 字符，PDF 最多 40 页，扫描件需先做 OCR。上传内容以文本形式保存在 `.local/`，从资料库移除可删除数据库记录。仓库仅包含改写后的教学设备说明、设计题目和合成指令，未包含原始课件、私有文档或用户上传记录。
