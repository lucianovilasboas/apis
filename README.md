# 🗂️ Catálogo de APIs — curadoria do Luciano

Repositório privado com a coleta contínua de APIs públicas gratuitas, organizada por categoria, com telemetria de saúde e histórico de mudanças.

**3359 APIs** catalogadas · **150** destaques curados · atualizado em 25/12/2026 21:22.


## Como está montado

```
apis/
├── README.md               este arquivo
├── catalog/                curadoria legível (1 arquivo por categoria + destaques)
├── data/apis.csv|jsonl     fonte canônica versionada (diffável)
├── data/historico.jsonl    o que mudou em cada API, quando
├── db/schema.sql           esquema SQLite
└── scripts/sync_catalog.py coleta → SQLite → exports → catálogo → git
```

O banco `db/apis.db` é gerado localmente (fora do Git, para não engordar o histórico): `python3 scripts/build_db.py` reconstrói a partir de `data/apis.csv`.


## Categorias

| Categoria | APIs | Destaques |
|---|---|---|
| [Desenvolvimento & DevOps](catalog/01-desenvolvimento-devops.md) | 481 | 18 |
| [Finanças & Cripto](catalog/02-financas-cripto.md) | 366 | 10 |
| [IA & LLM](catalog/03-ia-llm.md) | 213 | 12 |
| [Jogos & Cultura Pop](catalog/04-jogos-cultura-pop.md) | 211 | 18 |
| [Governo & Dados Públicos](catalog/05-governo-dados-publicos.md) | 169 | 12 |
| [Imagens, Vídeo & Design](catalog/06-imagens-video-design.md) | 153 | 9 |
| [Mapas & Geolocalização](catalog/07-mapas-geolocalizacao.md) | 152 | 16 |
| [Dados Abertos & Analytics](catalog/08-dados-abertos-analytics.md) | 146 | 5 |
| [Transporte & Logística](catalog/09-transporte-logistica.md) | 138 | 1 |
| [Projetos & Ferramentas](catalog/10-projetos-ferramentas.md) | 137 | 0 |
| [Documentos & Produtividade](catalog/11-documentos-produtividade.md) | 130 | 2 |
| [Ciência & Educação](catalog/12-ciencia-educacao.md) | 127 | 10 |
| [Compras & Produtos](catalog/13-compras-produtos.md) | 127 | 7 |
| [Segurança & Rede](catalog/14-seguranca-rede.md) | 120 | 7 |
| [Clima & Meio Ambiente](catalog/15-clima-meio-ambiente.md) | 103 | 6 |
| [Esportes & Fitness](catalog/16-esportes-fitness.md) | 94 | 4 |
| [Comunicação & Mensageria](catalog/17-comunicacao-mensageria.md) | 83 | 4 |
| [Social & Comunidades](catalog/18-social-comunidades.md) | 67 | 0 |
| [Saúde & Bem-estar](catalog/19-saude-bem-estar.md) | 63 | 2 |
| [Negócios & Comércio](catalog/20-negocios-comercio.md) | 62 | 0 |
| [Utilidades & Ferramentas](catalog/21-utilidades-ferramentas.md) | 62 | 1 |
| [Música & Áudio](catalog/22-musica-audio.md) | 52 | 5 |
| [Trabalho & Carreira](catalog/23-trabalho-carreira.md) | 44 | 1 |
| [Notícias & Mídia](catalog/24-noticias-midia.md) | 35 | 0 |
| [Outros](catalog/25-outros.md) | 24 | 0 |

## Flags (estado de cada API)

| Flag | Significado | APIs |
|---|---|---|
| `VERIFICADA` | respondeu 2xx/3xx no último health-check ao vivo | 2122 |
| `BLOQUEADA` | existe e responde, mas exige token ou bloqueia acesso automatizado (401/403) | 73 |
| `LIMITADA` | respondeu 429 — limite de requisições atingido | 9 |
| `URL_BASE` | a URL listada é a base/docs, não o endpoint de dados (404/405) | 36 |
| `NOVA` | apareceu nas listas há menos de 14 dias | 253 |
| `MUDOU` | descrição/URL/telemetria mudou nos últimos 14 dias (ver tabela historico) | 88 |
| `INSTAVEL` | health entre 40 e 69 ou confiabilidade abaixo de 60 | 48 |
| `MORTA` | health abaixo de 40, confiabilidade abaixo de 30 ou 5+ quedas registradas | 17 |
| `SEM_CHECK` | sem health-check ao vivo e sem telemetria confiável | 713 |
| `SUMIDA` | desapareceu das listas de origem na última varredura | 0 |

## Verificação ao vivo

1908 de 3359 APIs (57%) responderam ao último health-check · 2710 já testadas · 2144 checagens registradas na tabela `checagens`.

O verificador é rotativo: a cada rodada testa ~1/3 do backlog que está sem verificação (máx. 600 URLs, 20 em paralelo, timeout 5 s), sempre as mais antigas primeiro. Hosts locais (`localhost`, faixas privadas, `.local`) ficam fora — não faz sentido testar de fora. 3 falhas seguidas sem resposta → flag `MORTA`.


## Curadoria

