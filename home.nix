{
  config,
  pkgs,
  lib,
  ...
}:
let
  cfg = config.programs.terminal-demos;
  format = pkgs.formats.toml { };
in
{
  options.programs.terminal-demos = {
    package = lib.mkOption {
      type = lib.types.package;
      default = pkgs.callPackage ./package.nix { };
    };
    settings = lib.mkOption {
      type = lib.types.nullOr format.type;
      default = null;
      description = "Set to install demo with these config.toml overrides.";
    };
  };
  config = lib.mkIf (cfg.settings != null) {
    home.packages = [ cfg.package ];
    xdg.configFile."terminal-demos/config.toml".source = format.generate "config.toml" cfg.settings;
    xdg.configFile."terminal-demos/scripts/example.tape".source = ./example.tape;
  };
}
