# Coleta — awesome-selfhosted-data (22/12/2026)

Mineração do dataset legível por máquina do `awesome-selfhosted` (~1.369 apps), filtrando pelo
perfil do Luciano em vez de varrer tudo.

## Funil

| Etapa | Número |
|---|---|
| Apps no dataset (`software/*.yml`) | 1.369 |
| Com tag de interesse + ≥1.500 ★ + atualizado em 2026 + fora do catálogo | 210 |
| **Selecionados (top 5 por tag)** | **81** |
| Responderam HTTP 200 na coleta | 81 |

## Tags usadas como filtro (18)

Automation · Internet of Things (IoT) · Analytics · Personal Dashboards · Media Management ·
Media Streaming (vídeo) · Generative AI (GenAI) · Search Engines · Document Management ·
Note-taking & Editors · Feed Readers · File Transfer & Synchronization ·
Software Development - API Management · Money, Budgeting & Management ·
Archiving and Digital Preservation · Learning and Courses · Database Management · Remote Access

## Destaques do que entrou

- **Automação**: n8n (215k★), Huginn, Apache Airflow, Kestra, changedetection.io
- **Documentos/arquivo**: Stirling-PDF (99k), Paperless-ngx (49k), DocuSeal, Documenso, ArchiveBox
- **IA local**: AnythingLLM, LocalAI, LibreChat, LobeHub, Opik (avaliação de LLM)
- **Busca**: MeiliSearch, Typesense, SearXNG, ElasticSearch, OpenSearch
- **Dados/dashboard**: Superset, Metabase, PostHog, Umami, NocoDB, Directus, Hasura
- **Casa/IoT**: Tasmota, Node-RED, ThingsBoard, EMQX (MQTT), Syncthing
- **Finanças pessoais**: Actual, Firefly III, Sure
- **Mídia**: Sonarr, Radarr, MeTube, Seerr, PeerTube, SRS
- **Notas/estudo**: Memos, Joplin, TriliumNext, Overleaf, Docs

## Método

```bash
curl -sL https://codeload.github.com/awesome-selfhosted/awesome-selfhosted-data/tar.gz/refs/heads/master | tar xz
# parse dos software/*.yml (PyYAML) → filtro por tag/estrelas/data → verificação HTTP → leads.jsonl
python3 scripts/importar_descobertas.py leads.jsonl --fonte awesome-selfhosted
python3 scripts/sync_catalog.py --check --push
```

## Limites

- Estrelas e `updated_at` vêm do próprio dataset (última coleta deles, 2026-12); não medi de novo.
- Cortei apps sem `source_code_url` (só site) e os arquivados.
- 129 dos 210 candidatos ficaram de fora pelo teto de 5 por tag — dá para soltar o teto numa próxima
  rodada se quiser mais.
- Como no resto da categoria, nada disso entra no ranking de API nem na sugestão automática.
