#!/usr/bin/env python3
"""Relê a agenda do La Cumbuca e regrava dados/shows.json.

Só usa a biblioteca padrão. Rode com:  python3 atualizar.py
  --arquivo feed.json   lê um feed já baixado em vez de acessar o blog
"""
import argparse, datetime as dt, html, json, re, sys, time, unicodedata, urllib.request
from pathlib import Path

sys.dont_write_bytecode = True
RAIZ = Path(__file__).resolve().parent
DADOS = RAIZ / "dados"
FEED = "http://www.lacumbuca.com/feeds/posts/default/-/agenda?alt=json&max-results=3"
MESES = "janeiro fevereiro marco abril maio junho julho agosto setembro outubro novembro dezembro".split()
RIO = dt.timezone(dt.timedelta(hours=-3))


def norm(s):
    s = unicodedata.normalize("NFD", s or "").encode("ascii", "ignore").decode().lower()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", s).split())


TIPOS = {"av": "avenida", "r": "rua", "pca": "praca", "est": "estrada", "estr": "estrada", "rod": "rodovia",
         "lad": "ladeira", "tv": "travessa", "trav": "travessa", "lgo": "largo", "bvd": "boulevard"}
MIUDAS = {"de", "da", "do", "das", "dos", "e"}
TITULOS = {"dr": "doutor", "gen": "general", "alm": "almirante", "prof": "professor", "pres": "presidente",
           "cel": "coronel", "eng": "engenheiro", "sen": "senador", "mal": "marechal", "cap": "capitao"}
VIA = re.compile(r"^(rua|r|avenida|av|praca|pca|estrada|estr|est|rodovia|rod|ladeira|travessa|tv|largo|boulevard|praia|"
                 r"alameda|beco|via|parque|campo|caminho)\b")


def chave_rua(s):
    p = norm(s).split()
    if p and p[0] in TIPOS:
        p[0] = TIPOS[p[0]]
    return " ".join(TITULOS.get(x, x) for x in p if x not in MIUDAS)


# ---------- leitura do blog ----------

def baixar(url):
    for i in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (agenda-rio)"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except Exception as e:  # rede instável: tenta de novo
            erro = e
            time.sleep(3 * (i + 1))
    raise SystemExit(f"Não consegui ler o blog: {erro}. Os dados antigos foram mantidos.")


def limpa(s):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", s)).split())


def preco(p):
    """{'g': grátis?, 'v': menor valor em reais ou None, 'e': esgotado?}"""
    n = norm(p)
    t = re.sub(r"\d+\s*[º°ªo]?\s*lote|\d+\s*kg|\d{1,2}h\d{0,2}|\d{1,2}/\d{1,2}", " ", p, flags=re.I)
    vals = [float(x.replace(".", "").replace(",", ".")) for x in re.findall(r"\d+(?:\.\d{3})*(?:,\d+)?", t)]
    gratis = "gratis" in n or "contribuicao voluntaria" in n or bool(re.match(r"\d+ kg", n))
    return {"g": gratis, "v": 0 if gratis else (min(vals) if vals else None), "e": "esgotad" in n}


def ler_post(corpo):
    shows, ruins = [], []
    for bloco in re.findall(r"<blockquote[^>]*>(.*?)</blockquote>", corpo, re.S | re.I):
        link = re.search(r"<a\s[^>]*?href\s*=\s*[\"']?([^\"'\s>]+)", bloco, re.I)
        linhas = [limpa(x) for x in re.split(r"<br\s*/?>|</?(?:div|p)[^>]*>", bloco, flags=re.I)]
        linhas = [x for x in linhas if x]
        k = next((i for i, x in enumerate(linhas) if re.search(r"\d{1,2}/\d{1,2}/20\d\d", x)), None)
        if not k:
            if linhas:
                ruins.append(" | ".join(linhas)[:120])
            continue
        d, m, a = map(int, re.search(r"(\d{1,2})/(\d{1,2})/(20\d\d)", linhas[k]).groups())
        try:
            data = dt.date(a, m, d).isoformat()
        except ValueError:
            ruins.append(" | ".join(linhas)[:120])
            continue
        s = {"t": " ".join(linhas[:k]), "d": data, "h": "", "p": "", "l": "",
             "u": html.unescape(link.group(1)) if link and link.group(1).startswith("http") else ""}
        resto = []
        for x in linhas[k + 1:]:
            n = norm(x)
            if n.startswith("preco"):
                s["p"] = x.split(":", 1)[-1].strip()
            elif n.startswith("horario"):
                h = re.search(r"(\d{1,2})\s*[h:]\s*(\d{2})?", x)
                s["h"] = f"{int(h[1]):02d}:{h[2] or '00'}" if h else ""
            elif n not in ("informacao", "informacoes"):
                resto.append(x)
        s["l"] = " - ".join(resto).strip(" -")
        shows.append(s)
    return shows, ruins