- **56 APIs com curadoria manual** (`prioridade` > 0): notas escritas à mão e uso sugerido no contexto do Luciano. Estão sempre no topo de `catalog/00-destaques.md`.
- **Destaques automáticos** exigem `confianca >= 4` (uso real medido por popularidade, curadoria da fonte ou health-check ao vivo) e popularidade >= 10 — é o filtro que barra as APIs de spam geradas em massa que entraram nas listas abertas.
- **Teto de 18 destaques por categoria**, para a curadoria não virar só IA ou só finanças.
- Variação de telemetria abaixo de 5 pontos (health/reliability) não conta como mudança.
- Para incluir uma API que as fontes não cobrem: edite `MANUAL_SEED` em `scripts/sync_catalog.py` e rode o sync.
- A categoria **Projetos & Ferramentas** fica separada: são links de projeto/ferramenta achados em conversas e vídeos (`origem=whatsapp`), fora do ranking de APIs. Relatório da coleta: [docs/coleta-whatsapp-2026-12-22.md](docs/coleta-whatsapp-2026-12-22.md).

## Auth

| Tipo | APIs |
|---|---|
| livre | 1308 |
| chave | 1173 |
| desconhecida | 730 |
| oauth | 146 |
| user-agent | 2 |

## Como funciona a atualização semanal

O cron **"Varredura APIs semanal"** (seg 07:15) roda `api_watch.py`, que baixa as listas (`public-apis`, `freepublicapis`), detecta APIs novas por domínio e grava o log de novidades. Em seguida `scripts/sync_catalog.py --push`:

1. lê os CSVs e o log de novidades **sem re-buscar nada na web**;
2. faz *upsert* no SQLite, comparando com a versão anterior e registrando cada mudança em `historico`;
3. recalcula flags e destaques;
4. roda o verificador rotativo (`--verify-batch`: ~1/3 do backlog sem health-check);
5. regenera `data/*.csv|jsonl` e `catalog/*.md`;
6. commita e dá push neste repositório.


### Comandos

```bash
python3 scripts/sync_catalog.py            # atualiza tudo (sem commit)
python3 scripts/sync_catalog.py --push     # atualiza + commit + push
python3 scripts/sync_catalog.py --verify-batch --push   # + verificador rotativo
python3 scripts/sync_catalog.py --check      # recheca só as APIs curadas
python3 scripts/build_db.py                # reconstrói db/apis.db a partir de data/
python3 -c "import sqlite3;c=sqlite3.connect('db/apis.db');print(c.execute('SELECT categoria,COUNT(*) FROM apis GROUP BY 1 ORDER BY 2 DESC').fetchall())"
```

## Consultar antes de construir

Não construa o que já existe pronto: `scripts/apisearch.py` busca no catálogo por descrição em português, e o MCP `mcp-apis` expõe o mesmo motor como ferramenta (`sugerir_para_app`, `buscar_apis`, `detalhe_api`, `estatisticas_catalogo`). A skill `sugerir-apis-app` dispara essa consulta quando um app novo é planejado.

```bash
python3 scripts/apisearch.py sugerir "painel de chuva com alerta no telegram" --verificar
python3 scripts/apisearch.py buscar "gerar qr code" --sem-chave
python3 scripts/apisearch.py detalhe brasilapi.com.br
python3 scripts/apisearch.py stats
python3 scripts/apisearch.py snippet brasilapi.com.br            # chamada pronta
python3 scripts/apisearch.py snippet pncp.gov.br --bruno ~/bruno # coleção de teste
```

Regra: só entra como primeira recomendação o que está `VERIFICADA`/`NOVA`/`MUDOU`; `--verificar` testa as top-5 na hora.


## Últimas varreduras

| Quando | Total na fonte | No banco | Novas | Alterações |
|---|---|---|---|---|
| 2026-12-25 21:22 | 3204 | 3359 | 40 | 163 |
| 2026-12-22 16:57 | 3146 | 3301 | 40 | 0 |
| 2026-12-22 16:55 | 3146 | 3220 | 40 | 0 |
| 2026-12-22 16:54 | 3146 | 3220 | 40 | 0 |
| 2026-12-22 16:52 | 3146 | 3192 | 40 | 0 |
| 2026-12-22 16:45 | 3146 | 3172 | 40 | 0 |

## Descobertas externas (WhatsApp, vídeos, artigos)

API que aparece em conversa/vídeo mas não está nas listas entra por aqui, com a origem e a evidência preservadas:

```bash
python3 scripts/extrair_links_whatsapp.py chat.txt -o links.jsonl   # passo 1
# passo 2: ler legenda/vídeo e montar leads.jsonl (nome, url, evidencia)
python3 scripts/importar_descobertas.py leads.jsonl --fonte whatsapp
python3 scripts/sync_catalog.py --check --push
```
Cada lead fica em `data/descobertas/<fonte>-<data>.jsonl` (rastreável) e entra no catálogo com `origem=whatsapp` e `primeira_vez` na data da coleta; o verificador rotativo testa depois como qualquer outra.


## Fontes

- [public-apis](https://github.com/public-apis/public-apis) — ~1.647 APIs com categoria e auth
- [freepublicapis.com](https://freepublicapis.com) — 645 APIs com health/latência/confiabilidade
- [apipheny.io](https://apipheny.io/free-api/) — lista curada "top 15 por categoria"

Cada linha traz `origem` e `categoria_origem` para rastrear de onde veio.

