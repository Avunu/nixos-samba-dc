# Attribute sets are alphabetised. This check reads
# every .nix file in the repository (except .scratch and tests/fixtures) and fails
# when a set is out of order. The checker is option_order.py, beside this file.
#
# It first tests itself on tests/fixtures/option-order: good.nix must pass, and every
# line marked in bad.nix must be reported and nothing else.
{ pkgs, checks }:
let
  python = pkgs.python3.withPackages (ps: [ ps.tree-sitter ]);
in
checks.script "option-order"
  {
    src = ../.;
    tools = [ python ];
  }
  ''
    python3 -I ${./option_order.py} \
      --grammar ${pkgs.tree-sitter-grammars.tree-sitter-nix}/parser \
      --self-test tests/fixtures/option-order \
      .
  ''