def recado(corpo):
    """O texto que abre o post do mês, antes do primeiro show. Vazio se não houver ou se parecer outra coisa."""
    partes = re.split(r"<blockquote", corpo, maxsplit=1, flags=re.I)
    if len(partes) < 2:
        return ""
    t = limpa(re.sub(r"<(script|style)\b.*?</\1>", " ", partes[0], flags=re.S | re.I))
    t = re.sub(r"\s+([,.!?;:])", r"\1", t)  # links no meio do texto deixam espaço antes da pontuação
    return t if 20 <= len(t) <= 1500 else ""


def juntar(feed):
    """O post do mês mais novo manda; os anteriores só cobrem os dias antes dele."""
    posts = []
    for e in feed["feed"].get("entry", []):
        m = re.search(r"agenda de shows (?:em|de) (\w+) (?:de )?(20\d\d)", norm(e["title"]["$t"]))
        if m and m[1] in MESES:
            corpo = (e.get("content") or e.get("summary"))["$t"]
            url = next((l["href"] for l in e["link"] if l["rel"] == "alternate"), "")
            posts.append((dt.date(int(m[2]), MESES.index(m[1]) + 1, 1).isoformat(), corpo, url, e["updated"]["$t"]))
    posts.sort(reverse=True)
    shows, ruins, limite = [], [], "9999"
    for inicio, corpo, _, _ in posts:
        s, r = ler_post(corpo)
        shows += [x for x in s if x["d"] < limite]
        ruins += r
        limite = inicio
    return shows, ruins, posts


# ---------- locais ----------

A_CONFIRMAR = re.compile(r"\b(a (confirmar|definir|divulgar|anunciar)|(nao|sera) (foi )?(divulgado|revelado|definido|confirmado|anunciado|informado)|"
                         r"(local|lugar|endereco) secreto|em breve)\b")


