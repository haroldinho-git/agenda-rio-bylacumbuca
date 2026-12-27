"""Gera dados/lugares.json: nome normalizado -> coordenadas de praças, teatros, bares, casas de show etc."""
import sys, json, re, collections
from pathlib import Path
import pyarrow.parquet as pq, shapely
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from atualizar import norm, DADOS
P = Path(sys.argv[1])
PAL = re.compile(r"\b(praca|largo|teatro|theatro|arena|lona|quadra|posto \d+|centro cultural|centro de|museu|igreja|sesc|sesi|clube|club|bar|"
                 r"botequim|pub|casa|espaco|galpao|parque|quinta|estadio|feira|mirante|morro|cidade d[eoa]|quilombo|studio|estudio|"
                 r"quiosque|music|rock|hall|jockey|circo|fundicao|samba|bistro|cafe|shopping|mercado|viaduto|campo de|ilha|deck|"
                 r"gremio|gres|biblioteca|fundacao|instituto|solar|palacio|villa|hostel|cervejaria|livraria|anfiteatro|pier|aquario)\b")
L = collections.defaultdict(set)
for arq in ("places", "landuse", "land", "divarea"):
    for r in pq.read_table(P / (arq + ".pq"), columns=["names", "geometry"]).to_pylist():
        n = norm((r["names"] or {}).get("primary"))
        if not n or len(n) > 60 or not PAL.search(n): continue
        g = shapely.from_wkb(r["geometry"])
        if arq == "divarea" and g.area > 1e-5: continue
        c = g.centroid
        L[n].add((round(c.y, 4), round(c.x, 4)))
dump = lambda x: json.dumps(x, ensure_ascii=False, separators=(",", ":"))
R = {n: [[round(a * 1e4), round(b * 1e4)] for a, b in sorted(v)] for n, v in sorted(L.items()) if len(v) <= 12}
(DADOS / "lugares.json").write_text("{\n" + ",\n".join(dump(k) + ":" + dump(v) for k, v in R.items()) + "\n}\n", "utf8")
print(len(R), (DADOS / "lugares.json").stat().st_size)
