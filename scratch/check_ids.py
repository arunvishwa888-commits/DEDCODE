import re

with open('templates/index.html', 'r', encoding='utf-8') as f:
    html = f.read()

matches = re.findall(r'getElementById\(["\']([^"\']+)["\']\)', html)
unique_ids = set(matches)
print(f'Total getElementById references: {len(matches)} ({len(unique_ids)} unique IDs)')

missing = []
for el_id in sorted(unique_ids):
    if f'id="{el_id}"' not in html and f"id='{el_id}'" not in html:
        missing.append(el_id)

print(f'Missing element IDs: {len(missing)}')
for m in missing:
    print(f'  - {m}')
