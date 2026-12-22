# Coleta — links do WhatsApp (22/12/2026)

Fonte: exportação do chat `+55 31 8466-4636` (`chat.txt`, 676 mensagens).
Objetivo: achar projetos/APIs que circulam nas conversas e trazê-los para o catálogo,
sem misturar com as APIs das listas públicas.

## O que foi extraído

| Etapa | Número |
|---|---|
| Links nas mensagens (com repetição) | 267 |
| Conteúdos únicos (dedupe por post/vídeo) | 265 |
| Instagram (reels/posts) | 234 |
| YouTube | 7 |
| Outros (IFMG, share.google, serviços próprios) | 24 |
| Legendas do Instagram lidas | **205 de 234** |
| Legendas com link no texto | 4 |
| Leads importados | **8** |

## Como foi feito

1. `scripts/extrair_links_whatsapp.py` — parse do `chat.txt`, dedupe por shortcode/vídeo, classificação por tipo.
2. Legendas do Instagram pelo endpoint interno `api/v1/media/<id>/info/` (id calculado do shortcode), usando a sessão logada do Chrome.
   **Limite encontrado:** consulta de perfil (`users/web_profile_info`, `users/<pk>/info`) responde 404/429 — o Instagram bloqueia depois de ~230 chamadas, então bios não foram coletadas.
3. YouTube: `yt-dlp` falhou (formato indisponível em 6 de 7); descrições obtidas pela página web.
4. `scripts/importar_descobertas.py` — valida, recusa rede social/vídeo/encurtador e duplicata, grava em `data/descobertas/`.
5. `scripts/sync_catalog.py` — incorpora ao SQLite com `origem=whatsapp`, `primeira_vez=22/12/2026`, categoria própria.

## O que entrou (categoria `Projetos & Ferramentas`)

| Projeto | Link | Evidência |
|---|---|---|
| Maestri | themaestri.app | vídeo `_4l8fvbmzlU` |
| Craft Anything (Dev Aprender) | one.devaprender.com | vídeo `4Ae8oiEAFGk` |
| WLED | install.wled.me | vídeo `GUFXBM6P5wA` |
| ESP Mosaico | mosaico.ai | @espressif_systems_official |
| VoxCPM (TTS) | github.com/OpenBMB/VoxCPM | @felipe.sf.insider |
| MarkItDown (Microsoft) | github.com/microsoft/markitdown | @algorithmswithpeterbackup |
| UFMG — IA responsável | ufmg.br/ia | @ufmg |
| UseSTL | usestl.com | @usestl.3d |

Todos responderam HTTP 200 na coleta (`http_coleta` no JSONL).

## O que ficou de fora e por quê

- **Links de curso/afiliado** (`guilhermelaz.com.br/curso`, `hostg.xyz`, `horadecodar`) — não são projeto.
- **Loja** (`slim3d.com.br`) — comércio, não projeto.
- **Créditos de trilha** (`soundcloud.com`) e **licenças** (`creativecommons.org`).
- **`share.google`** — 3 links mortos, 2 redirecionaram para páginas 404.
- **~200 contas do Instagram** sem link na legenda: o projeto aparece só pelo nome (ex.: "REMOTION", "@pycodebr"). Resolver exigiria buscar cada um — fica para uma próxima rodada, se valer.

## Próximas rodadas

- Reexecutar com uma exportação nova: `extrair_links_whatsapp.py` → revisar → `importar_descobertas.py` (dedupe automático contra o que já existe).
- Quando o Instagram liberar o limite, coletar bios (`external_url` + `bio_links`) para pegar o link do projeto de cada conta.
