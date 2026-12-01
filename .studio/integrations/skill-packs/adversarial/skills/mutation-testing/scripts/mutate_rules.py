#!/usr/bin/env python3
"""Minimal mutation testing of gameplay rules with the standard ``ast`` module.

Use the project's real tool when there is one: mutmut or cosmic-ray (Python), Stryker
(JS/TS for Phaser or three.js), Stryker.NET (Unity C#), cargo-mutants (Bevy). This
file shows the loop those tools run, on a small damage rule, so the result can be read
and checked by hand:

1. parse the rule source and list mutation sites (comparison flips, arithmetic swaps,
   constant +/- 1, min/max swaps);
2. for each site, interpret the mutated rule with fresh local variables and run the test suite on it;
3. a mutant the suite does not fail on "survives": either the tests miss a behavior or
   the mutant is equivalent (no observable change), which must be argued, not assumed.

The "weak" suite only checks a typical hit; the "strong" suite pins the boundaries the
design document names (crit threshold, armor floor, damage cap). Everything runs in
memory; the number of mutants is the number of sites (a few dozen).

    python3 scripts/mutate_rules.py   # exit 0: weak suite leaves survivors, strong kills all but argued equivalents
"""

from __future__ import annotations

import argparse
import ast
import copy
import operator

RULES = '''
def damage(attack, armor, roll):
    base = attack - armor // 2
    if base < 1:
        base = 1
    if roll >= 95:
        base = base * 2
    return min(base, 999)
'''

COMPARE_SWAPS = {ast.Lt: ast.LtE, ast.LtE: ast.Lt, ast.Gt: ast.GtE, ast.GtE: ast.Gt}
ARITH_SWAPS = {ast.Add: ast.Sub, ast.Sub: ast.Add, ast.Mult: ast.FloorDiv, ast.FloorDiv: ast.Mult}


def sites(tree):
    """Yield (description, mutate(tree_copy)) for every mutation site."""
    found = []
    for index, node in enumerate(ast.walk(tree)):
        if isinstance(node, ast.Compare) and type(node.ops[0]) in COMPARE_SWAPS:
            new = COMPARE_SWAPS[type(node.ops[0])]
            found.append((index, f"line {node.lineno}: {type(node.ops[0]).__name__} -> {new.__name__}",
                          lambda n, new=new: n.ops.__setitem__(0, new())))
        elif isinstance(node, ast.BinOp) and type(node.op) in ARITH_SWAPS:
            new = ARITH_SWAPS[type(node.op)]
            found.append((index, f"line {node.lineno}: {type(node.op).__name__} -> {new.__name__}",
                          lambda n, new=new: setattr(n, "op", new())))
        elif isinstance(node, ast.Constant) and isinstance(node.value, int) and not isinstance(node.value, bool):
            for delta in (1, -1):
                found.append((index, f"line {node.lineno}: {node.value} -> {node.value + delta}",
                              lambda n, d=delta: setattr(n, "value", n.value + d)))
        elif isinstance(node, ast.Call) and getattr(node.func, "id", None) in ("min", "max"):
            other = "max" if node.func.id == "min" else "min"
            found.append((index, f"line {node.lineno}: {node.func.id} -> {other}",
                          lambda n, other=other: setattr(n.func, "id", other)))
    return found


# Only the integer operations used by this fixture and its single-site mutants.
OPERATIONS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.FloorDiv: operator.floordiv, ast.Lt: operator.lt, ast.LtE: operator.le,
    ast.Gt: operator.gt, ast.GtE: operator.ge,
}


def expression(node, values):
    if isinstance(node, ast.Name):
        return values[node.id]
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.BinOp):
        return OPERATIONS[type(node.op)](expression(node.left, values), expression(node.right, values))
    if isinstance(node, ast.Compare):
        return OPERATIONS[type(node.ops[0])](expression(node.left, values), expression(node.comparators[0], values))
    if isinstance(node, ast.Call) and node.func.id in ("min", "max"):
        bound = min if node.func.id == "min" else max
        return bound(expression(arg, values) for arg in node.args)
    raise ValueError(f"unsupported rule expression: {ast.dump(node)}")


def interpret(statements, values):
    for stmt in statements:
        if isinstance(stmt, ast.Assign):
            values[stmt.targets[0].id] = expression(stmt.value, values)
        elif isinstance(stmt, ast.If):
            interpret(stmt.body if expression(stmt.test, values) else stmt.orelse, values)
        elif isinstance(stmt, ast.Return):
            return expression(stmt.value, values)
        else:
            raise ValueError(f"unsupported rule statement: {ast.dump(stmt)}")


def damage_rule(tree):
    def damage(attack, armor, roll):
        return interpret(tree.body[0].body, {"attack": attack, "armor": armor, "roll": roll})
    return damage


def weak_suite(damage):
    assert damage(50, 20, 10) == 40


def strong_suite(damage):
    weak_suite(damage)
    assert damage(10, 40, 10) == 1            # armor floor: never below 1
    assert damage(10, 20, 10) == 1            # base exactly 0 is raised to 1
    assert damage(11, 20, 10) == 1            # base exactly 1 stays 1
    assert damage(12, 20, 10) == 2            # base 2 is not clamped
    assert damage(50, 20, 94) == 40           # roll 94 is not a crit
    assert damage(50, 20, 95) == 80           # roll 95 is a crit
    assert damage(600, 0, 95) == 999          # crit is capped
    assert damage(999, 0, 10) == 999          # cap is inclusive
    assert damage(1000, 0, 10) == 999
    assert damage(50, 21, 10) == 40           # armor halves with floor division
    assert damage(50, 22, 10) == 39


# Mutants argued to be equivalent: they change the code but no input can observe it.
# Keep this list short and reviewed; every entry needs the reason next to it.
EQUIVALENT = {
    "line 4: Lt -> LtE": "base == 1 is set to 1, which it already is",
    "line 4: 1 -> 2": "base < 2 only adds base == 1, which is set to 1 again",
}


def run(suite):
    tree = ast.parse(RULES)
    suite(damage_rule(tree))  # the original must pass
    survivors, total = [], 0
    for index, description, mutate in sites(tree):
        mutant = copy.deepcopy(tree)
        node = next(n for i, n in enumerate(ast.walk(mutant)) if i == index)
        mutate(node)
        total += 1
        try:
            suite(damage_rule(mutant))
        except (AssertionError, ArithmeticError, TypeError):
            continue  # killed
        survivors.append(description)
    return survivors, total


def main() -> int:
    weak, total = run(weak_suite)
    print(f"weak suite: {total - len(weak)}/{total} mutants killed; survivors:")
    for s in weak:
        print(f"  {s}")
    strong, total = run(strong_suite)
    unexplained = [s for s in strong if s not in EQUIVALENT]
    print(f"strong suite: {total - len(strong)}/{total} mutants killed")
    for s in strong:
        print(f"  survivor {s}: {EQUIVALENT.get(s, 'NOT EXPLAINED')}")
    if set(EQUIVALENT) - set(strong):
        print(f"FAIL: listed as equivalent but killed, so not equivalent: {sorted(set(EQUIVALENT) - set(strong))}")
        return 1
    if not weak:
        print("FAIL: the weak suite should leave survivors")
        return 1
    if unexplained:
        print("FAIL: the strong suite leaves survivors; add a test or argue each is equivalent")
        return 1
    print("OK: survivors point at the untested boundaries; the boundary suite kills every non-equivalent mutant")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--demo", action="store_true", help="run the built-in reference fixture (default)")
    parser.parse_args()
    raise SystemExit(main())
