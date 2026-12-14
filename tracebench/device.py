"""A deterministic log replay model. Never connects or writes to hardware."""

import re
from collections import deque
from dataclasses import dataclass, field


def number(value, lo, hi):
    if not re.fullmatch(r"-?[0-9]{1,6}(?:\.[0-9]{1,3})?", value):
        raise ValueError("数值格式错误")
    n = float(value)
    if not lo <= n <= hi:
        raise ValueError(f"{value} 超出范围 {lo}–{hi}")
    return n


def brightness(adc):
    return 3 if adc is None else 1 + 9 * adc // 1023


def alarm(reading):
    if reading is None:
        return -1
    t, h = reading
    return int(t >= 27) + 2 * int(h >= 60)


STATUS = {-1: "无有效读数", 0: "正常", 1: "仅温度超限", 2: "仅湿度超限", 3: "温湿度双超限"}


@dataclass
class Device:
    time: float = 0
    manual: tuple | None = None
    light: int | None = None
    measured: tuple | None = None
    measured_at: float | None = None
    adc: int | None = None
    events: deque = field(default_factory=lambda: deque(maxlen=16))
    since: float = 0

    def current(self):
        if self.manual is not None:
            return self.manual
        if self.measured_at is not None and self.time - self.measured_at <= 6.5:
            return self.measured
        return None

    def apply(self, tokens):
        """SET, LIGHT, AUTO, LOG are serial commands. Other inputs simulate observations."""
        match tokens:
            case ["SET", temp, humidity]:
                self.manual = (number(temp, 0, 60), number(humidity, 0, 100))
                return "温湿度切换为手动输入"
            case ["LIGHT", "AUTO"]:
                self.light = None
                return "仅光照恢复实测"
            case ["LIGHT", value] | ["ADC", value]:
                if tokens[0] == "ADC" and value == "ERR":
                    self.adc = None
                    return "光照实测无效，实测模式采用 3% 亮度"
                if not re.fullmatch(r"[0-9]{1,6}", value):
                    raise ValueError("光照需要整数 0–1023")
                adc = int(number(value, 0, 1023))
                if tokens[0] == "ADC":
                    self.adc = adc
                    return "收到光照实测值"
                self.light = adc
                return "光照切换为手动输入"
            case ["AUTO"]:
                self.manual = self.light = None
                return "两路恢复实测"
            case ["LOG"]:
                return f"当前保留 {len(self.events)} 条事件"
            case ["WAIT", seconds]:
                self.time = round(self.time + number(seconds, 0, 86400), 3)
                return f"模拟时钟推进 {seconds} 秒"
            case ["SAMPLE", temp, humidity]:
                self.measured = (number(temp, -60, 120), number(humidity, 0, 100))
                self.measured_at = self.time
                return "收到温湿度实测值"
            case _:
                raise ValueError("无法解析，检查命令或参数个数")

    def step(self, line):
        before = alarm(self.current())
        was_manual = self.manual is not None
        valid = True
        try:
            message = self.apply(line.upper().split())
        except ValueError as error:
            valid = False
            message = f"{error}，保留原设置"
        reading = self.current()
        now = alarm(reading)
        changed = before != now or was_manual != (self.manual is not None)
        beeps = 0
        if changed and before > 0:
            self.events.append(
                {
                    "kind": "END",
                    "state": STATUS[before],
                    "at": self.time,
                    "duration": round(self.time - self.since, 3),
                }
            )
        if changed and now > 0:
            self.events.append({"kind": "START", "state": STATUS[now], "at": self.time})
            self.since = self.time
            beeps = now
        adc = self.adc if self.light is None else self.light
        colors = (
            ["yellow", "yellow"]
            if now < 0
            else ["red" if now & mask else "green" for mask in (1, 2)]
        )
        display = "LIVE" if reading is not None else ("OLD" if self.measured else "--")
        return {
            "command": line,
            "valid": valid,
            "info": message,
            "time": self.time,
            "reading": reading,
            "state": STATUS[now],
            "display": display,
            "colors": colors,
            "beeps": beeps,
            "th": "手动" if self.manual is not None else "实测",
            "light": "手动" if self.light is not None else "实测",
            "brightness": brightness(adc),
            "adc": adc,
            "event_count": len(self.events),
        }


