#!/usr/bin/env python3
"""Offline integration tests for scripts/dtk-api (Python standard library only)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from collections import defaultdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "dtk-api"


def envelope(data=None, *, success=True, error=None, status=200):
    return status, {
        "success": success,
        "data": data if success else None,
        "error": error,
        "meta": {"request_id": "req-fixture"},
    }


def document():
    lang = {
        "name": "lang",
        "in": "query",
        "schema": {"type": "string", "enum": ["zh", "en"]},
    }
    return {
        "openapi": "3.1.0",
        "info": {"title": "dtk-fixture", "version": "5.test.0"},
        "paths": {
            "/api/v1/echo/{item_id}": {
                "get": {
                    "operationId": "echo",
                    "summary": "Echo typed parameters",
                    "tags": ["test"],
                    "parameters": [
                        {"name": "item_id", "in": "path", "required": True, "schema": {"type": "string"}},
                        {"name": "count", "in": "query", "required": True, "schema": {"type": "integer", "maximum": 50}},
                        {"name": "flag", "in": "query", "schema": {"type": "boolean"}},
                        {"name": "tags", "in": "query", "schema": {"type": "array", "items": {"type": "string"}}},
                        lang,
                    ],
                    "responses": {"200": {"description": "ok"}},
                }
            },
            "/api/v1/parse": {
                "post": {
                    "operationId": "parse_api_v1_parse_post",
                    "summary": "Parse any supported link",
                    "tags": ["content"],
                    "parameters": [
                        {"name": "wait", "in": "query", "schema": {"type": "integer", "maximum": 30}},
                        {"name": "refresh", "in": "query", "schema": {"type": "boolean"}},
                        lang,
                    ],
                    "requestBody": {
                        "required": True,
                        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/ParseRequest"}}},
                    },
                    "responses": {"202": {"description": "queued"}},
                }
            },
            "/api/v1/tasks/{task_id}": {
                "get": {
                    "operationId": "get_task",
                    "summary": "Fetch a task",
                    "parameters": [
                        {"name": "task_id", "in": "path", "required": True, "schema": {"type": "string"}},
                        lang,
                    ],
                    "responses": {"200": {"description": "ok"}},
                }
            },
            "/api/v1/files/{name}": {
                "get": {
                    "operationId": "stored_file",
                    "summary": "Read a stored file",
                    "parameters": [{"name": "name", "in": "path", "required": True, "schema": {"type": "string"}}],
                    "responses": {"200": {"description": "file", "content": {"application/octet-stream": {}}}},
                }
            },
            "/api/v1/error": {
                "get": {"operationId": "forced_error", "summary": "Forced error", "responses": {"429": {"description": "limited"}}}
            },
            "/api/v1/redirect": {
                "get": {"operationId": "redirect", "summary": "Cross-origin redirect", "responses": {"307": {"description": "redirect"}}}
            },
            "/api/v1/truncated": {
                "get": {"operationId": "truncated", "summary": "Truncated response", "responses": {"200": {"description": "truncated"}}}
            },
        },
        "components": {
            "schemas": {
                "Platform": {"type": "string", "enum": ["douyin", "tiktok"]},
                "ParseRequest": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["url"],
                    "properties": {
                        "url": {"type": "string"},
                        "include_raw": {"type": "boolean", "default": False},
                        "platform": {"$ref": "#/components/schemas/Platform"},
                        "metadata": {"type": "object"},
                    },
                },
            }
        },
    }


class Handler(BaseHTTPRequestHandler):
    server_version = "DTKFixture/1"

    def log_message(self, *_args):
        pass

    def send_payload(self, status, payload, content_type="application/json", headers=None):
        body = payload if isinstance(payload, bytes) else json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urlsplit(self.path)
        path = parsed.path
        self.server.requests.append((self.command, self.path))
        if path == "/openapi.json":
            self.server.spec_auth.append(self.headers.get("X-API-Key"))
            if self.server.spec_failures:
                self.server.spec_failures -= 1
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", "10000")
                self.end_headers()
                self.wfile.write(b'{"openapi":')
                self.close_connection = True
            else:
                self.send_payload(200, document())
            return
        if path.startswith("/api/v1/echo/"):
            query = {name: values if len(values) > 1 else values[0] for name, values in parse_qs(parsed.query).items()}
            status, payload = envelope({
                "path": self.path,
                "query": query,
                "auth": self.headers.get("X-API-Key"),
            })
            self.send_payload(status, payload)
            return
        if path.startswith("/api/v1/tasks/"):
            task_id = path.removeprefix("/api/v1/tasks/")
            if task_id == "task-fail":
                data = {
                    "task_id": task_id,
                    "state": "failed",
                    "error": {"code": "UPSTREAM_RISK_CONTROL", "message": "limited", "retryable": True},
                }
            elif task_id == "task-slow":
                data = {"task_id": task_id, "state": "running", "data": None}
            else:
                self.server.task_polls[task_id] += 1
                if self.server.task_polls[task_id] < 2:
                    data = {"task_id": task_id, "state": "running", "data": None}
                else:
                    data = {
                        "task_id": task_id,
                        "state": "done",
                        "data": {"platform": "douyin", "content_id": "7123456789012345678", "title": "离线测试"},
                        "result_meta": {"cached": False},
                    }
            status, payload = envelope(data)
            self.send_payload(status, payload)
            return
        if path.startswith("/api/v1/files/"):
            self.send_payload(200, b"\x00\x01DTK-video\xff\x00", "application/octet-stream")
            return
        if path == "/api/v1/error":
            status, payload = envelope(
                success=False,
                error={"code": "RATE_LIMITED", "message": "slow down", "retry_after": 7},
            )
            self.send_payload(429, payload, headers={"Retry-After": "7", "X-Request-ID": "req-rate-limit"})
            return
        if path == "/api/v1/redirect":
            self.send_payload(307, b"", "text/plain", {"Location": self.server.redirect_target})
            return
        if path == "/api/v1/truncated":
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", "50")
            self.end_headers()
            self.wfile.write(b"{}")
            self.close_connection = True
            return
        self.send_payload(404, {"unexpected": self.path})

    def do_POST(self):
        parsed = urlsplit(self.path)
        self.server.requests.append((self.command, self.path))
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length))
        self.server.bodies.append((parsed.path, body, self.headers.get("Content-Type"), self.headers.get("X-API-Key")))
        if parsed.path != "/api/v1/parse":
            self.send_payload(404, {"unexpected": self.path})
            return
        url = body["url"]
        task_id = "task-fail" if url == "fail" else "task-slow" if url == "slow" else "task-good"
        status, payload = envelope({"task_id": task_id, "state": "queued"}, status=202)
        self.send_payload(status, payload)


class ClientTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.server.requests = []
        cls.server.spec_auth = []
        cls.server.spec_failures = 0
        cls.server.bodies = []
        cls.server.task_polls = defaultdict(int)
        cls.server.redirect_target = "http://example.invalid/stolen"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base_url = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=3)

    def setUp(self):
        self.server.requests.clear()
        self.server.spec_auth.clear()
        self.server.spec_failures = 0
        self.server.bodies.clear()
        self.server.task_polls.clear()
        self.tempdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tempdir.cleanup)

    def cli(self, *args, base=True, key=True, env=None):
        environment = os.environ.copy()
        environment["PYTHONDONTWRITEBYTECODE"] = "1"
        environment["DTK_SPEC_TTL"] = "0"
        environment.pop("DTK_OPENAPI", None)
        if base:
            environment["DTK_BASE_URL"] = self.base_url
        else:
            environment.pop("DTK_BASE_URL", None)
        if key:
            environment["DTK_API_KEY"] = "test-secret"
        else:
            environment.pop("DTK_API_KEY", None)
        if env:
            environment.update(env)
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            text=True,
            capture_output=True,
            timeout=10,
            env=environment,
            check=False,
        )

    def assert_success(self, result):
        self.assertEqual(result.returncode, 0, msg=f"stdout={result.stdout}\nstderr={result.stderr}")
        return json.loads(result.stdout)

    def test_spec_list_show_and_schema(self):
        info = self.assert_success(self.cli("spec"))
        self.assertEqual(info["version"], "5.test.0")
        self.assertEqual(info["operations"], 7)
        self.assertTrue(all(token is None for token in self.server.spec_auth))

        listing = self.assert_success(self.cli("list", "parse", "--json"))
        self.assertEqual(len(listing), 1)
        self.assertEqual(listing[0]["method"], "POST")

        shown = self.assert_success(self.cli("show", "POST /api/v1/parse"))
        self.assertEqual(shown["requestBody"]["content"]["application/json"]["schema"]["required"], ["url"])
        self.assertEqual(shown["requestBody"]["content"]["application/json"]["schema"]["properties"]["platform"]["enum"], ["douyin", "tiktok"])
        schema = self.assert_success(self.cli("schema", "ParseRequest"))
        self.assertEqual(schema["properties"]["platform"]["enum"], ["douyin", "tiktok"])

    def test_spec_retries_truncated_read_without_credentials(self):
        self.server.spec_failures = 1
        info = self.assert_success(self.cli("spec"))
        self.assertEqual(info["operations"], 7)
        spec_requests = [request for request in self.server.requests if urlsplit(request[1]).path == "/openapi.json"]
        self.assertEqual(len(spec_requests), 2)
        self.assertEqual(self.server.spec_auth, [None, None])

    def test_local_spec_needs_no_base_url(self):
        spec_path = Path(self.tempdir.name) / "openapi.json"
        spec_path.write_text(json.dumps(document()), encoding="utf-8")
        result = self.cli("--openapi", str(spec_path), "list", "--json", base=False)
        operations = self.assert_success(result)
        self.assertEqual(len(operations), 7)
        self.assertEqual(self.server.requests, [])

    def test_call_encodes_path_query_and_authenticates(self):
        payload = self.assert_success(self.cli(
            "call", "GET /api/v1/echo/{item_id}",
            "--path-param", "item_id=a b/c",
            "--query", "count=2",
            "--query", "flag=true",
            "--query", 'tags=["a","b"]',
        ))
        data = payload["data"]
        self.assertIn("/api/v1/echo/a%20b%2Fc?", data["path"])
        self.assertEqual(data["query"]["count"], "2")
        self.assertEqual(data["query"]["flag"], "true")
        self.assertEqual(data["query"]["tags"], ["a", "b"])
        self.assertEqual(data["query"]["lang"], "zh")
        self.assertEqual(data["auth"], "test-secret")
        self.assertTrue(all(token is None for token in self.server.spec_auth))

    def test_typed_body_fields_and_raw_body(self):
        result = self.cli(
            "call", "POST /api/v1/parse",
            "--field", "url=https://example.test/video",
            "--field", "include_raw=true",
            "--field", "platform=douyin",
            "--field", 'metadata={"source":"test"}',
            "--query", "wait=10",
            "--query", "refresh=false",
        )
        payload = self.assert_success(result)
        self.assertEqual(payload["data"]["task_id"], "task-good")
        _path, body, content_type, auth = self.server.bodies[-1]
        self.assertEqual(body, {
            "url": "https://example.test/video",
            "include_raw": True,
            "platform": "douyin",
            "metadata": {"source": "test"},
        })
        self.assertEqual(content_type, "application/json")
        self.assertEqual(auth, "test-secret")

        body_path = Path(self.tempdir.name) / "body.json"
        body_path.write_text('{"url":"from-file"}', encoding="utf-8")
        self.assert_success(self.cli("call", "parse_api_v1_parse_post", "--body", f"@{body_path}"))
        self.assertEqual(self.server.bodies[-1][1], {"url": "from-file"})

    def test_follow_returns_done_task_with_nested_result(self):
        payload = self.assert_success(self.cli(
            "call", "POST /api/v1/parse",
            "--field", "url=share-text",
            "--query", "wait=1",
            "--follow",
            "--poll-interval", "0.01",
        ))
        self.assertEqual(payload["data"]["state"], "done")
        self.assertEqual(payload["data"]["data"]["content_id"], "7123456789012345678")
        self.assertEqual(self.server.task_polls["task-good"], 2)

    def test_failed_task_exits_nonzero(self):
        result = self.cli(
            "call", "POST /api/v1/parse", "--field", "url=fail",
            "--follow", "--poll-interval", "0.01",
        )
        self.assertEqual(result.returncode, 1)
        payload = json.loads(result.stdout)
        self.assertEqual(payload["data"]["state"], "failed")
        self.assertEqual(payload["data"]["error"]["code"], "UPSTREAM_RISK_CONTROL")

    def test_follow_timeout_is_distinct_exit_three(self):
        result = self.cli(
            "call", "POST /api/v1/parse", "--field", "url=slow",
            "--follow", "--follow-timeout", "0.03", "--poll-interval", "0.01",
        )
        self.assertEqual(result.returncode, 3)
        self.assertEqual(json.loads(result.stdout)["data"]["state"], "running")
        self.assertIn("still running", result.stderr)

    def test_streams_binary_output_atomically(self):
        output = Path(self.tempdir.name) / "clip.mp4"
        payload = self.assert_success(self.cli(
            "call", "GET /api/v1/files/{name}",
            "--path-param", "name=clip.mp4",
            "--output", str(output),
        ))
        self.assertEqual(payload["output"], str(output))
        self.assertEqual(output.read_bytes(), b"\x00\x01DTK-video\xff\x00")
        self.assertEqual(payload["bytes"], len(output.read_bytes()))
        self.assertEqual(list(output.parent.glob(".clip.mp4.*")), [])

    def test_http_error_preserves_envelope_and_diagnostics(self):
        result = self.cli("call", "GET /api/v1/error")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(json.loads(result.stdout)["error"]["code"], "RATE_LIMITED")
        self.assertIn("request_id=req-rate-limit", result.stderr)
        self.assertIn("retry_after=7", result.stderr)

    def test_rejects_invalid_input_before_api_request(self):
        before = [request for request in self.server.requests if urlsplit(request[1]).path != "/openapi.json"]
        result = self.cli(
            "call", "GET /api/v1/echo/{item_id}",
            "--path-param", "item_id=x", "--query", "count=not-an-int",
        )
        self.assertEqual(result.returncode, 2)
        after = [request for request in self.server.requests if urlsplit(request[1]).path != "/openapi.json"]
        self.assertEqual(after, before)

        result = self.cli("call", "POST /api/v1/parse", "--field", "urll=typo")
        self.assertEqual(result.returncode, 2)
        self.assertIn("Unknown request body field", result.stderr)
        result = self.cli("call", "POST /api/v1/parse", "--body", "{}")
        self.assertEqual(result.returncode, 2)
        self.assertIn("Missing required request body field", result.stderr)

    def test_refuses_cross_origin_credential_redirect(self):
        result = self.cli("call", "GET /api/v1/redirect")
        self.assertEqual(result.returncode, 2)
        self.assertIn("cross-origin redirect", result.stderr)

    def test_truncated_response_is_a_client_error_without_traceback(self):
        result = self.cli("call", "GET /api/v1/truncated")
        self.assertEqual(result.returncode, 2)
        self.assertIn("before the response completed", result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        api_requests = [request for request in self.server.requests if urlsplit(request[1]).path == "/api/v1/truncated"]
        self.assertEqual(len(api_requests), 1)


if __name__ == "__main__":
    unittest.main()
