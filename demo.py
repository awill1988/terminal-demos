"""Local library for terminal demonstrations."""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import uuid
from datetime import datetime
from pathlib import Path

from obs import live, websocket


def settings():
    config = (
        Path(os.getenv("XDG_CONFIG_HOME", Path.home() / ".config"))
        / "terminal-demos/config.toml"
    )
    defaults = dict(
        theme="~/.local/state/theme/theme.json",
        font="Menlo",
        width=1920,
        height=1080,
        fps=30,
        size=32,
        profile="Terminal Demos",
        scene="Terminal Demos",
        language="en-US",
        annotation="local" if sys.platform == "darwin" else "manual",
    )
    if config.exists():
        defaults.update(tomllib.loads(config.read_text()))
    for field in ("width", "height", "size", "fps"):
        if type(defaults[field]) is not int or defaults[field] <= 0:
            raise ValueError(f"invalid {field}")
    if defaults["width"] % 2 or defaults["height"] % 2:
        raise ValueError("video dimensions must be even")
    if defaults["annotation"] not in ("local", "manual"):
        raise ValueError("annotation must be local or manual")
    if not re.fullmatch(r"[\w .+-]+", defaults["font"]):
        raise ValueError("invalid font")
    return defaults


def library():
    return (
        Path(os.getenv("XDG_DATA_HOME", Path.home() / ".local/share"))
        / "terminal-demos/clips"
    )


def save(path, content):
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as tmp:
        tmp.write(content)
    os.replace(tmp.name, path)


def save_json(path, data):
    save(path, json.dumps(data, indent=2) + "\n")


def slug(title):
    return (
        re.sub("[^a-z0-9]+", "-", title.lower()).strip("-")[:64].rstrip("-") or "demo"
    )


def run(*args):
    subprocess.run(args, check=True, stdin=subprocess.DEVNULL)


def ffmpeg(*args):
    run("ffmpeg", "-nostdin", "-loglevel", "error", *args)


def vhs_theme(snapshot):
    palette = snapshot["base16"]
    colors = [palette[f"base{i:02X}"] for i in range(16)]
    if not all(re.fullmatch("#[0-9a-fA-F]{6}", c) for c in colors):
        raise ValueError("invalid theme")
    keys = "black red green yellow blue magenta cyan white".split()
    normal = dict(zip(keys, [colors[i] for i in (0, 8, 11, 10, 13, 14, 12, 5)]))
    bright = {"bright" + k.title(): v for k, v in normal.items()}
    bright.update(brightBlack=colors[3], brightWhite=colors[7])
    return dict(
        name="Terminal",
        background=colors[0],
        foreground=colors[5],
        selection=colors[2],
        cursor=colors[5],
        **normal,
        **bright,
    )


def tape(source, config, snapshot):
    # A tape runs commands as the current user. Keep output and display settings owned here.
    if re.search(
        r"(?im)^\s*(output|source|set\s+(theme|width|height|fontsize|fontfamily|framerate))\b",
        source,
    ):
        raise ValueError(
            "remove Output, Source and managed display settings from the tape"
        )
    header = f"""Output capture.mp4
Set Width {config["width"]}
Set Height {config["height"]}
Set Framerate {config["fps"]}
Set FontSize {config["size"]}
Set FontFamily "{config["font"]}"
"""
    if snapshot:
        header += "Set Theme " + json.dumps(vhs_theme(snapshot)) + "\n"
    return header + source


def apple(operation, file, notes="", *args):
    if sys.platform != "darwin" or not Path("/usr/bin/xcrun").exists():
        raise ValueError("requires macOS 26 and Swift command line tools")
    helper = Path(__file__).with_name("Apple.swift")
    result = subprocess.run(
        ["/usr/bin/xcrun", "swift", helper, operation, file, *args],
        input=notes,
        text=True,
        stdout=subprocess.PIPE,
        timeout=600,
        check=True,
    )
    return json.loads(result.stdout)


def annotate(folder, metadata, notes):
    result = apple("annotate", folder / metadata["video"], notes)
    if not result["title"].strip() or not isinstance(result["outline"], list):
        raise ValueError("incomplete description")
    save(
        folder / "narration-outline.md",
        "".join("- " + line + "\n" for line in result["outline"]),
    )
    metadata.update({k: result[k] for k in ("title", "summary", "tags")})
    metadata["annotation"] = "local"


def timestamp(seconds, separator):
    ms = round(seconds * 1000)
    minutes, remainder = divmod(ms, 60000)
    return f"{minutes // 60:02}:{minutes % 60:02}:{remainder // 1000:02}{separator}{remainder % 1000:03}"


def captions(cues, kind):
    output = "WEBVTT\n\n" if kind == "vtt" else ""
    separator = "." if kind == "vtt" else ","
    if not cues:
        raise ValueError("no spoken words detected")
    for index, cue in enumerate(cues, 1):
        start, end = cue["start"], cue["end"]
        if not 0 <= start < end:
            raise ValueError("invalid speech timing")
        text = " ".join(cue["text"].split())
        output += f"{index}\n{timestamp(start, separator)} --> {timestamp(end, separator)}\n{text}\n\n"
    return output


def transcribe(folder, source, language):
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        wav = Path(tmp) / "narration.wav"
        ffmpeg("-i", source, "-vn", "-ar", "16000", "-ac", "1", wav)
        cues = apple("transcribe", wav, "", language)
        for kind in ("srt", "vtt"):
            save(folder / f"captions.{kind}", captions(cues, kind))
        os.replace(wav, folder / "narration.wav")


