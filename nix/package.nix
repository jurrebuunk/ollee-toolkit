# The ollee Python package (library + `ollee` command). Called from flake.nix with a Python
# package set, so it works as an app (packages.default) and as a library (overlay ->
# python3Packages.ollee).
{
  lib,
  buildPythonPackage,
  setuptools,
  bleak,
  pytestCheckHook,
  pytest-asyncio,
}:

let
  pyproject = builtins.fromTOML (builtins.readFile ../pyproject.toml);
in
buildPythonPackage {
  pname = "ollee";
  inherit (pyproject.project) version;
  pyproject = true;

  src = lib.fileset.toSource {
    root = ../.;
    fileset = lib.fileset.unions [
      ../pyproject.toml
      ../README.md
      ../LICENSE
      ../src
      ../tests
      ../tools
      ../docs
    ];
  };

  build-system = [ setuptools ];
  dependencies = [ bleak ];

  # offline tests only: protocol, firmware tables, CLI against the fake watch
  nativeCheckInputs = [ pytestCheckHook pytest-asyncio ];
  pythonImportsCheck = [ "ollee" "ollee_cli" ];

  meta = {
    description = "Talk to an Ollee Watch over Bluetooth: firmware command set, per-version support, CLI";
    homepage = "https://github.com/jurrebuunk/ollee-toolkit";
    license = lib.licenses.gpl3Plus;
    mainProgram = "ollee";
    platforms = lib.platforms.linux;
  };
}
