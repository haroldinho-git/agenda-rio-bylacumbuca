"""Gera dados/bairros.json, dados/ruas.json e dados/mapa.json a partir da Overture Maps.
Só precisa rodar uma vez. Uso: python3 base.py PASTA_COM_PARQUET (ver README)."""
import sys, json, re, collections, statistics
from pathlib import Path
import pyarrow.parquet as pq, shapely
from shapely.ops import unary_union
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from atualizar import norm, chave_rua, DADOS
P = Path(sys.argv[1])
le = lambda n: pq.read_table(P / (n + ".pq")).to_pylist()
nome = lambda r: (r["names"] or {}).get("primary")
SUL = "Botafogo,Catete,Copacabana,Cosme Velho,Flamengo,Glória,Gávea,Humaitá,Ipanema,Jardim Botânico,Lagoa,Laranjeiras,Leblon,Leme,Rocinha,São Conrado,Urca,Vidigal"
CEN = "Centro,Lapa,Santa Teresa,Saúde,Gamboa,Santo Cristo,Cidade Nova,Estácio,Catumbi,Rio Comprido,Caju,Paquetá,Fátima"
OES = "Anil,Bangu,Barra Olímpica,Barra da Tijuca,Barra de Guaratiba,Camorim,Campo Grande,Campo dos Afonsos,Cidade de Deus,Cosmos,Curicica,Deodoro,Freguesia (Jacarepaguá),Gardênia Azul,Gericinó,Grumari,Guaratiba,Inhoaíba,Itanhangá,Jabour,Jacarepaguá,Jardim Sulacap,Joá,Magalhães Bastos,Paciência,Padre Miguel,Pechincha,Pedra de Guaratiba,Praça Seca,Realengo,Recreio dos Bandeirantes,Santa Cruz,Santíssimo,Senador Camará,Senador Vasconcelos,Sepetiba,Tanque,Taquara,Vargem Grande,Vargem Pequena,Vila Kennedy,Vila Militar,Vila Valqueire,Ilha de Guaratiba"
ZR = {b: z for z, l in (("Zona Sul", SUL), ("Centro", CEN), ("Zona Oeste", OES)) for b in l.split(",")}
ZC = {"Niterói": "Niterói e São Gonçalo", "São Gonçalo": "Niterói e São Gonçalo", "Maricá": "Niterói e São Gonçalo", "Itaboraí": "Niterói e São Gonçalo"}
CID = "Rio de Janeiro,Niterói,São Gonçalo,Nova Iguaçu,Duque de Caxias,Belford Roxo,São João de Meriti,Nilópolis,Mesquita,Queimados,Maricá,Itaboraí,Magé,Seropédica,Itaguaí,Japeri".split(",")
A = [(r["subtype"], nome(r), shapely.make_valid(shapely.from_wkb(r["geometry"]))) for r in le("divarea") if r["class"] == "land"]
cid = {n: g for s, n, g in A if s == "locality" and n in CID}
bairros, polig = [], []
for s, n, g in A:
    if s != "macrohood" and not (s == "neighborhood" and n == "Ricardo de Albuquerque"): continue
    p = g.representative_point()
    c = next((k for k, G in cid.items() if G.contains(p)), None)
    if not c: continue
    z = (ZR.get(n, "Zona Norte") if c == "Rio de Janeiro" else ZC.get(c, "Baixada"))
    m = g.centroid if g.contains(g.centroid) else p
    bairros.append([n, c, z, round(m.y, 5), round(m.x, 5), round((g.area / 3.1416) ** .5 * 106, 2)])
    polig.append((n, c, g))
for c, g in cid.items():
    if (c, c) not in {(b[0], b[1]) for b in bairros}:
        d = [b for b in bairros if b[0] == "Centro" and b[1] == c]
        p = g.representative_point()
        la, lo = (d[0][3], d[0][4]) if d else (p.y, p.x)
        if c != "Rio de Janeiro": bairros.append([c, c, ZC.get(c, "Baixada"), la, lo, 15])
dump = lambda x: json.dumps(x, ensure_ascii=False, separators=(",", ":"))
(DADOS / "bairros.json").write_text("[\n" + ",\n".join(map(dump, bairros)) + "\n]\n", "utf8")

