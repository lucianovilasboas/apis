# Coleta — awesome lists do GitHub (22/12/2026)

Objetivo: achar repositórios/projetos de referência a partir das listas `awesome-*` do GitHub,
e separá-los do catálogo de APIs (categoria própria, `origem=github`).

## Funil

| Etapa | Número |
|---|---|
| Listas `awesome-*` candidatas (6 buscas no `gh search repos`) | ~40 |
| Listas curadas e adicionadas | **20** |
| Repos citados dentro de 5 listas (self-hosted AI, LLM apps, LLMOps, HA, ESP32) | 1.064 |
| Repos com estrelas consultadas (GraphQL, 27 lotes) | 1.044 |
| Repos com ≥ 8.000 ★ | 299 |
| **Repos selecionados por aderência ao perfil** | **28** |
| Total na categoria `Projetos & Ferramentas` | **56** |

## Listas adicionadas (`data/descobertas/github-2026-12-22.jsonl`)

APIs: `TonnyL/Awesome_APIs`, `yosriady/awesome-api-devtools`, `arainho/awesome-api-security`,
`Kikobeats/awesome-api`, `stepci/awesome-api-clients`.
Dados: `awesomedata/awesome-public-datasets`, `gunnarmorling/awesome-opensource-data-engineering`.
Self-hosted: `awesome-selfhosted/awesome-selfhosted`, `…-data` (YAML legível por máquina),
`glincker/awesome-selfhosted-ai`.
IA: `Shubhamsaboo/awesome-llm-apps`, `Hannibal046/Awesome-LLM`, `xlite-dev/Awesome-LLM-Inference`,
`tensorchord/Awesome-LLMOps`, `punkpeye/awesome-mcp-servers` (99k★).
Hardware/casa: `frenck/awesome-home-assistant`, `legovaer/best-of-hassio`,
`thibmaek/awesome-raspberry-pi`, `s0lness/awesome-esp32`.
Brasil: `vinicius73/awesome-brasil`.

## Repos selecionados

Critério: aderência ao perfil (IA local, automação, homelab, documentos, IFMG), estrelas como
sinal de uso real, e nada que ele já usa diariamente sem necessidade (Hermes, OpenCode, Firecrawl).

- **IA local**: ollama, llama.cpp, open-webui, comfyui, vllm, unsloth, llamafactory, whisper, voicestudio
- **Agentes/RAG**: dify, langflow, langchain, browser-use, openhands, ragflow, deer-flow
- **Documentos**: mineru, paddleocr, docling
- **Scraping**: crawl4ai
- **Casa/IoT**: home-assistant/core, esphome, wled
- **Dev**: code-server, screenshot-to-code, codegraph, openclaw, codex

## Método

```bash
gh search repos "awesome api" --sort stars --limit 8 --json fullName,stargazersCount,description
gh api repos/<owner>/<repo>/readme -H 'Accept: application/vnd.github.raw'   # extrair links
gh api graphql -f query='{r0: repository(owner:"x",name:"y"){stargazersCount}}'  # 40 por chamada
python3 scripts/importar_descobertas.py leads.jsonl --fonte github
python3 scripts/sync_catalog.py --check --push
```

## Limites

- 1.044 repos têm estrelas medidas; 299 passaram de 8k. Só 28 entraram — o resto é fora de perfil
  (cripto, anime, ferramenta chinesa) ou redundante.
- `awesome-selfhosted-data` é YAML com ~1.000 apps: dá para minerar numa próxima rodada, filtrando
  por categoria (media, automation, IoT) em vez de varrer tudo.
- Estrelas não medem qualidade, só adoção. Nenhum desses entra em destaque de API — a categoria é
  separada e não participa do ranking.