class Geo:
    def __init__(self):
        le = lambda n: json.loads((DADOS / n).read_text("utf8"))
        self.bairros = le("bairros.json")   # [nome, cidade, zona, lat, lon, raio_km]
        self.ruas = le("ruas.json")         # cidade -> rua -> [[lat, lon, n_min, n_max], ...] (1e-5 grau)
        self.fixos = le("locais-fixos.json")
        self.lugares = le("lugares.json")   # nome -> [[lat, lon], ...] (1e-4 grau)
        self.cidades = {norm(c): c for c in self.ruas}
        self.idx, self.conferir = {}, []
        for b in self.bairros:
            self.idx.setdefault((norm(b[0]), b[1]), b)

    def bairro(self, partes, cidade):
        apelidos = self.fixos["bairros"]
        # "Pechincha - Jacarepaguá": o bairro específico vale mais que a região
        for p in sorted(reversed(partes), key=lambda p: norm(p) in ("jacarepagua", "ilha do governador")):
            n = norm(p)
            for q in (n, norm(apelidos.get(n, "")), re.sub(r"^praia (de |do |da )?", "", n)):
                if (q, cidade) in self.idx:
                    return self.idx[q, cidade]
        return None

    def rua(self, rua, num, cidade, b):
        R, k = self.ruas.get(cidade, {}), chave_rua(rua)
        pts = R.get(k)
        if not pts and " " in k:  # "Rua Carlos Halfeld" = "Rua Doutor Carlos Halfeld"
            tipo, nome = k.split(" ", 1)
            pts = next((R[q] for t in sorted(set(TITULOS.values())) if (q := f"{tipo} {t} {nome}") in R), None)
        if not pts:
            return None
        def custo(p):
            la, lo = p[0] / 1e5, p[1] / 1e5
            longe = 0 if not b else (((la - b[3]) * 111) ** 2 + ((lo - b[4]) * 102) ** 2) ** .5
            fora = 0 if num is None or p[2] <= num <= p[3] else min(abs(num - p[2]), abs(num - p[3]))
            return max(0, longe - (b[5] if b else 0)) * 400 + fora
        m = min(pts, key=custo)
        la, lo = m[0] / 1e5, m[1] / 1e5
        if b and (((la - b[3]) * 111) ** 2 + ((lo - b[4]) * 102) ** 2) ** .5 > b[5] + 1.5:
            return None  # rua homônima em outro canto da cidade
        return la, lo

    def lugar(self, nomes, b):
        """Procura pelo nome do lugar; sem bairro, só aceita nome que exista num ponto único."""
        for n in nomes:
            n = norm(re.sub(r"\(.*?\)", " ", n))
            pts = [(a / 1e4, o / 1e4) for a, o in self.lugares.get(n, [])]
            if b:
                pts = [p for p in pts if self.km(p, b) < b[5] + 1]
                if pts:
                    return min(pts, key=lambda p: self.km(p, b))
            elif pts and all(abs(p[0] - pts[0][0]) + abs(p[1] - pts[0][1]) < .008 for p in pts):
                return pts[0]
        return None

    @staticmethod
    def km(p, b):
        return (((p[0] - b[3]) * 111) ** 2 + ((p[1] - b[4]) * 102) ** 2) ** .5

    def local(self, texto):
        partes = [x.strip() for x in re.split(r"\s+-\s+", texto) if x.strip()] or ["Local não informado"]
        cidade = "Rio de Janeiro"
        if len(partes) > 1 and norm(partes[-1]) in self.cidades:
            cidade = self.cidades[norm(partes[-1])]
            partes = partes[:-1]
        i_rua = next((i for i, p in enumerate(partes) if VIA.match(norm(p)) and re.search(r",\s*(s/?n|km|\d)", p, re.I)), None)
        if i_rua is None:
            i_rua = next((i for i, p in enumerate(partes) if i and re.match(r"(rua|r|avenida|av|estrada|rodovia|ladeira) ", norm(p))), None)
        b = self.bairro(partes[1:] or partes, cidade) or self.bairro(partes, cidade)
        nome, endereco = partes[0], partes[i_rua] if i_rua else ""
        if A_CONFIRMAR.search(norm(nome)) or (len(partes) == 1 and b and norm(nome) == norm(b[0])):
            return {"nome": "Local a confirmar", "end": "", "bairro": b[0] if b else "Não informado", "cidade": cidade,
                    "zona": b[2] if b else "Outros", "lat": None, "lon": None, "fonte": "a confirmar"}
        achou, extra, porque = None, {}, ""
        for chave, F in self.fixos["locais"].items():
            if norm(nome) == chave or (norm(texto) + " ").startswith(chave + " "):
                achou, fonte = (F["lat"], F["lon"]), "conferido"
                extra = {k: F[k] for k in ("end",) if F.get(k)}
                b = self.idx.get((norm(F["bairro"]), cidade)) or b
                break
        if not achou and i_rua is not None:
            m = re.match(r"(.*?)(?:,\s*(.*))?$", partes[i_rua])
            n = re.match(r"\d+", m[2] or "")
            num = int(n[0]) if n and not re.search(r"\bkm\b", partes[i_rua], re.I) else None
            achou, fonte = self.rua(m[1], num, cidade, b), "endereco"
            if achou:
                outro = self.lugar([nome], b) if i_rua else None
                if outro:
                    d = self.km(achou, [0, 0, 0, *outro])
                    if d > .35:
                        porque = f"o endereço e o nome apontam para pontos a {d:.1f} km um do outro"
                elif num is None:
                    porque = "endereço sem número"
        if not achou:
            achou, fonte = self.lugar([p for i, p in enumerate(partes) if i == 0 or not self.idx.get((norm(p), cidade))][:3], b), "nome"
            porque = "achado só pelo nome"
        if not achou and b and re.match(r"(rua|avenida|boulevard|ladeira|travessa|beco) ", norm(nome)):
            achou, fonte = self.rua(nome, None, cidade, b), "nome"
        if achou and not b:  # sem bairro no texto: usa o mais próximo
            b = min((x for x in self.bairros if x[1] == cidade), key=lambda x: self.km(achou, x) - x[5])
        if not achou and b:
            achou, fonte, porque = (b[3], b[4]), "bairro", "só o bairro é conhecido"
        if not achou:
            c = self.idx.get(("centro", cidade)) if cidade != "Rio de Janeiro" else None
            achou, fonte = ((c[3], c[4]), "bairro") if c else (None, "nenhum")
            porque = "não encontrado"
        for chave, F in self.fixos["contatos"].items():  # Instagram e site dos lugares
            if (norm(texto) + " ").startswith(chave + " "):
                extra.update(F)
                break
        if porque:
            self.conferir.append(f"{texto}  [{porque}]")
        return {"nome": nome, "end": endereco, "bairro": b[0] if b else "Não informado" if cidade == "Rio de Janeiro" else cidade,
                "cidade": cidade, "zona": b[2] if b else "Outros" if cidade == "Rio de Janeiro" else self.zona_cidade(cidade),
                "lat": round(achou[0], 5) if achou else None, "lon": round(achou[1], 5) if achou else None, "fonte": fonte, **extra}

    def zona_cidade(self, c):
        return next((b[2] for b in self.bairros if b[1] == c), "Outros")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--arquivo")
    ap.add_argument("--tudo", action="store_true", help="mantém também as datas passadas")
    a = ap.parse_args()
    feed = json.load(open(a.arquivo, encoding="utf8")) if a.arquivo else baixar(FEED)
    brutos, ruins, posts = juntar(feed)
    if not posts or not brutos:
        raise SystemExit("Nenhum show reconhecido: o formato do blog pode ter mudado. Os dados antigos foram mantidos.")
    corte = dt.datetime.now(RIO).date().isoformat()  # o que já passou não entra
    geo, locais, ids, shows, vistos = Geo(), [], {}, [], set()
    for s in brutos:
        k = (norm(s["t"]), s["d"], s["h"], norm(s["l"]))
        if k in vistos or (s["d"] < corte and not a.tudo):
            continue
        vistos.add(k)
        L = geo.local(s["l"])
        # o mesmo lugar aparece escrito de formas diferentes de um mês para outro
        c = (norm(L["nome"]), L["bairro"], L["cidade"])
        if c not in ids:
            ids[c] = len(locais)
            locais.append(L)
        shows.append({**s, **preco(s["p"]), "l": ids[c]})
    shows.sort(key=lambda s: (s["d"], s["h"] or "99", norm(s["t"])))
    saida = {"fonte": posts[0][2], "blog_atualizado": posts[0][3], "mes": posts[0][0][:7], "recado": recado(posts[0][1]),
             "lido_em": dt.datetime.now(RIO).isoformat(timespec="minutes"), "locais": locais, "shows": shows}
    destino = DADOS / "shows.json"
    antes = json.loads(destino.read_text("utf8")) if destino.exists() else {"shows": [], "locais": []}
    chave = lambda D: {(s["t"], s["d"]) for s in D["shows"]}
    novos = chave(saida) - chave(antes)
    visto = {(s["t"], s["d"]): s.get("n") for s in antes["shows"]}
    for s in shows:  # "n" = dia em que o show entrou na agenda
        k = (s["t"], s["d"])
        n = visto.get(k) if k in visto else corte if visto else None
        if n:
            s["n"] = n
    dump = lambda x: json.dumps(x, ensure_ascii=False, separators=(",", ":"))
    corpo = lambda n: "[\n" + ",\n".join(map(dump, saida[n])) + "\n]"
    destino.write_text('{"fonte":%s,"blog_atualizado":%s,"lido_em":%s,"mes":%s,\n"recado":%s,\n"locais":%s,\n"shows":%s}\n' % (
        dump(saida["fonte"]), dump(saida["blog_atualizado"]), dump(saida["lido_em"]), dump(saida["mes"]), dump(saida["recado"]), corpo("locais"), corpo("shows")), "utf8")
    print(f"{len(shows)} shows em {len(locais)} locais ({len(novos)} novos desde a última leitura).")
    if geo.conferir:
        print("\nLOCAIS A CONFERIR (pesquise e registre em dados/locais-fixos.json):", *sorted(set(geo.conferir)), sep="\n  ")
    if ruins:
        print(f"{len(ruins)} blocos não reconhecidos:", *ruins, sep="\n  ")


if __name__ == "__main__":
    main()
