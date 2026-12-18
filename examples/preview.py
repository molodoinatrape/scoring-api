"""Run the real API and demo client against an in-memory Redis substitute."""

import json
import subprocess
import sys
from http.server import HTTPServer
from pathlib import Path
from threading import Thread
from unittest.mock import Mock

from api import MainHTTPHandler
from store import Store


def main():
    folder = Path(__file__).resolve().parent
    records = {"i:1": '["books", "music"]', "i:2": '["sport", "travel"]'}
    client = Mock()
    client.get.side_effect = records.get
    with HTTPServer(("127.0.0.1", 0), MainHTTPHandler) as server:
        server.store = Store(client)
        worker = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05})
        worker.start()
        try:
            url = f"http://127.0.0.1:{server.server_port}/method"
            output = subprocess.check_output(
                [sys.executable, "demo.py", "--url", url],
                cwd=folder.parent,
                text=True,
                timeout=15,
            )
            actual = [json.loads(row) for row in output.splitlines()]
            expected = json.loads(
                (folder / "demo-responses.json").read_text(encoding="utf-8")
            )
            if actual != expected:
                raise ValueError(f"Unexpected responses: {actual!r}")
            print(json.dumps(actual, indent=2))
        finally:
            server.shutdown()
            worker.join()


if __name__ == "__main__":
    main()
