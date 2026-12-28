"""Put the English texts (en_static.py, en_pats.py) into src/index.src.html. Run it, then python3 build.py"""
import json, re, sys
from pathlib import Path
here = Path(__file__).resolve().parent; sys.path.insert(0, str(here))
import en_pats, en_static
p = here.parent.parent / "src" / "index.src.html"; s = p.read_text(encoding="utf-8")
for tag, data in (("DICT", en_static.D), ("PATS", en_pats.P)):
    s, n = re.subn(r"/\*I18N:%s\*/.*?/\*I18N:END\*/" % tag, lambda m: "/*I18N:%s*/%s/*I18N:END*/" % (tag, json.dumps(data, ensure_ascii=False, separators=(",", ":"))), s, count=1, flags=re.S); assert n == 1, tag
p.write_text(s, encoding="utf-8"); print("dict", len(en_static.D), "patterns", len(en_pats.P))
