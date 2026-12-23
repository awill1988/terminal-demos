"""Authenticated OBS WebSocket v5 recording on the same machine."""

import base64
import getpass
import hashlib
import json
import sys
import uuid
from contextlib import closing
from pathlib import Path

import websocket


def digest(value):
    return base64.b64encode(hashlib.sha256(value.encode()).digest()).decode()


def receive(socket, expected):
    message = json.loads(socket.recv())
    if message["op"] != expected:
        raise ValueError("unexpected OBS response")
    return message["d"]


def identify(socket, password):
    challenge = receive(socket, 0).get("authentication")
    if not challenge:
        raise ValueError("enable OBS WebSocket authentication first")
    secret = digest(password + challenge["salt"])
    data = dict(
        rpcVersion=1,
        eventSubscriptions=0,
        authentication=digest(secret + challenge["challenge"]),
    )
    socket.send(json.dumps(dict(op=1, d=data)))
    receive(socket, 2)


def call(socket, method):
    key = uuid.uuid4().hex
    socket.send(json.dumps(dict(op=6, d=dict(requestType=method, requestId=key))))
    response = receive(socket, 7)
    if response["requestId"] != key or not response["requestStatus"]["result"]:
        raise ValueError(f"OBS rejected {method}")
    return response.get("responseData", {})


def record(socket, settings):
    if call(socket, "GetRecordStatus")["outputActive"]:
        raise ValueError("a recording is already running")
    scene = call(socket, "GetCurrentProgramScene")["currentProgramSceneName"]
    profile = call(socket, "GetProfileList")["currentProfileName"]
    if (scene, profile) != (settings["scene"], settings["profile"]):
        raise ValueError("select the configured OBS scene and profile first")
    if (
        input(f"Check the window and audio in OBS ({scene}). Type record to begin: ")
        != "record"
    ):
        raise ValueError("recording cancelled")
    call(socket, "StartRecord")
    try:
        input("Recording. Press Enter to stop. ")
    except (EOFError, KeyboardInterrupt):
        pass
    finally:
        result = call(socket, "StopRecord")
    return Path(result["outputPath"])


def live(settings):
    if not sys.stdin.isatty():
        raise ValueError("live capture requires an interactive terminal")
    password = getpass.getpass("OBS WebSocket password: ")
    with closing(
        websocket.create_connection(
            "ws://127.0.0.1:4455", timeout=15, http_no_proxy=["127.0.0.1"]
        )
    ) as socket:
        identify(socket, password)
        return record(socket, settings)
