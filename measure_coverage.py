import ast
import json
import sys
import threading
import unittest
from pathlib import Path


root = Path.cwd()
sources = {str(root / name): name for name in ("core.py", "housing.py", "identity.py", "repairs.py", "server.py")}
counts = {name: set() for name in sources.values()}


def tracer(frame, event, _):
    name = sources.get(frame.f_code.co_filename)
    if name is None:
        return None
    if event == "line":
        counts[name].add(frame.f_lineno)
    return tracer


threading.settrace(tracer)
sys.settrace(tracer)
result = unittest.TextTestRunner(verbosity=1).run(unittest.defaultTestLoader.discover("."))
sys.settrace(None)
threading.settrace(None)
totals = {}
for name, hits in counts.items():
    tree = ast.parse((root / name).read_text())
    statements = {node.lineno for node in ast.walk(tree) if isinstance(node, ast.stmt)}
    used = statements & hits
    totals[name] = [len(used), len(statements)]
print(json.dumps(totals))
hits = sum(value[0] for value in totals.values())
total = sum(value[1] for value in totals.values())
print(f"Combined application line estimate: {hits}/{total} ({hits / total:.1%})")
raise SystemExit(not result.wasSuccessful())
