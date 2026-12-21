# Consulta de APIs antes de construir — plano e implementação

**Decidido em 21/12/2026** (Luciano): MCP + skill, saída só de recomendação (nome, auth, limite,
link, por quê), com até 3 perguntas de contexto.

## Problema

Antes de cada app novo a pergunta é "já existe API pronta para isso?". O catálogo tem 3.164 APIs
curadas, mas consultar isso exigia lembrar do repositório e escrever SQL.

## Solução

MCP como motor, skill como gatilho:

| Peça | Onde | Papel |
|---|---|---|
| `scripts/apisearch.py` | este repo | motor de busca (FTS5 em memória, sinônimos PT→EN, filtros de flag/confiança), CLI com `--json` |
| `mcp-apis` | `/mnt/DATA/Dev/mcps/apis/server.py` | 4 tools MCP: `sugerir_para_app`, `buscar_apis`, `detalhe_api`, `estatisticas_catalogo` |
| skill `sugerir-apis-app` | `~/.hermes/skills/software-development/` | quando perguntar, como recomendar, o que evitar |

O motor lê `db/apis.db` quando existe e cai para `data/apis.csv` (clone limpo funciona sem banco).

## Regras embutidas

- Primeira recomendação só com flag `VERIFICADA`/`NOVA`/`MUDOU`; `SEM_CHECK` vai rotulada;
  `MORTA`/`INSTAVEL`/`BLOQUEADA` nunca como opção principal.
- Busca por necessidade tem termos próprios (não a descrição inteira) + categoria preferida,
  senão a API errada ganha por coincidência de palavra.
- Teto por categoria e peso da curadoria manual evitam que o ranking vire spam.
- `--verificar` testa as top-5 ao vivo antes de responder.

## Testes de aceitação (executados)

| Cenário | Resultado |
|---|---|
| painel de chuva por município + alerta Telegram | Open-Meteo (livre) + ntfy (livre), ambos http 200 |
| credenciamento com QR + e-mail | Qrcode Monkey (livre) + Mailtrap (chave), ambos 200 |
| conferir preço de contratação pública + fornecedor | PNCP (livre) + CNPJ.ws (livre), ambos 200 |
| finanças com câmbio e cripto | ExchangeRate-API / Frankfurter (alternativa livre) |

## Snippet e coleção de teste (concluído em 21/12, depois da 1ª versão)

Depois que a API é escolhida, `snippet_api(slug, linguagem)` devolve a chamada pronta — não junto
da recomendação, para não poluir a decisão.

- `SNIPPETS` guarda a definição da chamada (método, URL, headers, corpo, modo json/text/bytes) e
  renderiza Python (`requests`) e curl da mesma fonte.
- 16 chamadas curadas, **executadas para validar**: 15 passaram. MusicBrainz falhou por sobrecarga
  do servidor (responde 200 com `{"error": "busy"}`) — a nota do snippet avisa para validar o corpo.
- APIs fora da lista recebem esqueleto genérico marcado como `tipo: generico`.
- `--bruno <dir>` grava um `.bru` (coleção Bruno) por API.

## Uso no dia a dia

No chat: "vou fazer um app de X" → a skill carrega e consulta.
Fora do Hermes: `python3 ~/repos/apis/scripts/apisearch.py sugerir "..." --verificar`.

## Limites conhecidos

- Catálogo não mede preço nem termos de uso: sempre conferir no site antes de produção.
- 1.485 APIs ainda `SEM_CHECK` (o verificador rotativo fecha isso em ~3 semanas).
- API local do homelab (`localhost`) nunca passa em health-check externo — fica `SEM_CHECK` por
  definição e não entra na fila do verificador.
