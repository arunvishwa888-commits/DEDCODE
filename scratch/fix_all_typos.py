import re

with open('backend/seed.py', 'r', encoding='utf-8') as f:
    text = f.read()

# Replace any dictionary closing parenthesis with closing brace
text = re.sub(r'("explanation":\s*"[^"]*")\)\),', r'\1}),', text)
text = re.sub(r'("explanation":\s*"[^"]*")\)', r'\1}', text)

with open('backend/seed.py', 'w', encoding='utf-8') as f:
    f.write(text)

print("Regex cleanups executed on backend/seed.py")
