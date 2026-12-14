"""Launch the optional private Windows model process; never connect it to a public interface."""

import argparse
import contextlib
import hashlib
import http.client
import os
import socket
import subprocess
import time

from .search import ROOT

LOCAL = ROOT / ".local"
WEIGHT = "Qwen3-4B-Instruct-2507-Q4_K_M.gguf"
DIGEST = "3605803b982cb64aead44f6c1b2ae36e3acdb41d8e46c8a94c6533bc4c67e597"


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


@contextlib.contextmanager
def serve_model(port=18763, cpu=False):
    binary = LOCAL / "llama" / "llama-server.exe"
    weights = LOCAL / WEIGHT
    if not binary.exists() or not weights.exists() or digest(weights) != DIGEST:
        raise RuntimeError("请先按 README 准备 llama.cpp 与校验过的本地模型。")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", port))
    command = [
        str(binary),
        "-m",
        str(weights),
        "--offline",
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
        "--alias",
        "qwen3-4b-local",
        "--jinja",
        "--no-webui",
        "-c",
        "4096",
        "-np",
        "1",
        "-ngl",
        "0" if cpu else "99",
    ]
    if cpu:
        command += ["--device", "none"]
    prior = os.environ.get("TRACE_AGENT_PORT")
    with (LOCAL / "llama.log").open("w", encoding="utf-8") as log:
        child = subprocess.Popen(
            command,
            stdout=log,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        try:
            for _ in range(160):
                if child.poll() is not None:
                    raise RuntimeError(
                        "模型启动失败，请检查 .local/llama.log 或尝试 --cpu"
                    )
                client = http.client.HTTPConnection("127.0.0.1", port, timeout=1)
                try:
                    client.request("GET", "/health")
                    if client.getresponse().status == 200:
                        break
                except (OSError, http.client.HTTPException):
                    pass
                finally:
                    client.close()
                time.sleep(0.5)
            else:
                raise TimeoutError("模型启动超时")
            os.environ["TRACE_AGENT_PORT"] = str(port)
            yield child
        finally:
            if prior is None:
                os.environ.pop("TRACE_AGENT_PORT", None)
            else:
                os.environ["TRACE_AGENT_PORT"] = prior
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(8)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()


def main():
    from .__main__ import run

    parser = argparse.ArgumentParser(
        description="TraceBench with local Qwen via llama.cpp"
    )
    parser.add_argument("--port", type=int, default=8710)
    parser.add_argument("--model-port", type=int, default=18763)
    parser.add_argument("--cpu", action="store_true")
    parser.add_argument("--open", action="store_true")
    args = parser.parse_args()
    print("Starting the local model. First launch may take a minute.", flush=True)
    with serve_model(args.model_port, args.cpu):
        run(args.port, args.open, False)


if __name__ == "__main__":
    main()
