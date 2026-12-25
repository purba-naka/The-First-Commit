import http.client
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from pydantic import SecretStr

from first_commit.pricing import load_catalog
from first_commit.providers.cosmosin import CosmosinClient

KEY = "sk-cos-kunci-uji-rahasia"
MODEL = "deepseek-v4.1-flash-1214"
PLAN = {
    "action": "set_plan",
    "sell": {"item": "food", "qty_per_day": 2, "price": 1, "keep": 1},
    "buy": {"item": "water", "qty_per_day": 3, "price": 2},
    "valid_days": 5,
    "review_on": ["supply_change"],
}


def completion(content=None, finish="stop", refusal=None, cost=0.000101, usage=True, **changes):
    text = content if isinstance(content, str) else json.dumps(content or PLAN)
    body = {
        "id": "chatcmpl-uji",
        "model": MODEL,
        "choices": [{"index": 0, "finish_reason": finish, "message": {"role": "assistant", "content": text}}],
    }
    if refusal:
        body["choices"][0]["message"]["refusal"] = refusal
    if usage:
        body["usage"] = {
            "prompt_tokens": 900,
            "completion_tokens": 120,
            "prompt_tokens_details": {"cached_tokens": 0},
            "completion_tokens_details": {"reasoning_tokens": 0},
            "cost": cost,
        }
    return {"body": {**body, **changes}}


def failure(status, code):
    return {"status": status, "body": {"error": {"code": code, "message": "pesan", "type": "uji"}}}


class FakeCosmosin:
    def __init__(self):
        self.replies = []
        self.default = completion()
        self.posts = []
        self.gets = []
        self.generations = {}
        self.price = load_catalog()[MODEL]
        self.by_model = {}
        self.portrait = None
        self.answer = None
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _answer(self, status, body, request_id="req_cos_get"):
                data = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("x-request-id", request_id)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                outer.gets.append(self.path)
                if self.path == "/v1/models":
                    listed = [
                        {
                            "id": p.model_id,
                            "pricing": {
                                "per_1m_input_tokens": float(p.input_per_mtok),
                                "per_1m_cache_read_tokens": float(p.cached_input_per_mtok),
                                "per_1m_output_tokens": float(p.output_per_mtok),
                            },
                        }
                        for p in {**load_catalog(), MODEL: outer.price}.values()
                    ]
                    return self._answer(200, {"data": listed})
                if self.path == "/v1/credits":
                    return self._answer(200, {"data": {"balance": 0.06, "currency": "USD"}})
                if self.path == "/v1/key":
                    return self._answer(200, {"data": {"type": "standard", "spend_limit": None}})
                found = outer.generations.get(self.path.partition("id=")[2])
                if found is None:
                    return self._answer(404, {"error": {"code": "not_found"}})
                self._answer(200, {"data": found})

            def do_POST(self):
                raw = self.rfile.read(int(self.headers["Content-Length"]))
                outer.posts.append((dict(self.headers), json.loads(raw), len(raw)))
                asked = outer.posts[-1][1]["model"]
                reply = outer.replies.pop(0) if outer.replies else outer.by_model.get(asked, outer.default)
                if outer.portrait and "jati_diri" in outer.posts[-1][1]["messages"][0]["content"]:
                    reply = outer.portrait
                if outer.answer and (chosen := outer.answer(outer.posts[-1][1])):
                    reply = chosen
                if reply.get("drop"):
                    self.close_connection = True
                    self.connection.close()
                    return
                time.sleep(reply.get("delay", 0))
                try:
                    self._answer(reply.get("status", 200), reply["body"], f"req_cos_{len(outer.posts)}")
                except OSError:
                    pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.handle_error = lambda *args: None
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def client(self, deadline=5.0, key=KEY):
        port = self.server.server_port
        return CosmosinClient(
            SecretStr(key) if key else None,
            connect=lambda timeout: http.client.HTTPConnection("127.0.0.1", port, timeout=timeout),
            deadline=deadline,
            post_interval=0,
        )

    def close(self):
        self.server.shutdown()
        self.server.server_close()
