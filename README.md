# terminal-demos

Capture a terminal window with OBS, render a repeatable VHS tape or import
a recording. Keep the source alongside a titled H.264 MP4 and a poster.
On supported Macs, generate local metadata and timed captions.

Run `demo` to see the commands and examples. Run `demo render` to make a
sample clip with the current terminal palette. Use `demo list` to find it.
Recording starts only after you choose `demo live` and confirm the preview.

## Install

Run `nix build` and `./result/bin/demo --help`, or add the flake input
`github:awill1988/terminal-demos` and include its Home Manager module.

```nix
{
  imports = [ inputs.terminal-demos.homeManagerModules.default ];
  programs.terminal-demos.settings = {
    font = "Menlo";
    annotation = "local";
    language = "en-US";
  };
}
```

Settings live in `~/.config/terminal-demos/config.toml`. Clips live in
`~/.local/share/terminal-demos/clips`. Both respect XDG overrides.
Use `annotation = "manual"` to skip automatic annotation. Keep secrets
out of settings, tapes, notes and recorded windows. Review outputs before sharing.

## Scripted capture

Run `demo render` for the bundled example, or pass your own tape with
`demo render walkthrough.tape`. Install Chrome or Chromium on
macOS. Tapes execute shell commands with your account permissions. Use trusted,
self-contained [VHS tapes](https://github.com/charmbracelet/vhs) without
`Output`, `Source` or display directives. The working directory is a new clip
directory. The harness supplies `width` (1920), `height` (1080), `fps` (30),
`font` and `size` (32). Frame rate conversion cannot recover missing frames.

The optional `theme` setting defaults to `~/.local/state/theme/theme.json`.
A snapshot with `base16.base00` through `base16.base0F` supplies VHS colors.
The clip retains the input `source.tape`, complete `demo.tape` and snapshot
when available. Render `source.tape` again after switching themes.

## Live capture

1. In OBS create and select a profile and a scene both named `Terminal Demos`
   or configure `profile` and `scene`. Set up a single terminal window source.
   Grant screen capture permission if prompted. Check the preview, crop and
   mute all audio sources for silent footage. Set the recording format to MKV.
2. Enable authenticated [OBS WebSocket v5](https://github.com/obsproject/obs-websocket)
   on port `4455`. Restrict server access to the local machine.
3. Run `demo live` from a separate window. Enter the password at the hidden
   prompt. Confirm the preview and type `record`. Press Enter to stop.

The client checks scene and profile names. OBS controls the actual sources,
audio and output dimensions. If the connection drops, stop recording in OBS.
OBS keeps its original recording. Use `demo ingest recording.mkv` for recovery.
Live color changes appear in the captured pixels. The snapshot records the
initial palette only.

## Edit and caption

- `demo list` prints IDs, dates and titles. `demo reveal ID` prints the
  folder and opens Finder on macOS.
- `demo ingest clip.mov --notes "Inspect a staged diff"` imports a clip.
  Local annotation uses notes when supplied, otherwise the scripted tape or
  text recognized from three frames. Check generated titles, tags, summaries
  and narration prompts for mistakes and sensitive content.
- `demo annotate ID --notes "Review a staged change"` retries annotation.
  It updates metadata and the outline without renaming files referenced by an editor.
- `demo transcribe ID narrated-export.mov` writes `narration.wav`,
  `captions.srt` and `captions.vtt` from the first audio track. Use the final
  edited timeline. Retrying replaces sidecars, so keep hand edits separately.

The Apple helper uses Swift command line tools with the macOS 26 SDK,
[Foundation Models](https://developer.apple.com/documentation/foundationmodels)
with Apple Intelligence available, and
[SpeechTranscriber](https://developer.apple.com/documentation/speech/speechtranscriber)
with installed speech assets for the configured locale. There is no cloud
fallback. Annotation failure keeps the video. Inspect any `.pending-*`
folder left by an interrupted render or export before removing it.

## Verification

Run `nix flake check` for lint, mocked OBS checks, timing tests and an FFmpeg
import. On macOS run `xcrun swiftc -typecheck Apple.swift`. Test actual window
selection with a disposable scene before capturing a real session.