t = pq.read_table(P / "addresses.pq")
xy = shapely.get_coordinates(shapely.from_wkb(t["geometry"].to_numpy(zero_copy_only=False)))
grupo = collections.defaultdict(list)
cache = {}
for i, (r, n, cep, lv) in enumerate(zip(t["street"].to_pylist(), t["number"].to_pylist(), t["postcode"].to_pylist(), t["address_levels"].to_pylist())):
    c = lv[-1]["value"] if lv else None
    if c not in CID or not r: continue
    if r not in cache: cache[r] = chave_rua(r)
    m = re.match(r"\d+", n or "")
    v = int(m[0]) if m else 0
    # faixa de 20 números; a célula de ~1 km separa ruas homônimas
    grupo[c, cache[r], v // 20, round(xy[i][1] * 90), round(xy[i][0] * 90)].append((xy[i][1], xy[i][0], v))
ruas = {c: collections.defaultdict(list) for c in CID}
for (c, r, *_), v in grupo.items():
    if len(r) < 4 or not v: continue
    ruas[c][r].append([round(statistics.median(x[0] for x in v) * 1e5), round(statistics.median(x[1] for x in v) * 1e5), min(x[2] for x in v), max(x[2] for x in v)])
(DADOS / "ruas.json").write_text("{\n" + ",\n".join(dump(c) + ":{\n" + ",\n".join(dump(r) + ":" + dump(p) for r, p in sorted(R.items())) + "\n}" for c, R in ruas.items()) + "\n}\n", "utf8")

# ---------- desenho do mapa ----------
caixa = shapely.box(-43.80, -23.10, -42.95, -22.65)
def aneis(g, tol, minimo=0):
    g = shapely.make_valid(g.intersection(caixa).simplify(tol))
    out = []
    for p in getattr(g, "geoms", [g]):
        if p.geom_type == "Polygon" and p.area > minimo:
            out.append([[[round(y, 5), round(x, 5)] for x, y in q.coords] for q in [p.exterior, *p.interiors]])
    return out
def linhas(gs, tol):
    g = shapely.line_merge(unary_union(gs)).intersection(caixa).simplify(tol)
    return [[[round(y, 5), round(x, 5)] for x, y in l.coords] for l in getattr(g, "geoms", [g]) if l.geom_type == "LineString"]
G = lambda r: shapely.make_valid(shapely.from_wkb(r["geometry"]))
W = le("water"); Lu = le("landuse"); Ld = le("land"); Sg = le("seg")
mar = unary_union([G(r) for r in W if r["subtype"] == "ocean" and "Polygon" in G(r).geom_type])
agua = unary_union([G(r) for r in W if r["subtype"] in ("lake", "water", "reservoir", "physical", "river", "canal") and "Polygon" in G(r).geom_type and G(r).area > 2e-6 and r["class"] not in ("bay", "cape", "wastewater")])
terra = caixa.difference(mar)
verde = unary_union([G(r) for r in Lu if r["subtype"] in ("park", "protected", "golf") and "Polygon" in G(r).geom_type and G(r).area > 1e-6] + [G(r) for r in Ld if r["subtype"] in ("forest", "shrub") and "Polygon" in G(r).geom_type and G(r).area > 2e-6]).intersection(terra)
praia = unary_union([G(r) for r in Ld if r["class"] == "beach" and "Polygon" in G(r).geom_type])
via = lambda *c: [shapely.from_wkb(r["geometry"]) for r in Sg if r["subtype"] == "road" and r["class"] in c]
mapa = {"terra": aneis(terra, 6e-5, 3e-7), "agua": aneis(agua, 6e-5, 3e-6), "verde": aneis(verde, 1.6e-4, 6e-6), "praia": aneis(praia, 4e-5),
        "expressa": linhas(via("motorway", "trunk"), 6e-5), "avenida": linhas(via("primary", "secondary"), 5e-5), "rua": linhas(via("tertiary"), 5e-5),
        "bairros": [[n, c, aneis(g, 8e-5)] for n, c, g in polig if c in ("Rio de Janeiro", "Niterói")]}
# ruas pequenas só onde costuma haver show (Centro, Zona Sul, Grande Tijuca, Icaraí)
nucleo = shapely.box(-43.262, -23.000, -43.155, -22.885).union(shapely.box(-43.135, -22.915, -43.095, -22.885))
mapa["local"] = linhas([x for x in via("residential", "living_street", "unclassified", "pedestrian") if x.intersects(nucleo)], 4e-5)
(DADOS / "mapa.json").write_text("{\n" + ",\n".join(dump(k) + ":" + dump(v) for k, v in mapa.items()) + "\n}\n", "utf8")
print({k: (len(v), len(dump(v))) for k, v in mapa.items()}, len(bairros), sum(map(len, ruas.values())))
