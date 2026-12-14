import ast

with open("main.py", "r", encoding="utf-8") as f:
    s = f.read()

old_blk = """    import re as _re
    title = _re.sub(r"[<>\\r\\n]+", " ", str(title or "")).strip()
    if not title:
        title = "RakshaNet India Fact Check #Shorts"
    if len(title) > 98:
        base_t = title.replace("#Shorts", "").replace("#FactCheck", "").strip()[:76].strip()
        title = f"{base_t} #Shorts #FactCheck"[:98].strip()"""

new_blk = """    import re as _re
    clean_c = _re.sub(r"[<>\\r\\n]+", " ", str(claim or "")).strip() or "Fact Check Alert"
    yt_title = f"{tag} {clean_c[:65].strip()} #Shorts #FactCheck"[:98].strip()"""

if old_blk not in s:
    raise RuntimeError("old_blk not found")
s = s.replace(old_blk, new_blk, 1)

old_t = '"title": f"{tag} {claim[:75]} #Shorts #FactCheck",'
if old_t not in s:
    raise RuntimeError("old_t not found")
s = s.replace(old_t, '"title": yt_title,', 1)

ast.parse(s)
with open("main.py", "w", encoding="utf-8") as f:
    f.write(s)
print("YouTube yt_title fixed cleanly!")
