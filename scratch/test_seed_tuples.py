import sys
sys.path.append('backend')
import re

with open("backend/seed.py", "r", encoding="utf-8") as f:
    text = f.read()

# Inspect create_10_mods call
print("Inspecting line 135-145 of seed.py:")
lines = text.splitlines()
for idx, line in enumerate(lines[130:145], start=131):
    print(f"{idx}: {line}")

# Inspect py_data tuples
py_match = re.search(r'py_data = \[(.*?)\]\n\n    mods =', text, re.DOTALL)
if py_match:
    block = py_match.group(1)
    # count tuples
    tuples = block.split('\n\n')
    print(f"Total tuple blocks in py_data: {len(tuples)}")
    for idx, t in enumerate(tuples):
        print(f"Tuple {idx+1} line count: {len(t.splitlines())}")
