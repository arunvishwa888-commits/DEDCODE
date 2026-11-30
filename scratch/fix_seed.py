with open('backend/seed.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

lines[254] = '             {"id": 3, "question": "What distinguishes Data Science from traditional SQL reporting?", "options": ["Data Science does not use databases", "Data Science applies predictive modeling and statistical inference to uncover insights", "SQL reporting is faster", "They are identical"], "answer": "Data Science applies predictive modeling and statistical inference to uncover insights", "explanation": "Data Science extends historical reporting into predictive modeling and decision optimization."}\n'
lines[255] = '            )\n'

with open('backend/seed.py', 'w', encoding='utf-8') as f:
    f.writelines(lines)

print("Line 254 and 255 fixed!")
