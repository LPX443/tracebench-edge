"""Tool execution graph. Only a separate HTTP confirmation can write a ticket."""

import re
import time

from .answer import ask, ordered
from .device import replay
from .planner import ERRORS, decide, inputs, wants_ticket
from .search import sorted_scores

TOPIC_IDS = {
    "sampling": "S1",
    "threshold": "S2",
    "brightness": "S3",
    "screen": "S4",
    "led": "S5",
    "buzzer": "S6",
    "command": "S7",
    "storage": "S8",
    "sensor": "S9",
}


def evidence_for(steps):
    ids = []
    for row in steps:
        if not row["valid"]:
            ids.append("S7")
        if row["display"] == "OLD":
            ids.extend(["S2", "S4"])
        op = row["command"].split()[0]
        if op in {"LIGHT", "ADC"}:
            ids.extend(["S3", "S7"])
        if op in {"SET", "SAMPLE"}:
            ids.extend(["S2", "S6", "S5"])
        if op in {"LOG", "WAIT"}:
            ids.append("S8")
        if op == "AUTO":
            ids.append("S7")
    return ordered(ids)


def summarize(result):
    rows = result["steps"]
    last = rows[-1]
    changes = [row for row in rows if row["command"].startswith(("SAMPLE ", "SET "))]
    failures = [row for row in rows if not row["valid"]]
    facts = []
    if failures:
        bad = failures[-1]
        facts.append(
            f"第 {rows.index(bad) + 1} 步 {bad['command']} 无效。{bad['info']}。"
        )
    if any(r["command"].startswith(("LIGHT", "ADC", "AUTO")) for r in rows):
        adc = last["adc"]
        src = (
            f"有效光照值为 {adc}" if adc is not None else "尚无有效光照读数，使用保底值"
        )
        facts.append(f"{src}，当前亮度为 {last['brightness']}%。")
    if last["display"] == "OLD":
        facts.append(
            "温湿度实测样本已超过 6.5 秒，屏幕显示 OLD，不能据此判断传感器损坏。"
        )
    elif changes:
        if last["reading"] is not None:
            temp, hum = last["reading"]
            facts.append(f"温度 {temp:g} ℃，湿度 {hum:g}% RH，状态为{last['state']}。")
        else:
            facts.append("当前没有有效的温湿度读数。")
        facts.append(
            "各步鸣响次数依次为 " + "、".join(str(r["beeps"]) for r in rows) + "。"
        )
        if (
            len(rows) > 1
            and last["state"] == rows[-2]["state"]
            and last["state"] in {"仅温度超限", "仅湿度超限", "温湿度双超限"}
        ):
            facts.append("报警状态未改变，所以没有重复鸣响。")
    durations = [e for e in result["events"] if e["kind"] == "END"]
    if durations:
        event = durations[-1]
        facts.append(
            f"最近结束的{event['state']}报警在模拟时钟上持续 {event['duration']:g} 秒。"
        )
    if not facts:
        facts.append(last["info"] + "。")
    if failures:
        tip = "核对输入范围，再用合法参数回放。无效命令会保留先前设置。"
        if failures[-1]["command"].startswith("LIGHT "):
            tip = "请将 LIGHT 参数改为 0–1023 内的整数再回放。可用 LIGHT 1023 验证亮度是否升到 10%。"
    elif last["display"] == "OLD":
        tip = "核对最近一次采样时间及后续读数，检查传感器连接和握手日志。"
    elif last["adc"] is None and any(r["command"] == "ADC ERR" for r in rows):
        tip = "请先核对 ADC ERR 之后是否收到有效读数。恢复实测后，只有有效的光照读数才能替代 3% 保底亮度。"
    elif changes:
        tip = "请逐步核对报警状态是否切换。状态持续不变时，蜂鸣器只响一组。"
    else:
        tip = "对照回放中的状态变化与手册规则，逐步核对原始记录。"
    return "".join(facts), tip


def explain_missing(q):
    ids, ops = inputs(q)
    if len(ids) > 1:
        return "请每次给一个事件编号，避免混用不同设备的记录。"
    if len(ops) > 16:
        return "每次最多回放 16 步，请缩短输入后重试。"
    if re.search(r"(?i)(?:SET|SAMPLE|LIGHT|WAIT|ADC)\s", q):
        return "请核对每条指令的参数和长度，例如 LIGHT 512、SET 27 60。未执行不完整的序列。"
    if "灯" in q:
        return "请补充哪组灯、具体颜色和当时的温湿度，或提供事件编号。"
    if "指令" in q or "复现" in q:
        return "请贴出完整指令和顺序，例如 SET 24 55、SET 27 60。"
    return "请补充事件编号（如 E102）或原始指令，我需要先核实记录。"


