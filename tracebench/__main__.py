import argparse
import threading
import webbrowser

import uvicorn

from .api import start


def main():
    parser = argparse.ArgumentParser(description="Run the local TraceBench web app")
    parser.add_argument("--port", type=int, default=8710)
    parser.add_argument("--open", action="store_true")
    parser.add_argument("--docker", action="store_true", help="Bind inside a container only")
    args = parser.parse_args()
    app = start()
    if args.open:
        threading.Timer(1.6, webbrowser.open, args=(f"http://127.0.0.1:{args.port}/",)).start()
    uvicorn.run(
        app, host="0.0.0.0" if args.docker else "127.0.0.1", port=args.port, access_log=False
    )


if __name__ == "__main__":
    main()