def replay(text):
    lines = [s.strip() for s in text.splitlines() if s.strip() and not s.strip().startswith("#")]
    if not 1 <= len(lines) <= 200 or any(len(s) > 120 for s in lines):
        raise ValueError("请提供 1–200 行记录，每行不超过 120 个字符")
    device = Device()
    steps = []
    for line in lines:
        row = device.step(line)
        if line.upper() == "LOG":
            row["snapshot"] = list(device.events)
        steps.append(row)
    return {"steps": steps, "events": list(device.events)}


def explain(q):
    """Return a grounded computation and ordered, rule-specific dependencies."""
    pattern = r"(?i)(?<![a-z0-9])SET\s+(-?\d+(?:\.\d+)?)\s+(-?\d+(?:\.\d+)?)(?![.\d])"
    pairs = re.findall(pattern, q)
    if not pairs:
        # Avoid matching the '温度' suffix inside '温湿度' or decimal ranges.
        pairs = re.findall(
            r"温度\s*[为是:=：]?\s*(-?\d+(?:\.\d+)?)\s*(?:℃|°C|度)?"
            r"[，,、\s和]*湿度\s*[为是:=：]?\s*(-?\d+(?:\.\d+)?)\s*%?",
            q,
        )
    if pairs:
        result = replay("\n".join(f"SET {t} {h}" for t, h in pairs))["steps"][-1]
        if not result["valid"]:
            prior = result["reading"]
            suffix = f"，仍为 {prior[0]:g} ℃ 和 {prior[1]:g}% RH" if prior else ""
            return result["info"] + suffix + "。", ["S7"], result
        temp, humidity = result["reading"]
        text = f"{result['state']}。温度 {temp:g} ℃（阈值 27 ℃），湿度 {humidity:g}% RH（阈值 60%）。等于阈值也会触发报警。"
        evidence = ["S2"]
        if re.search(r"灯|颜色|红|绿", q):
            colors = ["红色" if x == "red" else "绿色" for x in result["colors"]]
            text += f"前 3 颗温度灯为{colors[0]}，后 3 颗湿度灯为{colors[1]}。"
            evidence.append("S5")
        if re.search(r"蜂鸣|响|声|报警|安静", q) or len(evidence) == 1:
            count = alarm(result["reading"])
            text += (
                f"进入该状态时响 {count} 声，状态不变就不会重复响。" if count else "当前无需鸣响。"
            )
            if len(pairs) > 1 and count and result["beeps"] == 0:
                text += "最后一次输入未触发新的一组鸣响。"
            evidence.append("S6")
        return text, evidence, result
    if re.search(r"OLD|失效|没更新", q, re.IGNORECASE):
        age = re.search(r"(\d+(?:\.\d+)?)\s*秒", q)
        if age:
            stale = float(age[1]) > 6.5
            text = (
                "超过 6.5 秒的失效阈值。若此前已有有效读数，屏幕可显示 OLD；从未取得读数时显示横线。"
                if stale
                else "尚未超过 6.5 秒的阈值。仅凭这个时间间隔不能判定实测读数失效。"
            )
            return f"间隔 {age[1]} 秒，" + text, ["S2", "S4"], None
    if re.search(r"亮度|光照|ADC|LIGHT", q, re.IGNORECASE):
        command = re.search(r"LIGHT\s+(-?\d+)(?![\d.])", q, re.IGNORECASE)
        match = command or re.search(
            r"(?:ADC|光照|读到)[^\d\-]{0,8}(-?\d+)(?![\d.])", q, re.IGNORECASE
        )
        if match:
            n = int(match[1])
            if not 0 <= n <= 1023:
                if command:
                    return (
                        "LIGHT 指令越界，保留上次有效设定。光照实测无效时才采用 3% 保底亮度。",
                        ["S7", "S3"],
                        None,
                    )
                return "实测值超出 0–1023 的范围，实测模式亮度为 3%。", ["S3"], None
            return (
                f"亮度为 {brightness(n)}%。计算式为 1 + ⌊9 × {n} / 1023⌋，除法结果先向下取整。",
                ["S3"] + (["S7"] if command else []),
                None,
            )
    if re.search(r"完整.{0,4}报警|报警.{0,4}完整", q) and re.search("最多|多少|几次", q):
        return (
            (
                "最多 8 次完整报警。缓冲区容纳 16 条记录，每对 START 与 END 占两条。"
                "这里假设没有未结束的报警。"
            ),
            ["S8"],
            None,
        )
    return None