class Agent:
    def __init__(self, store, index, model=None):
        self.store = store
        self.index = index
        self.model = model

    def respond(self, sid, question, use_model=True):
        q = question.strip()
        if not q or len(q) > 320:
            raise ValueError("请输入 1–320 个字符")
        started = time.perf_counter()
        version, prev = self.store.context(sid)
        model = self.model if use_model else None
        plan, meta = decide(q, prev, model)
        turn = {
            "question": q,
            "plan": meta,
            "trace": [],
            "evidence": [],
            "advice": None,
            "diagnosis": None,
            "event": None,
            "simulation": None,
            "status": "answer",
        }
        context = {}
        draft = None

        def record(tool, args, out):
            turn["trace"].append({"tool": tool, "args": args, "result": out})

        def finish():
            turn["elapsed_ms"] = round((time.perf_counter() - started) * 1000)
            self.store.append(sid, version, context, turn, draft)
            return turn

        if plan.name in {"clarify", "unsupported"}:
            turn["status"] = plan.name
            turn["text"] = (
                explain_missing(q)
                if plan.name == "clarify"
                else "现有工具仅支持设备手册、模拟回放、示例日志和本机工单。暂时无法核实这个请求。"
            )
            if plan.name == "clarify":
                context = {"awaiting": q, "wants_draft": wants_ticket(q)}
            return finish()
        if plan.name == "draft":
            context = prev
            draft = prev["diagnosis"]
            turn.update(
                text="已根据上一次诊断准备工单草稿。核对内容后再确认，工单只保存在本机。",
                diagnosis=draft,
                evidence=[self.index().docs[i] for i in draft["citations"]],
            )
            record("draft", {"source": draft["source"]}, "待人工确认")
            return finish()

        required = []
        commands = None
        event = None
        index = self.index()
        combined = (prev.get("awaiting", "") + " " + q).strip()[:640]
        if plan.name == "event":
            key = plan.args["event_id"]
            event = self.store.event(key)
            if not event:
                record("event", plan.args, "未找到记录")
                turn.update(
                    status="clarify",
                    text=f"未找到 {key}。请检查编号，示例库中可查询 E101 至 E106。",
                )
                context = {"awaiting": "请核对事件编号"}
                return finish()
            turn["event"] = event
            commands = event["commands"]
            record(
                "event",
                plan.args,
                f"{event['device']} · {event['title']}，共 {len(commands)} 步",
            )
        elif plan.name == "replay":
            commands = plan.args["commands"]

        if commands:
            data = replay("\n".join(commands))
            rows = data["steps"]
            turn["simulation"] = data
            record(
                "replay",
                {"commands": commands},
                f"{len(rows)} 步，{sum(not r['valid'] for r in rows)} 条无效指令",
            )
            required = evidence_for(rows)
            facts, tip = summarize(data)
            if event:
                facts = f"{event['id']}　" + facts
            topic = " ".join(index.docs[k]["title"] for k in required)
            scores = index.rank(f"{combined} {topic}")
            mode = "hybrid" if index.encoder else "bm25"
            ranked = sorted_scores(scores[mode])[:3]
            ids = ordered(required, ranked)[: max(2, len(required))]
            title = event["title"] if event else "指令回放核对"
        else:
            topic = plan.args["topic"]
            response = ask(index, q, device=True)
            if response["action"] != "answer":
                turn.update(
                    text=response["text"],
                    status=response["action"],
                    evidence=response["evidence"],
                )
                record("manual", plan.args, response["label"])
                if response["action"] == "clarify":
                    context = {"awaiting": q}
                return finish()
            mode = response["method"]
            ranked = response["ranking"]
            required = (
                [x["id"] for x in response["evidence"]]
                if response["engine"] == "规则计算"
                else [TOPIC_IDS[topic]]
            )
            ids = ordered(required, ranked)[:3]
            facts = (
                response["text"]
                if response["engine"] == "规则计算"
                else index.docs[ids[0]]["text"]
            )
            title = index.docs[ids[0]]["title"]
            tip = "请逐条核对原文。如果需要分析具体情况，请补充事件编号或原始指令。"
        evidence = [index.docs[i] for i in ids]
        turn["evidence"] = evidence
        turn["text"] = facts
        record(
            "manual",
            {"method": mode, "ranked": ranked, "required": required},
            "引用 " + "、".join(ids),
        )
        turn["advice"] = {"text": tip, "ids": required, "source": "规则建议"}
        if model and meta["proposed"]:
            try:
                focus = required
                if commands and "无效" in facts and "保留原设置" in facts:
                    focus = ["S7", "S3"] if "S3" in required else ["S7"]
                elif commands and "OLD" in facts:
                    focus = ["S2", "S4"]
                elif commands and "亮度" in facts:
                    focus = ["S3", "S7"]
                elif commands and "持续" in facts and re.search("秒|多久|时长", q):
                    focus = ["S8"]
                elif commands and "鸣响" in facts:
                    focus = ["S6", "S2"]
                suggestion = model.advise(
                    q, facts, [index.docs[i] for i in focus if i in ids]
                )
                turn["advice"] = {**suggestion, "source": "模型建议"}
            except TimeoutError:
                turn["advice"]["fallback"] = "模型建议超时，已采用规则建议。"
            except ERRORS:
                turn["advice"]["fallback"] = "模型建议未通过校验，已采用规则建议。"
        source = event["id"] if event else ("模拟回放" if commands else "设备手册")
        diagnosis = {
            "title": title,
            "source": source,
            "facts": facts,
            "suggestion": turn["advice"]["text"],
            "citations": ids,
            "commands": commands or [],
            "advice_source": turn["advice"]["source"],
        }
        turn["diagnosis"] = diagnosis
        context = {
            "event_id": event["id"] if event else None,
            "commands": commands,
            "subject": title,
            "diagnosis": diagnosis,
        }
        if wants_ticket(q) or (
            prev.get("wants_draft") and not re.search("不用|取消|先别|不要", q)
        ):
            draft = diagnosis
            record("draft", {"source": source}, "草稿已准备，待人工确认")
        return finish()
