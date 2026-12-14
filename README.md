# TraceBench · 设备问答与检索评测

**从一句“为什么只响三声？”追到手册依据、设备状态和漏检原因。**

[**在线体验**](https://lpx443.github.io/tracebench-edge/) · [离线演示](https://github.com/LPX443/tracebench-edge/raw/refs/heads/main/docs/demo.html) · [逐题评测结果](reports/bge.json) · [指令回放示例](samples/serial.txt) · [复现实验](#复现实验)

Local Chinese device QA with evidence retrieval, deterministic command replay and a reproducible evaluation suite. Python · FastAPI · SQLite · ONNX Runtime · JavaScript

![输入 SET 27 60 后查看模拟设备、回答和引用](docs/images/ask.png)

## 用一分钟看懂项目

1. **设备问答**　输入 `SET 27 60 后灯是什么颜色，会响几次？`。两组灯均为红色，进入双超限时响三声。展开引用核对阈值、灯色和蜂鸣器规则。
2. **指令回放**　连续输入两次 `SET 27 60`，观察第二次的鸣响次数。再输入 `LIGHT 512` 和 `LIGHT 1024`，检查无效命令是否保留 5% 的亮度。
3. **检索评测**　选“仅看漏检”，打开 D02。混合检索找到了灯色和阈值，却漏掉蜂鸣器章节。设备计算模块把用到的规则和章节一起返回。
4. **资料库**　在本地服务中上传自己的 TXT、Markdown 或文本型 PDF，切换到这份资料提问。自定义文档独立检索，不会套用内置设备的规则。

[单文件演示](docs/demo.html)保存了五个真实运行样例、一次指令回放和三组评测视图。打开后可切换问题、展开引用、筛选漏检、下载 JSON。自定义问题可直接使用浏览器 BM25，输入一组 SET 数字还可实时计算灯色与鸣响。完整的 BGE 检索、自定义指令回放、文档导入和重新评测需要启动 Python 服务。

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

内置 9 段设备说明和 20 道手工设计的回归题，含 12 道可答、4 道追问和 4 道资料不足。开发时已查看两组题目，`test` 是回归分组。以下数字只描述当前数据，无法反映新设备或真实用户的正确率。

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
