import ast

with open("main.py", "r", encoding="utf-8") as f:
    s = f.read()

u1 = s.find("def upload_yt_short(")
a1 = s.find("import re as _re", u1)
a2 = s.find("meta = {", a1)
if u1 == -1 or a1 == -1 or a2 == -1:
    raise RuntimeError("Markers not found")

line_start = s.rfind("\n", 0, a1) + 1
indent = s[line_start:a1]

new_blk = (
    f'{indent}import re as _re\n'
    f'{indent}clean_c = _re.sub(r"[<>\\r\\n]+", " ", str(claim or "")).strip() or "Fact Check Alert"\n'
    f'{indent}yt_title = f"{{tag}} {{clean_c[:65].strip()}} #Shorts #FactCheck"[:98].strip()\n'
)

s = s[:line_start] + new_blk + s[a2:]
old_t = '"title": f"{tag} {claim[:75]} #Shorts #FactCheck",'
if old_t not in s:
    raise RuntimeError("old_t not found")
s = s.replace(old_t, '"title": yt_title,', 1)

ast.parse(s)
with open("main.py", "w", encoding="utf-8") as f:
    f.write(s)
print("YouTube yt_title fixed cleanly!")
