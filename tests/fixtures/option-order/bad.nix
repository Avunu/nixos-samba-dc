# Known-bad input for tests/option_order.py. Each line with a violation carries a
# comment naming the marker. The checker must report exactly those lines.
{ name }:
{
  direct = {
    zeta = 1;
    alpha = 2; # option-order-violation
  };
  # A dynamic name has no place in the order.
  dynamic = {
    a = 1;
    "${name}" = 2; # option-order-violation
  };
  # A dotted group split by another binding.
  grouped = {
    a.x = 1;
    b = 2;
    a.y = 3; # option-order-violation
  };
  # inherit lines are not bindings, so this set is in order.
  inherited = {
    b = 1;
    inherit name;
    c = 2;
  };
  # An attribute set inside a list is an attribute set literal.
  listed = [
    {
      y = 1;
      x = 2; # option-order-violation
    }
  ];
  # A set nested inside another is checked too.
  nested = {
    outer = {
      zz = 1;
      aa = 2; # option-order-violation
    };
  };
  # A quoted name out of order.
  quoted = {
    m = 1;
    "k-late" = 2; # option-order-violation
  };
  # A rec set.
  recursive = rec {
    b = 1;
    a = 2; # option-order-violation
  };
}
