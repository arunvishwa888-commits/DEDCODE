import sys
sys.path.append('backend')

with open("backend/seed.py", "r", encoding="utf-8") as f:
    text = f.read()

text = text.replace("def seed_demo_data():", "def seed_demo_data():\n    global py_data_check, ds_data_check, fde_data_check")
text = text.replace("mods[\"python\"] = create_10_mods(\"py\", py_data)", "py_data_check = py_data\n    ds_data_check = ds_data\n    fde_data_check = fde_data\n    return")

ns = {}
exec(text, ns)
try:
    ns['seed_demo_data']()
except Exception as e:
    print("Caught exception:", e)

if 'py_data_check' in ns:
    print("ds_data lengths:", [len(x) for x in ns['ds_data_check']])
    print("fde_data lengths:", [len(x) for x in ns['fde_data_check']])
    print("py_data lengths:", [len(x) for x in ns['py_data_check']])
    for idx, item in enumerate(ns['py_data_check']):
        if len(item) != 9:
            print(f"Mismatch in py_data item {idx+1}: len={len(item)}")
            print("Content:", item)
