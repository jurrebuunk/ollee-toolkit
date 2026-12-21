{
  description = "ollee: Python package and CLI for the Ollee Watch";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";

  outputs =
    { self, nixpkgs }:
    let
      systems = [ "x86_64-linux" "aarch64-linux" ];
      forAll = f: nixpkgs.lib.genAttrs systems (system: f nixpkgs.legacyPackages.${system});
    in
    {
      # nix run github:jurrebuunk/ollee-toolkit -- status
      packages = forAll (pkgs: rec {
        ollee = pkgs.python3Packages.toPythonApplication (pkgs.python3Packages.callPackage ./nix/package.nix { });
        default = ollee;
      });

      # In a NixOS flake: nixpkgs.overlays = [ inputs.ollee.overlays.default ];
      # then pkgs.ollee (the command) and python3Packages.ollee (the library).
      overlays.default = final: prev: {
        pythonPackagesExtensions = prev.pythonPackagesExtensions ++ [
          (pyfinal: pyprev: { ollee = pyfinal.callPackage ./nix/package.nix { }; })
        ];
        ollee = final.python3Packages.toPythonApplication final.python3Packages.ollee;
      };

      # nix develop: Python with everything for tests and the research tools
      devShells = forAll (pkgs: {
        default = pkgs.mkShell {
          packages = [
            (pkgs.python3.withPackages (
              ps: with ps; [ bleak pytest pytest-asyncio capstone build ]
            ))
            pkgs.librsvg # rsvg-convert, to preview docs/status/*.svg
          ];
          shellHook = ''
            export PYTHONPATH="$PWD/src''${PYTHONPATH:+:$PYTHONPATH}"
            echo "ollee dev shell: pytest | python -m ollee_cli --fake status | python tools/gen_docs.py"
          '';
        };
      });

      checks = forAll (pkgs: { package = self.packages.${pkgs.system}.default; });
    };
}
