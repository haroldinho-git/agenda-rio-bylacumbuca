# Agenda de shows no Rio

Calendário, mapa e filtros sobre a agenda do blog [La Cumbuca](http://www.lacumbuca.com/).

- `index.html`: o app. Lê `dados/shows.json` e `dados/mapa.json`. Para testar: `python3 -m http.server` e abra `http://localhost:8000`.
- `atualizar.py`: relê o blog e regrava `dados/shows.json`. Só precisa de Python 3.
- `.github/workflows/atualizar.yml`: três vezes por dia, relê o blog, grava os dados e publica o site no GitHub Pages (Settings > Pages > Source: GitHub Actions).

## Regras da agenda
- Só entram shows de hoje em diante, no horário do Rio. A página repete esse corte ao abrir.
- O post do mês mais novo manda; o anterior só cobre os dias que vêm antes dele.
- Shows que não estavam na leitura anterior ganham o selo "Novo" por três dias.
- "Local a confirmar" fica na lista, sem ponto no mapa, até o blog divulgar o lugar.

## Conferência dos locais
Ordem de busca: `locais-fixos.json` (conferidos à mão), endereço com número, nome do lugar, centro do bairro.
O atualizador lista em "LOCAIS A CONFERIR" tudo que tem dúvida. Pesquise e registre em `dados/locais-fixos.json`,
com a chave em minúsculas, sem acento nem pontuação:

    "locais":   {"nome do lugar": {"lat": -22.9, "lon": -43.1, "bairro": "Lapa", "end": "Rua X, 10"}}
    "contatos": {"nome do lugar": {"insta": "perfil", "site": "https://..."}}

Em `locais`, `end` é opcional. Os `contatos` viram links na lista e no balão do mapa.

## Base cartográfica
`ferramentas/base.py` e `ferramentas/lugares.py` geram os demais arquivos de `dados/` a partir de extratos da Overture Maps
(OpenStreetMap e outras fontes). Não precisam rodar de novo no dia a dia.

## Hospedagem própria (Apache, ex.: DreamHost)
Copie `index.html`, `atualizar.py`, `.htaccess`, `leaflet/` e `dados/` para uma pasta do site e agende
`/usr/bin/python3 /home/USUARIO/PASTA_DO_SITE/agendalacumbuca/atualizar.py` no cron. Não depende do GitHub.

## Mensagem do mês

O texto que abre o post mais recente da agenda (tudo o que vem antes do primeiro show) vai para `recado` em `dados/shows.json` e aparece no topo da página como “O que rola em …”. Se o post não tiver abertura, o bloco some. Redes, avisos e “Quem somos” são fixos e ficam em `index.html`.
