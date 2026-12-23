{
  lib,
  stdenvNoCC,
  python3,
  ffmpeg,
  vhs,
  makeWrapper,
  ruff,
}:
let
  python = python3.withPackages (p: [ p.websocket-client ]);
in
stdenvNoCC.mkDerivation {
  pname = "terminal-demos";
  version = "0.1.0";
  src = ./.;
  nativeBuildInputs = [ makeWrapper ];
  nativeCheckInputs = [
    python
    ruff
    ffmpeg
  ];
  doCheck = true;
  checkPhase = ''
    ruff check .
    python -m unittest -v
  '';
  installPhase = ''
    mkdir -p $out/lib
    cp demo.py obs.py Apple.swift example.tape $out/lib
    makeWrapper ${python}/bin/python $out/bin/demo \
      --prefix PATH : ${
        lib.makeBinPath [
          ffmpeg
          vhs
        ]
      } \
      --add-flags "$out/lib/demo.py"
  '';
  meta.mainProgram = "demo";
}
