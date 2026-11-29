#!/usr/bin/env python3
"""Evidence provider for the AI Review workflow: konflate's rendered-diff summary.

Calls konflate's MCP endpoint (initialize, notifications/initialized, then
tools/call get_pr_summary) for the PR in $PR_NUMBER and prints one evidence
JSON object on stdout:

    {"severity": "info", "findings": [{"severity", "message", "source"}]}

It must never block a review: on any error, or when konflate doesn't track the
PR, it prints empty findings and exits 0. Diagnostics go to stderr.

Standard library only; the ARC runner has a bare python3.
"""

import json
import os
import sys
import time
import urllib.error
import urllib.request

DEFAULT_URL = "http://konflate.ai.svc.cluster.local:8080/mcp"
USER_AGENT = "k8s-cluster-ai-review-konflate-evidence/1.0"
PROTOCOL_VERSION = "2025-06-18"
REQUEST_TIMEOUT_SEC = 12
# The action captures at most evidence_provider_max_output_bytes (20000 by
# default) of stdout; keep the JSON under that so it still parses.
MAX_MESSAGE_CHARS = 15000


def log(msg):
    print(f"konflate-evidence: {msg}", file=sys.stderr)


def emit(findings):
    print(json.dumps({"severity": "info", "findings": findings}))


class McpClient:
    def __init__(self, url):
        self.url = url
        self.session_id = None
        self.protocol_version = PROTOCOL_VERSION
        self.next_id = 1

    def _post(self, payload):
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "User-Agent": USER_AGENT,
        }
        if self.session_id:
            headers["Mcp-Session-Id"] = self.session_id
            headers["MCP-Protocol-Version"] = self.protocol_version
        req = urllib.request.Request(
            self.url,
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT_SEC) as resp:
            session = resp.headers.get("Mcp-Session-Id")
            if session:
                self.session_id = session
            return resp.read().decode("utf-8", errors="replace")

    def _parse(self, body, msg_id):
        """Return the JSON-RPC response with msg_id from a JSON or SSE body."""
        text = body.strip()
        candidates = []
        if text.startswith("{"):
            candidates.append(text)
        else:
            candidates.extend(
                line[len("data:"):].strip()
                for line in text.splitlines()
                if line.startswith("data:")
            )
        for raw in candidates:
            try:
                msg = json.loads(raw)
            except ValueError:
                continue
            if isinstance(msg, dict) and msg.get("id") == msg_id:
                return msg
        raise RuntimeError(f"no JSON-RPC response with id {msg_id} in reply")

    def request(self, method, params):
        msg_id = self.next_id
        self.next_id += 1
        body = self._post(
            {"jsonrpc": "2.0", "id": msg_id, "method": method, "params": params}
        )
        msg = self._parse(body, msg_id)
        if "error" in msg:
            raise RuntimeError(f"{method} failed: {msg['error']}")
        return msg.get("result") or {}

    def notify(self, method):
        self._post({"jsonrpc": "2.0", "method": method})


def tool_text(result):
    parts = []
    for item in result.get("content") or []:
        if isinstance(item, dict) and item.get("type") == "text":
            parts.append(item.get("text", ""))
    return "\n".join(parts).strip()


def collect(pr_number, url):
    client = McpClient(url)
    init = client.request(
        "initialize",
        {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {},
            "clientInfo": {"name": "k8s-cluster-ai-review", "version": "1.0"},
        },
    )
    client.protocol_version = init.get("protocolVersion") or PROTOCOL_VERSION
    client.notify("notifications/initialized")
    result = client.request(
        "tools/call", {"name": "get_pr_summary", "arguments": {"number": pr_number}}
    )
    text = tool_text(result)
    if result.get("isError"):
        # "No pull request #N is tracked." and similar: unknown, not clean.
        # The review instructions tell the model to treat it that way.
        log(f"get_pr_summary returned an error: {text or '(no text)'}")
        return []
    if not text:
        log("get_pr_summary returned no text")
        return []
    if len(text) > MAX_MESSAGE_CHARS:
        text = (
            text[:MAX_MESSAGE_CHARS]
            + "\n\n… truncated; call get_pr_diff for the full rendered diff …"
        )
    return [
        {
            "severity": "info",
            "message": "konflate rendered-diff summary (get_pr_summary):\n\n" + text,
            "source": f"konflate get_pr_summary #{pr_number}",
        }
    ]


def main():
    started = time.monotonic()
    raw = os.environ.get("PR_NUMBER", "").strip()
    try:
        pr_number = int(raw)
        if pr_number <= 0:
            raise ValueError
    except ValueError:
        log(f"PR_NUMBER is not a positive integer: {raw!r}")
        emit([])
        return 0
    url = os.environ.get("KONFLATE_MCP_URL", "").strip() or DEFAULT_URL
    try:
        findings = collect(pr_number, url)
    except (urllib.error.URLError, OSError, ValueError, RuntimeError) as exc:
        log(f"konflate unavailable ({type(exc).__name__}: {exc})")
        findings = []
    except Exception as exc:  # noqa: BLE001 - never block a review
        log(f"unexpected error ({type(exc).__name__}: {exc})")
        findings = []
    log(f"{len(findings)} finding(s) in {time.monotonic() - started:.1f}s")
    emit(findings)
    return 0


if __name__ == "__main__":
    sys.exit(main())
