"""Start the MCP server and the ngrok tunnel, and call the tools the way Netomi does.

Settings come from .env: MCP_PORT, MCP_AUTH_TOKEN (the bearer token) and NGROK_DOMAIN.
The ngrok domain is shared with other demos, so this demo owns one path prefix, /source-check/,
and ngrok refuses every other path (assets/ngrok/traffic-policy.yml).
The MCP client is async, so the notebook awaits list_tools() and call_tool().
"""

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import httpx
import httpx2
from dotenv import load_dotenv
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from source_check import DEMO_NAME

load_dotenv()

LOG_DIR = Path(__file__).resolve().parents[2] / "logs"
LOG_FILE = LOG_DIR / "tool_calls.jsonl"
SERVER_LOG = LOG_DIR / "mcp_server.log"
POLICY_FILE = Path(__file__).resolve().parents[2] / "assets" / "ngrok" / "traffic-policy.yml"


def local_url() -> str:
    """The MCP server's address on this machine."""
    return f"http://127.0.0.1:{os.environ['MCP_PORT']}/{DEMO_NAME}/mcp"


def public_url() -> str:
    """The URL to paste into Netomi. Fixed, so Netomi's configuration never changes."""
    return f"https://{os.environ['NGROK_DOMAIN']}/{DEMO_NAME}/mcp"


def start_server(dsn: str) -> subprocess.Popen:
    """Start the MCP server in the background, logging every tool call to logs/."""
    LOG_DIR.mkdir(exist_ok=True)
    env = {**os.environ, "SOURCE_CHECK_DSN": dsn, "SOURCE_CHECK_LOG": str(LOG_FILE)}
    with open(SERVER_LOG, "a", encoding="utf-8") as server_log:
        process = subprocess.Popen(  # pylint: disable=consider-using-with
            [sys.executable, "-m", "source_check.mcp_server"],
            # uvicorn writes its access lines to stdout and everything else to stderr: both go
            # to the server's log, which check_tunnel reads.
            env=env, stdout=server_log, stderr=server_log,
            # Its own session: interrupting a notebook cell stops the kernel's whole process
            # group, which would otherwise stop the server mid-conversation.
            start_new_session=True)
    wait_until(lambda: httpx.get(local_url(), timeout=1), what="the MCP server")
    return process


def start_tunnel() -> subprocess.Popen:
    """Publish the server at https://NGROK_DOMAIN/source-check/mcp.

    Needs ngrok logged in (`ngrok config add-authtoken ...`). The traffic policy makes ngrok
    refuse every path outside /source-check/. --host-header=rewrite makes requests look local,
    so the server's DNS-rebinding protection stays on.
    """
    process = subprocess.Popen(  # pylint: disable=consider-using-with
        ["ngrok", "http", os.environ["MCP_PORT"], "--url", f"https://{os.environ['NGROK_DOMAIN']}",
         "--traffic-policy-file", str(POLICY_FILE), "--host-header=rewrite", "--log=false"],
        stdout=subprocess.DEVNULL, start_new_session=True)
    wait_until(lambda: httpx.get("http://127.0.0.1:4040/api/endpoints", timeout=1)
               .json()["endpoints"][0], what="the ngrok tunnel")
    return process


def server_log_since(position: int) -> str:
    """What the MCP server has written to its log after `position` (a size in bytes)."""
    with SERVER_LOG.open(encoding="utf-8") as log:
        log.seek(position)
        return log.read()


def check_tunnel() -> None:
    """Check that ngrok passes this demo's path to the server and refuses any other.

    Sends two requests through the tunnel with no bearer token. /source-check/mcp must reach the
    server, which answers 401 and writes an access line. /mcp must be refused by ngrok with 404,
    and never reach the server: the server would refuse it too, so only the missing access line
    shows that ngrok stopped it.
    """
    position = SERVER_LOG.stat().st_size
    ours_url = public_url()
    other_url = f"https://{os.environ['NGROK_DOMAIN']}/mcp"
    ours_status = httpx.get(ours_url, timeout=30).status_code
    other_status = httpx.get(other_url, timeout=30).status_code

    # The access line is written just after the response, so wait for it before reading.
    ours_line = f'"GET /{DEMO_NAME}/mcp HTTP'
    other_line = '"GET /mcp HTTP'

    def ours_logged():
        assert ours_line in server_log_since(position)

    try:
        wait_until(ours_logged, what="the server's access line")
    except TimeoutError:
        pass  # reported below, with the rest
    written = server_log_since(position)

    problems = []
    if ours_status != 401:
        problems.append(f"GET {ours_url} returned {ours_status}, not 401.")
    if ours_line not in written:
        problems.append(f"GET {ours_url}: the server's log has no {ours_line} line.")
    if other_status != 404:
        problems.append(f"GET {other_url} returned {other_status}, not 404.")
    if other_line in written:
        problems.append(f"GET {other_url} reached the server: its log has a {other_line} line.")
    if problems:
        raise RuntimeError("Tunnel check failed. " + " ".join(problems) +
                           f"\nThe server's log since the check started:\n{written}")
    print(f"Tunnel check passed: /{DEMO_NAME}/mcp reaches the server, "
          "and ngrok refuses /mcp with 404.")


def stop(*processes: subprocess.Popen) -> None:
    """Stop background processes (the MCP server, ngrok) and wait for them to exit."""
    for process in processes:
        process.terminate()
        process.wait(timeout=10)


def delete_logs() -> None:
    """Delete logs/ and everything in it (Section 9), so the next run starts with no logs."""
    shutil.rmtree(LOG_DIR, ignore_errors=True)


def connect(url: str) -> Client:
    """An MCP client that sends the bearer token with every request, as Netomi does."""
    headers = {"Authorization": f"Bearer {os.environ['MCP_AUTH_TOKEN']}"}
    return Client(streamable_http_client(url, http_client=httpx2.AsyncClient(headers=headers)))


async def list_tools(url: str) -> list[dict]:
    """The tools the server offers, with their descriptions."""
    async with connect(url) as client:
        result = await client.list_tools()
    return [{"name": t.name, "description": t.description} for t in result.tools]


async def call_tool(url: str, name: str, **arguments) -> dict:
    """Call one tool and return its result."""
    async with connect(url) as client:
        result = await client.call_tool(name, arguments)
    if result.is_error:
        raise RuntimeError(result.content[0].text)
    return result.structured_content


def wait_until(attempt, what: str, seconds: float = 20):
    """Retry until `attempt` returns without raising. Returns its result."""
    deadline = time.monotonic() + seconds
    while True:
        try:
            return attempt()
        except (httpx.HTTPError, KeyError, IndexError, AssertionError):
            if time.monotonic() > deadline:
                raise TimeoutError(f"Timed out waiting for {what}.") from None
            time.sleep(0.25)