def capture(args, config):
    origin = args.command
    key = uuid.uuid4().hex[:12]
    root = library()
    folder = root / (".pending-" + key)
    theme = Path(config["theme"]).expanduser()
    snapshot = (
        json.loads(theme.read_text())
        if origin != "ingest" and theme.is_file()
        else None
    )
    evidence = args.notes
    if origin == "live":
        source = live(config)
    else:
        source = args.source.resolve(strict=True)
    folder.mkdir(parents=True)
    print(f"working directory: {folder}", file=sys.stderr)
    if snapshot:
        save_json(folder / "theme.json", snapshot)
    now = datetime.now().astimezone()
    metadata = dict(
        id=key,
        created=now.isoformat(),
        origin=origin,
        title=source.stem,
        annotation="pending",
        video="edit.mp4",
    )
    if origin == "render":
        script = source.read_text()
        evidence = evidence or script
        plan = tape(script, config, snapshot)
        save(folder / "source.tape", script)
        save(folder / "demo.tape", plan)
        metadata["vhs"] = subprocess.check_output(
            ["vhs", "--version"], text=True
        ).strip()
        subprocess.run(
            ["vhs", "--quiet", "demo.tape"], cwd=folder, check=True, stdout=sys.stderr
        )
        source = folder / "capture.mp4"
    else:
        suffix = source.suffix.lower()
        if suffix not in (
            ".mov",
            ".mp4",
            ".mkv",
            ".webm",
            ".m4v",
            ".avi",
            ".flv",
            ".ts",
        ):
            raise ValueError("unsupported source extension")
        source = Path(shutil.copyfile(source, folder / ("source" + suffix)))
    edit = folder / metadata["video"]
    ffmpeg(
        "-i",
        source,
        "-map",
        "0:v:0",
        "-map",
        "0:a:0?",
        "-vf",
        "pad=ceil(iw/2)*2:ceil(ih/2)*2",
        "-pix_fmt",
        "yuv420p",
        "-c:v",
        "libx264",
        "-crf",
        "16",
        "-c:a",
        "aac",
        "-movflags",
        "+faststart",
        *(["-r", str(config["fps"])] if origin == "render" else []),
        edit,
    )
    ffmpeg("-i", edit, "-frames:v", "1", folder / "poster.png")
    if config["annotation"] == "local":
        try:
            annotate(folder, metadata, evidence)
        except (ValueError, OSError, KeyError, subprocess.SubprocessError) as error:
            print(f"annotation pending: {error}", file=sys.stderr)
    name = slug(metadata["title"])
    metadata["video"] = name + ".mp4"
    if (folder / metadata["video"]).exists() and edit.name != metadata["video"]:
        metadata["video"] = name + "-edit.mp4"
    edit.rename(folder / metadata["video"])
    save_json(folder / "metadata.json", metadata)
    destination = root / f"{now.date()}--{name}--{key}"
    folder.rename(destination)
    print(destination / metadata["video"])


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(
        prog="demo",
        description="Record, render and find terminal demos.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""Examples
  demo render                     Render the bundled example with your current colors
  demo render walkthrough.tape    Run a trusted VHS script
  demo ingest recording.mov       Import an existing recording
  demo list                       Find a clip ID

Run demo COMMAND --help for details.""",
    )
    commands = parser.add_subparsers(title="Actions", dest="command", metavar="COMMAND")
    actions = {
        "render": "Render a trusted VHS tape or the bundled example",
        "live": "Record a window using a configured local OBS scene",
        "ingest": "Import a video into the clip library",
        "list": "List clips with their IDs and creation dates",
        "reveal": "Show a clip folder and open it on macOS",
        "annotate": "Regenerate a clip description and outline on macOS",
        "transcribe": "Generate captions from a narrated video on macOS",
    }
    for name, description in actions.items():
        cmd = commands.add_parser(name, help=description, description=description)
        if name in ("annotate", "transcribe", "reveal"):
            cmd.add_argument("id", metavar="ID", help="clip ID from demo list")
        if name == "render":
            cmd.add_argument(
                "source",
                type=Path,
                nargs="?",
                metavar="TAPE",
                default=Path(__file__).with_name("example.tape"),
                help="trusted VHS script that runs with your account permissions",
            )
        elif name in ("ingest", "transcribe"):
            cmd.add_argument(
                "source", type=Path, metavar="VIDEO", help="path to the video file"
            )
        if name in ("live", "render", "ingest", "annotate"):
            cmd.add_argument(
                "--notes",
                default="",
                help="description for local annotation instead of frame text",
            )
    args = parser.parse_args()
    if args.command is None:
        parser.print_help()
        return
    config = settings()
    if args.command in ("live", "render", "ingest"):
        return capture(args, config)
    for path in sorted(library().glob("*--*/metadata.json"), reverse=True):
        metadata = json.loads(path.read_text())
        folder = path.parent
        if args.command == "list":
            print(metadata["id"], metadata["created"], metadata["title"])
        elif metadata["id"] == args.id:
            if args.command == "reveal":
                print(folder)
                if sys.platform == "darwin":
                    run("/usr/bin/open", folder)
            elif args.command == "transcribe":
                transcribe(folder, args.source.resolve(strict=True), config["language"])
            else:
                annotate(folder, metadata, args.notes)
                save_json(path, metadata)
            return
    if args.command != "list":
        raise ValueError("clip ID not found")


if __name__ == "__main__":
    try:
        main()
    except (
        OSError,
        ValueError,
        KeyError,
        subprocess.SubprocessError,
        websocket.WebSocketException,
    ) as error:
        sys.exit(f"demo: {error}")
