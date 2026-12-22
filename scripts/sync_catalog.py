#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
sync_catalog.py — sincroniza o catálogo de APIs (coletado pelo api_watch.py do cron)
para dentro deste repositório: SQLite + CSV/JSONL + catálogo markdown.

Uso:
    python3 scripts/sync_catalog.py                # atualiza tudo, não commita
    python3 scripts/sync_catalog.py --push         # atualiza + commit + push
    python3 scripts/sync_catalog.py --src DIR      # outra pasta de origem

Fontes lidas (somente leitura, nunca re-busca na web):
    <src>/unificado.csv                 lista unificada atual (~3k APIs)
    <src>/freepublicapis_645.csv        telemetria (health, reliability, latência, dead_count)
    <src>/public_apis_1647.csv          metadados (https, cors)
    <src>/raw/apipheny_parsed.json      seleção curada do apipheny
    <src>/verify_results.txt            health-check ao vivo feito manualmente
    <src>/state/novidades_log.jsonl     histórico de novidades por varredura
    <src>/state/known.json              resumo da última varredura
"""
import argparse
import csv
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
import unicodedata
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(ROOT, 'db', 'apis.db')
SCHEMA = os.path.join(ROOT, 'db', 'schema.sql')
DATA = os.path.join(ROOT, 'data')
DESCOBERTAS = os.path.join(DATA, 'descobertas')
CATALOG = os.path.join(ROOT, 'catalog')
DEFAULT_SRC = '/mnt/DATA/Dev/api_catalog'
BASELINE_DATE = '2026-08-11'   # data da coleta original (CATALOGO_APIS.md)
TOP_N = 150                    # quantos destaques curados
CAT_CAP = 18                   # teto de destaques automáticos por categoria

# ---------------------------------------------------------------- taxonomia
# categoria de origem (public-apis, em inglês) -> categoria do catálogo (PT-BR)
CAT_MAP = {
    'Development': 'Desenvolvimento & DevOps',
    'Programming': 'Desenvolvimento & DevOps',
    'Continuous Integration': 'Desenvolvimento & DevOps',
    'Open Source Projects': 'Desenvolvimento & DevOps',
    'Test Data': 'Desenvolvimento & DevOps',
    'Data Validation': 'Desenvolvimento & DevOps',
    'Machine Learning': 'IA & LLM',
    'MCP Servers': 'IA & LLM',
    'Text Analysis': 'IA & LLM',
    'Government': 'Governo & Dados Públicos',
    'Patent': 'Governo & Dados Públicos',
    'Open Data': 'Dados Abertos & Analytics',
    'Finance': 'Finanças & Cripto',
    'Cryptocurrency': 'Finanças & Cripto',
    'Blockchain': 'Finanças & Cripto',
    'Currency Exchange': 'Finanças & Cripto',
    'Geocoding': 'Mapas & Geolocalização',
    'Transportation': 'Transporte & Logística',
    'Vehicle': 'Transporte & Logística',
    'Weather': 'Clima & Meio Ambiente',
    'Environment': 'Clima & Meio Ambiente',
    'Security': 'Segurança & Rede',
    'Anti-Malware': 'Segurança & Rede',
    'Authentication & Authorization': 'Segurança & Rede',
    'Tracking': 'Segurança & Rede',
    'Email': 'Comunicação & Mensageria',
    'Phone': 'Comunicação & Mensageria',
    'Social': 'Social & Comunidades',
    'Sports & Fitness': 'Esportes & Fitness',
    'Games & Comics': 'Jogos & Cultura Pop',
    'Anime': 'Jogos & Cultura Pop',
    'Entertainment': 'Jogos & Cultura Pop',
    'Personality': 'Jogos & Cultura Pop',
    'Science & Math': 'Ciência & Educação',
    'Books': 'Ciência & Educação',
    'Dictionaries': 'Ciência & Educação',
    'Video': 'Imagens, Vídeo & Design',
    'Photography': 'Imagens, Vídeo & Design',
    'Art & Design': 'Imagens, Vídeo & Design',
    'Music': 'Música & Áudio',
    'Health': 'Saúde & Bem-estar',
    'Shopping': 'Compras & Produtos',
    'Food & Drink': 'Compras & Produtos',
    'Business': 'Negócios & Comércio',
    'Jobs': 'Trabalho & Carreira',
    'News': 'Notícias & Mídia',
    'Documents & Productivity': 'Documentos & Produtividade',
    'Calendar': 'Documentos & Produtividade',
    'Events': 'Documentos & Produtividade',
    'Cloud Storage & File Sharing': 'Utilidades & Ferramentas',
    'URL Shorteners': 'Utilidades & Ferramentas',
    'Animals': 'Utilidades & Ferramentas',
}

# correções de nome onde a fonte usa rótulo genérico
NOME_OVERRIDE = {
    'brasilapi.com.br': 'BrasilAPI',
    'servicodados.ibge.gov.br': 'IBGE — localidades e SIDRA',
    'v2.jokeapi.dev': 'JokeAPI',
    'docs.awesomeapi.com.br': 'AwesomeAPI — câmbio',
    'api.crossref.org': 'Crossref',
    'open-meteo.com': 'Open-Meteo',
    'api.open-meteo.com': 'Open-Meteo (API)',
    'viacep.com.br': 'ViaCEP',
    'ip-api.com': 'ip-api',
    'api.github.com': 'GitHub REST API',
    'api.stackexchange.com': 'StackExchange API',
    'info.arxiv.org': 'arXiv',
    'openlibrary.org': 'Open Library',
    'huggingface.co': 'Hugging Face',
    'openrouter.ai': 'OpenRouter',
    'coingecko.com': 'CoinGecko',
    'themoviedb.org': 'TMDb',
    'rawg.io': 'RAWG',
    'jikan.moe': 'Jikan (MyAnimeList)',
    'pokeapi.co': 'PokéAPI',
    'nobelprize.org': 'Nobel Prize Open Data',
}

# correções de categoria onde a fonte classifica mal
CAT_OVERRIDE = {
    'servicodados.ibge.gov.br': 'Dados Abertos & Analytics',
    'core.telegram.org': 'Comunicação & Mensageria',
    'openlibrary.org': 'Ciência & Educação',
    'api.crossref.org': 'Ciência & Educação',
    'info.arxiv.org': 'Ciência & Educação',
    'ip-api.com': 'Segurança & Rede',
    'ipinfo.io': 'Segurança & Rede',
    'ipify.org': 'Segurança & Rede',
    'httpbin.org': 'Desenvolvimento & DevOps',
    'jsonplaceholder.typicode.com': 'Desenvolvimento & DevOps',
    'shields.io': 'Desenvolvimento & DevOps',
}

# fallback por palavra-chave (para as ~577 entradas do freepublicapis, sem categoria)
CAT_KEYWORDS = [
    ('Finanças & Cripto', r'\b(crypto|bitcoin|blockchain|currency|exchange rate|stock|forex|'
                          r'finance|financ|invoice|payment|tax|bank|selic|fi pe|fipe|invest|'
                          r'market price|token price|defi|ethereum|nft)\b'),
    ('IA & LLM', r'\b(llm|gpt|ai |\bai\b|artificial intelligence|machine learning|embedding|'
                 r'inference|agent|neural|vision model|whisper|transcri|prompt|rag|vector)\b'),
    ('Clima & Meio Ambiente', r'\b(weather|climate|forecast|air quality|temperature|rain|'
                              r'environment|carbon|solar|wind|earthquake|pollen|uv index|sea)\b'),
    ('Mapas & Geolocalização', r'\b(geo|map|ip address|ip geolocation|latitude|longitude|'
                               r'postcode|zip|address|country|city|route|distance|timezone)\b'),
    ('Segurança & Rede', r'\b(security|cve|vulnerab|malware|threat|dns|ip reputation|'
                          r'ssl|certificate|breach|spam|phishing|hash|whois)\b'),
    ('Governo & Dados Públicos', r'\b(government|gov\.|federal|congress|legislation|law|'
                                  r'public record|open data portal|ministry|municipal)\b'),
    ('Transporte & Logística', r'\b(flight|airport|train|bus|transit|shipping|freight|'
                                r'logistic|port congestion|vehicle|vin|license plate|traffic)\b'),
    ('Compras & Produtos', r'\b(product|price|shopping|e-?commerce|retail|price track|'
                           r'deal|coupon|barcode|upc|ean|inventory)\b'),
    ('Música & Áudio', r'\b(music|song|artist|album|audio|podcast|spotify|lyrics|bpm)\b'),
    ('Imagens, Vídeo & Design', r'\b(image|photo|video|picture|thumbnail|avatar|'
                                r'screenshot|design|font|color|palette|svg)\b'),
    ('Notícias & Mídia', r'\b(news|article|headline|rss|journalis|media|magazine)\b'),
    ('Comunicação & Mensageria', r'\b(sms|whatsapp|telegram|email|mail|message|'
                                 r'push notification|chat|voice|call)\b'),
    ('Saúde & Bem-estar', r'\b(health|medical|disease|drug|hospital|nutrition|calorie|'
                           r'fitness|workout|sleep|mental)\b'),
    ('Ciência & Educação', r'\b(science|research|paper|citation|doi|arxiv|university|'
                            r'school|education|course|book|dictionary|wikipedia|math)\b'),
    ('Esportes & Fitness', r'\b(football|soccer|nba|sport|team|league|match|'
                            r'standings|score|olympic|f1 )\b'),
    ('Jogos & Cultura Pop', r'\b(game|gaming|pokemon|anime|manga|joke|trivia|quote|'
                            r'meme|comic|fun)\b'),
    ('Documentos & Produtividade', r'\b(pdf|document|ocr|calendar|event|note|task|'
                                   r'spreadsheet|excel|conversion|translate)\b'),
    ('Dados Abertos & Analytics', r'\b(population|census|dataset|open ?data|statistic|'
                                  r'indicator|registry|public records|demograph)\b'),
    ('Desenvolvimento & DevOps', r'\b(api|sdk|code|github|gitlab|docker|kubernetes|'
                                 r'deploy|ci/cd|testing|mock|developer|webhook|status page)\b'),
]

# relevância para o perfil do Luciano: (rótulo, regex, peso)
PROFILE = [
    ('Brasil', r'\b(brazil|brasil|cnpj|cpf|cep|ibge|selic|ipca|fipe|b3|inmet|'
               r'receita federal|bacen|banco central|gov\.br|tse|suap|inep)\b', 5),
    ('IA local', r'\b(llm|gpt|ollama|embedding|inference|whisper|agent|mcp|rag|'
                 r'transformers|hugging ?face|diffusion|vision)\b', 4),
    ('Home Assistant', r'\b(home assistant|homeassistant|mqtt|zigbee|iot|smart home|'
                       r'sensor|energy|solar|tuya|esphome)\b', 4),
    ('Finanças pessoais', r'\b(currency|exchange rate|crypto|bitcoin|stock|inflation|'
                          r'invest|market data|fipe|price)\b', 3),
    ('Hardware & ofertas', r'\b(product|price track|hardware|component|electronics|'
                           r'gpu|cpu|aliexpress|amazon|mercado livre)\b', 3),
    ('IFMG / educação', r'\b(education|school|university|academic|citation|doi|'
                        r'library|course|student)\b', 2),
    ('Automação & alerta', r'\b(notification|webhook|telegram|sms|email|push|'
                            r'uptime|monitor|status)\b', 2),
    ('Infra & rede', r'\b(dns|ip |ip geolocation|uptime|docker|server|cloud|'
                     r'hosting|ssl|latency)\b', 2),
    ('Dados abertos', r'\b(open data|dataset|statistic|census|government data)\b', 2),
    ('Documentos & PDF', r'\b(pdf|ocr|document|conversion|markdown)\b', 1),
]

FLAGS_DOC = [
    ('VERIFICADA', 'respondeu 2xx/3xx no último health-check ao vivo'),
    ('BLOQUEADA', 'existe e responde, mas exige token ou bloqueia acesso automatizado (401/403)'),
    ('LIMITADA', 'respondeu 429 — limite de requisições atingido'),
    ('URL_BASE', 'a URL listada é a base/docs, não o endpoint de dados (404/405)'),
    ('NOVA', 'apareceu nas listas há menos de 14 dias'),
    ('MUDOU', 'descrição/URL/telemetria mudou nos últimos 14 dias (ver tabela historico)'),
    ('INSTAVEL', 'health entre 40 e 69 ou confiabilidade abaixo de 60'),
    ('MORTA', 'health abaixo de 40, confiabilidade abaixo de 30 ou 5+ quedas registradas'),
    ('SEM_CHECK', 'sem health-check ao vivo e sem telemetria confiável'),
]

# ---------------------------------------------------------------- curadoria manual
# APIs que as listas de origem NÃO cobrem (ou cobrem mal) e que importam para o perfil.
# Entram sempre, com categoria, auth e uso sugerido escritos à mão.
MANUAL_SEED = [
    dict(slug='pncp.gov.br', nome='PNCP — Portal Nacional de Contratações Públicas',
         categoria='Governo & Dados Públicos', auth_tipo='livre',
         url='https://pncp.gov.br/api/consulta/v1/contratacoes/publicacao'
             '?dataInicial=20261201&dataFinal=20261207&codigoModalidadeContratacao=6&pagina=1',
         descricao='Consulta pública de contratações, atas e contratos de todos os entes federativos '
                   '(Lei 14.133/2021). Endpoint /api/consulta/v1, paginação por data.',
         notas='Base oficial para pesquisar preços e fornecedores antes de abrir processo de compra no campus.'),
    dict(slug='api.portaldatransparencia.gov.br', nome='Portal da Transparência (CGU)',
         categoria='Governo & Dados Públicos', auth_tipo='chave',
         url='https://api.portaldatransparencia.gov.br',
         descricao='Despesas, cartões corporativos, servidores, sanções (CEIS/CNEP) e convênios da União.',
         notas='Checar sanções de fornecedor (CEIS/CNEP) em licitação e conferir repasses para o campus.'),
    dict(slug='olinda.bcb.gov.br', nome='Banco Central — Olinda/PTAX',
         categoria='Finanças & Cripto', auth_tipo='livre',
         url='https://olinda.bcb.gov.br/olinda/servico/PTAX/versao/v1/odata',
         descricao='Séries do BC em OData: câmbio PTAX, Selic, IPCA, expectativas Focus, inadimplência.',
         notas='Corrigir valores de contrato por índice oficial e alimentar relatórios com Selic/IPCA.'),
    dict(slug='legis.senado.leg.br', nome='Senado Federal — Dados Abertos',
         categoria='Governo & Dados Públicos', auth_tipo='livre',
         url='https://legis.senado.leg.br/dadosabertos',
         descricao='Proposições, votações, parlamentares, matérias e comissões em XML/JSON.',
         notas='Acompanhar tramitação de projeto que afeta a rede federal antes de se posicionar.'),
    dict(slug='dadosabertos.camara.leg.br', nome='Câmara dos Deputados — Dados Abertos',
         categoria='Governo & Dados Públicos', auth_tipo='livre',
         url='https://dadosabertos.camara.leg.br/api/v2/deputados?itens=1',
         descricao='Deputados, partidos, proposições, votações e despesas da cota parlamentar.',
         notas='Monitorar emendas e proposições que citam o IFMG ou a região.'),
    dict(slug='dados.gov.br', nome='dados.gov.br — CKAN',
         categoria='Dados Abertos & Analytics', auth_tipo='chave',
         url='https://dados.gov.br/api/3/action/package_search',
         descricao='Catálogo nacional de dados abertos (CKAN): busca de datasets por órgão e tema.',
         notas='Descobrir bases para pesquisa institucional e para relatórios do campus.'),
    dict(slug='fipe.parallelum.com.br', nome='FIPE (parallelum)',
         categoria='Finanças & Cripto', auth_tipo='livre',
         url='https://fipe.parallelum.com.br/api/v2/cars/brands',
         descricao='Tabela FIPE por marca/modelo/ano, com histórico de preços de veículos.',
         notas='Avaliar veículo da frota ou ressarcimento de transporte com referência oficial.'),
    dict(slug='portal.inmet.gov.br', nome='INMET — dados meteorológicos',
         categoria='Clima & Meio Ambiente', auth_tipo='chave',
         url='https://portal.inmet.gov.br',
         descricao='Observações de estações automáticas e previsão por município (requer cadastro/token).',
         notas='Alerta de chuva forte para Ponte Nova integrado ao Home Assistant.'),
    dict(slug='dadosabertos.tse.jus.br', nome='TSE — Dados Abertos',
         categoria='Dados Abertos & Analytics', auth_tipo='livre',
         url='https://dadosabertos.tse.jus.br',
         descricao='Resultados eleitorais por município/zona, candidatos, bens e prestação de contas.',
         notas='Cruzar votação de Ponte Nova com indicadores do campus em análise política local.'),
    dict(slug='brasil.io', nome='Brasil.IO',
         categoria='Dados Abertos & Analytics', auth_tipo='chave',
         url='https://brasil.io/api',
         descricao='Datasets tratados: empresas (CNPJ), sócios, sanções, gastos e violência.',
         notas='Enriquecer análise de fornecedores e rede de empresas do entorno.'),
    dict(slug='publica.cnpj.ws', nome='CNPJ.ws',
         categoria='Governo & Dados Públicos', auth_tipo='livre',
         url='https://publica.cnpj.ws/cnpj/19131243000197',
         descricao='Consulta de CNPJ com sócios, CNAE e situação cadastral, plano gratuito.',
         notas='Validar fornecedor no cadastro de contrato sem depender do site da Receita.'),
    dict(slug='nominatim.openstreetmap.org', nome='Nominatim (OpenStreetMap)',
         categoria='Mapas & Geolocalização', auth_tipo='livre',
         url='https://nominatim.openstreetmap.org',
         descricao='Geocodificação e geocodificação reversa mundial, 1 req/s, sem chave.',
         notas='Mapa dos alunos por município de origem; geocodificar endereços de eventos.'),
    dict(slug='router.project-osrm.org', nome='OSRM — rotas OSM',
         categoria='Mapas & Geolocalização', auth_tipo='livre',
         url='https://router.project-osrm.org/route/v1/driving/-43.35,-20.65;-43.30,-20.70?overview=false',
         descricao='Rotas, distâncias e tempos de viagem sobre a malha OSM (perfil carro/bike/pé).',
         notas='Calcular diárias e roteiro de viagem a serviço com distância oficial.'),
    dict(slug='overpass-api.de', nome='Overpass API',
         categoria='Mapas & Geolocalização', auth_tipo='livre',
         url='https://overpass-api.de/api/status',
         descricao='Consulta SQL-like sobre dados OSM: POIs, escolas, hospitais, comércio por raio.',
         notas='Levantar comércio e serviços no entorno do campus para extensão e parcerias.'),
    dict(slug='ntfy.sh', nome='ntfy — push notification',
         categoria='Comunicação & Mensageria', auth_tipo='livre',
         url='https://ntfy.sh',
         descricao='Notificação push por HTTP POST em tópico; app Android/iOS, self-host possível.',
         notas='Segundo canal de alerta (além do Telegram) para crons críticos, com retry próprio.'),
    dict(slug='localhost:11434', nome='Ollama — API local',
         categoria='IA & LLM', auth_tipo='livre',
         url='http://localhost:11434/api/tags',
         descricao='API compatível com OpenAI para modelos locais (gera, embeddings, visão).',
         notas='Backend local de IA do homelab: resumos e classificação sem custo por token.'),
    dict(slug='developers.home-assistant.io', nome='Home Assistant — REST API',
         categoria='IA & LLM', auth_tipo='chave',
         url='https://developers.home-assistant.io/docs/api/rest/',
         descricao='REST + WebSocket para estados, serviços, histórico e automações do HA.',
         notas='Já em uso: dashboards e alertas do mapa de rastreio puxam estado por aqui.'),
    dict(slug='my.zerotier.com', nome='ZeroTier Central API',
         categoria='Segurança & Rede', auth_tipo='chave',
         url='https://api.zerotier.com/api/v1/status',
         descricao='Gerenciar redes, membros, autorizações e rotas da malha ZeroTier via token.',
         notas='Auditar quem entrou na rede e revogar acesso sem abrir o painel.'),
    dict(slug='api.traefik.io', nome='Traefik API',
         categoria='Segurança & Rede', auth_tipo='livre',
         url='http://localhost:8080/api/http/routers',
         descricao='Routers, services, middlewares e health dos backends do proxy, em JSON.',
         notas='Alimentar painel de uptime dos serviços do homelab sem Prometheus.'),
    dict(slug='api.qrserver.com', nome='QR Server (goqr.me)',
         categoria='Imagens, Vídeo & Design', auth_tipo='livre',
         url='https://api.qrserver.com/v1/create-qr-code/?data=teste&size=120x120',
         descricao='Gera QR code PNG/SVG por GET, sem chave e sem limite declarado. Tamanho, cor e '
                   'nível de correção por parâmetro.',
         notas='Crachá e credenciamento: gera o QR direto na impressão, sem dependência externa paga.'),
    dict(slug='quickchart.io', nome='QuickChart',
         categoria='Imagens, Vídeo & Design', auth_tipo='livre',
         url='https://quickchart.io/qr?text=teste',
         descricao='Gera QR code e gráficos (Chart.js) como imagem via URL, sem chave.',
         notas='Gráfico pronto dentro de relatório PDF/e-mail, sem montar matplotlib no servidor.'),
    dict(slug='docs.docker.com', nome='Docker Engine API',
         categoria='Desenvolvimento & DevOps', auth_tipo='livre',
         url='http://localhost:2375/_ping',
         descricao='Inspecionar containers, imagens, logs e métricas direto do socket do daemon.',
         notas='Monitorar os containers do homelab e reiniciar o que travar (seu caso de dockerd kill).'),
]

# APIs conhecidas e boas que já vêm das listas — nota escrita à mão + prioridade no ranking.
SEED_NOTAS = {
    'open-meteo.com': ('Clima sem chave, 16 dias + histórico; integração nativa no Home Assistant.', 30),
    'api.open-meteo.com': ('Clima sem chave, 16 dias + histórico; integração nativa no Home Assistant.', 30),
    'brasilapi.com.br': ('CNPJ, CEP, bancos, FIPE, SELIC, câmbio e IBGE numa API só, sem chave.', 30),
    'servicodados.ibge.gov.br': ('Localidades e agregados SIDRA: população, PIB, censo por município.', 24),
    'viacep.com.br': ('CEP → endereço, zero fricção, 15+ anos no ar.', 22),
    'docs.awesomeapi.com.br': ('Câmbio BRL em tempo real, sem chave; ideal para alerta cron→Telegram.', 22),
    'ip-api.com': ('IP → cidade/ISP/ASN em ~40 ms; versão HTTP sem chave.', 18),
    'musicbrainz.org': ('Discografia e metadados musicais abertos (1 req/s).', 16),
    'api.crossref.org': ('Metadados de artigos por DOI — base para citação e revisão bibliográfica.', 18),
    'info.arxiv.org': ('Busca de preprints de IA/física por categoria, autor e data.', 20),
    'openlibrary.org': ('Livros, ISBN e capas; bom para acervo e referência bibliográfica.', 14),
    'api.github.com': ('Repos, issues e releases; monitorar projetos que você usa.', 16),
    'api.stackexchange.com': ('Perguntas/respostas técnicas para diagnóstico de erro em código.', 12),
    'nominatim.org': ('Geocodificação OSM — ver também a versão manual na lista.', 12),
    'wttr.in': ('Clima em texto puro no terminal; ótimo para MOTD e status de dashboard.', 12),
    'coingecko.com': ('Preços de cripto sem chave com limite generoso.', 12),
    'openrouter.ai': ('Gateway único para dezenas de LLMs, inclusive gratuitos.', 22),
    'huggingface.co': ('Modelos, datasets e inference API — hub do IA local.', 20),
    'api.nasa.gov': ('APOD, imagens e dados espaciais; chave grátis e cota diária.', 10),
    'api.nasa.gov/planetary/apod': ('APOD diário para conteúdo de divulgação científica.', 10),
    'themoviedb.org': ('Catálogo de filmes/séries com pôsteres para biblioteca de mídia.', 10),
    'jikan.moe': ('MyAnimeList sem chave: animes, mangás e temporadas.', 8),
    'rawg.io': ('Banco de jogos com capas e metadados.', 8),
    'pokeapi.co': ('Pokédex completa — bom exemplo didático de API REST em aula.', 10),
    'dadosabertos.camara.leg.br': ('Proposições e votações da Câmara; ver nota manual.', 20),
    'v2.jokeapi.dev': ('Piadas por categoria — exemplo leve para testar integrações.', 4),
    'httpbin.org': ('Eco de requisição: depurar webhook e headers antes de integrar.', 8),
    'jsonplaceholder.typicode.com': ('Dados falsos para testar front-end sem backend.', 8),
    'randomuser.me': ('Usuários fictícios para popular protótipo e testes de cadastro.', 6),
    'libretranslate.com': ('Tradução open source auto-hospedável, sem depender do Google.', 10),
    'shields.io': ('Badges de status/versão para README de projeto.', 6),
    'openfoodfacts': ('Base aberta de alimentos por código de barras — útil para app de dieta.', 8),
    'qrcode-monkey.com': ('Gerar QR code para crachá e credenciamento de evento.', 10),
    'core.telegram.org': ('API de bots — canal de entrega dos seus crons.', 14),
}


# ---------------------------------------------------------------- utilidades
def norm_cat(cat, name, desc):
    cat = (cat or '').strip()
    if cat in CAT_MAP:
        return CAT_MAP[cat]
    txt = f'{name} {desc}'.lower()
    for label, rx in CAT_KEYWORDS:
        if re.search(rx, txt):
            return label
    return 'Outros'


def norm_auth(raw):
    a = (raw or '').strip().strip('`').lower()
    if a in ('', 'unknown'):
        return 'desconhecida', a
    if a in ('no', 'none'):
        return 'livre', a
    if 'oauth' in a:
        return 'oauth', a
    if 'apikey' in a or 'mashape' in a or 'token' in a:
        return 'chave', a
    if 'user-agent' in a:
        return 'user-agent', a
    return 'outra', a


def dominio(url):
    try:
        d = url.split('//', 1)[1].split('/', 1)[0].lower()
        return d[4:] if d.startswith('www.') else d
    except Exception:
        return ''


def slug_de(url):
    """Identidade do lead: domínio, ou dono/repo em forja de código (github/gitlab/codeberg)."""
    dom = dominio(url)
    if dom in ('github.com', 'gitlab.com', 'codeberg.org'):
        partes = [p for p in url.split('//', 1)[1].split('/', 1)[1].split('/') if p]
        if len(partes) >= 2:
            return f'{dom}/{partes[0]}/{partes[1]}'.lower()
    return dom


def clean(txt, n=None):
    t = re.sub(r'\s+', ' ', (txt or '').replace('|', '/')).strip()
    return t[:n].rstrip(' ,.;') + '…' if n and len(t) > n else t


def slug(txt):
    s = unicodedata.normalize('NFKD', txt).encode('ascii', 'ignore').decode()
    return re.sub(r'[^a-z0-9]+', '-', s.lower()).strip('-')


def live_check(rows, timeout=8):
    """Health-check ao vivo das APIs curadas (só as que ainda não têm status)."""
    import concurrent.futures
    import urllib.request
    import urllib.error

    UA = ('Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) '
          'Chrome/126.0 Safari/537.36')

    def check(url):
        req = urllib.request.Request(url, headers={'User-Agent': UA})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.status
        except urllib.error.HTTPError as e:
            return e.code
        except Exception:
            return 0

    alvos = [r for r in rows if (r.get('prioridade') or 0) > 0]
    urls = [r['url'] for r in alvos]
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        codigos = dict(zip(urls, ex.map(check, urls)))
    for r in alvos:
        r['http_status'] = codigos.get(r['url'], 0)
    vivos = sum(1 for r in alvos if 200 <= (r.get('http_status') or 0) < 400)
    print(f'  health-check ao vivo: {vivos}/{len(alvos)} curadas responderam OK')
    return rows


LOCAIS = re.compile(r'^(localhost|127\.|0\.0\.0\.0|10\.|192\.168\.|172\.(1[6-9]|2[0-9]|3[01])\.'
                    r'|\[::1\]|[^/]+\.local(:|/|$)|[^/]+\.lan(:|/|$))', re.I)


def flag_apos_check(http, falhas):
    """Flag de uma API recém-verificada ao vivo."""
    if 200 <= http < 400:
        return 'VERIFICADA'
    if http in (401, 403, 407):
        return 'BLOQUEADA'
    if http == 429:
        return 'LIMITADA'
    if http in (404, 405, 410):
        return 'URL_BASE'
    if http >= 500:
        return 'INSTAVEL'
    return 'MORTA' if falhas >= 3 else 'SEM_CHECK'


def verificar_lote(con, limite=600, workers=20, timeout=5, fracao=3):
    """Health-check rotativo: cobre ~1/fracao do backlog de sem-verificação por rodada."""
    import concurrent.futures
    import urllib.request
    import urllib.error

    UA = ('Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) '
          'Chrome/126.0 Safari/537.36')
    cur = con.cursor()

    FILA_SQL = ("(flag = 'SEM_CHECK' OR (flag IN ('BLOQUEADA','URL_BASE','LIMITADA') "
                "AND (last_checked IS NULL OR last_checked = '' OR last_checked < date('now','-60 day'))))")
    pendentes = cur.execute(f'SELECT COUNT(*) FROM apis WHERE {FILA_SQL}').fetchone()[0]
    if not pendentes:
        print('  verificação em lote: nada pendente')
        return 0
    alvo = min(limite, max(1, (pendentes + fracao - 1) // fracao))

    fila = cur.execute(
        "SELECT slug, url, dominio, http_status, health, reliability, dead_count, "
        "       popularidade, primeira_vez FROM apis "
        f"WHERE {FILA_SQL} "
        "ORDER BY (last_checked IS NULL OR last_checked = '') DESC, last_checked ASC "
        "LIMIT ?", (alvo * 3,)).fetchall()

    alvos = []
    for r in fila:
        host = (r['dominio'] or '').split('/')[0]
        if LOCAIS.match(host):          # serviço local: não faz sentido checar de fora
            continue
        alvos.append(r)
        if len(alvos) >= alvo:
            break

    def check(url):
        req = urllib.request.Request(url, headers={'User-Agent': UA,
                                                  'Accept': '*/*',
                                                  'Range': 'bytes=0-2048'})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.status
        except urllib.error.HTTPError as e:
            return e.code
        except Exception:
            return 0

    urls = [a['url'] for a in alvos]
    print(f'  verificação em lote: {len(alvos)} URLs '
          f'(backlog {pendentes}, ~1/{fracao} por rodada, {workers} em paralelo)')
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as ex:
        codigos = dict(zip(urls, ex.map(check, urls)))

    agora = hoje()
    resumo = Counter()
    for a in alvos:
        http = codigos.get(a['url'], 0)
        falhas_antes = cur.execute('SELECT falhas_seguidas FROM apis WHERE slug=?',
                                   (a['slug'],)).fetchone()[0] or 0
        falhas = falhas_antes + 1 if http == 0 else 0
        flag = flag_apos_check(http, falhas)
        cur.execute(
            'UPDATE apis SET http_status=?, last_checked=?, falhas_seguidas=?, flag=? '
            'WHERE slug=?', (http, agora, falhas, flag, a['slug']))
        cur.execute('INSERT INTO checagens (slug, http_status, verificado_em) VALUES (?,?,?)',
                    (a['slug'], http, agora))
        resumo[flag] += 1
    con.commit()
    print('    resultado: ' + ' · '.join(f'{k} {v}' for k, v in resumo.most_common()))
    return len(alvos)


def hoje():
    return datetime.now(timezone.utc).astimezone(timezone(timedelta(hours=-3))).isoformat(timespec='seconds')


# ---------------------------------------------------------------- leitura
def read_csv(path):
    if not os.path.exists(path):
        print(f'  ! ausente: {path}')
        return []
    with open(path, encoding='utf-8', errors='replace', newline='') as f:
        return list(csv.DictReader(f))


def load_sources(src):
    print(f'Lendo fontes em {src}')
    uni = read_csv(os.path.join(src, 'unificado.csv'))
    fp = {dominio(r.get('documentacao', '')): r for r in read_csv(os.path.join(src, 'freepublicapis_645.csv'))}
    pub = read_csv(os.path.join(src, 'public_apis_1647.csv'))
    pub_by_url = {(r.get('url') or '').strip(): r for r in pub}

    verify = {}
    vpath = os.path.join(src, 'verify_results.txt')
    if os.path.exists(vpath):
        for line in open(vpath, encoding='utf-8', errors='replace'):
            parts = line.strip().split('|')
            if len(parts) == 3 and parts[0].isdigit():
                verify[parts[2].strip().rstrip('/').lower()] = int(parts[0])

    novidades = []
    npath = os.path.join(src, 'state', 'novidades_log.jsonl')
    if os.path.exists(npath):
        for line in open(npath, encoding='utf-8', errors='replace'):
            line = line.strip()
            if line:
                try:
                    novidades.append(json.loads(line))
                except json.JSONDecodeError:
                    pass

    known = {}
    kpath = os.path.join(src, 'state', 'known.json')
    if os.path.exists(kpath):
        try:
            known = json.load(open(kpath))
        except Exception:
            pass

    apipheny = []
    apath = os.path.join(src, 'raw', 'apipheny_parsed.json')
    if os.path.exists(apath):
        apipheny = json.load(open(apath))

    print(f'  unificado={len(uni)} freepublicapis={len(fp)} publicapis={len(pub)} '
          f'curadas(apipheny)={len(apipheny)} checks={len(verify)} varreduras={len(novidades)}')
    return uni, fp, pub_by_url, verify, novidades, known, apipheny


# ---------------------------------------------------------------- montagem
def build_rows(uni, fp, pub_by_url, verify, novidades, apipheny):
    # primeira aparição de cada domínio no log de novidades
    primeira = {}
    ult_nov_date = None
    for bloco in novidades:
        d = bloco.get('date')
        if d:
            ult_nov_date = max(ult_nov_date or d, d)
        for n in bloco.get('novas', []):
            dom = dominio(n.get('url', ''))
            if dom and (dom not in primeira or d < primeira[dom]):
                primeira[dom] = d

    # health-check que o api_watch já fez nas novidades (evita re-testar)
    http_nov = {}
    for bloco in sorted(novidades, key=lambda b: b.get('date') or ''):
        for n in bloco.get('novas', []):
            dom_n = dominio(n.get('url', ''))
            if dom_n and n.get('http'):
                http_nov[dom_n] = int(n['http'])

    curadas_urls = {(a.get('url') or '').strip().rstrip('/').lower() for a in apipheny}

    rows, vistos = [], {}
    for r in uni:
        url = (r.get('url') or '').strip()
        dom = (r.get('dominio') or dominio(url)).strip().lower()
        if not url or not dom or dom in ('freepublicapis.com', 'freepublicapis'):
            continue
        nome = NOME_OVERRIDE.get(dom) or (r.get('nome') or dom).strip()
        desc = clean(r.get('descricao'), None)
        cat_orig = (r.get('categoria') or '').strip()

        f = fp.get(dom, {})
        p = pub_by_url.get(url, {})
        auth_tipo, auth_raw = norm_auth(r.get('auth') or f.get('auth') or '')

        def num(v, default=0):
            try:
                return int(float(v))
            except (TypeError, ValueError):
                return default

        row = dict(
            slug=dom,
            nome=nome,
            categoria=CAT_OVERRIDE.get(dom) or norm_cat(cat_orig, nome, desc),
            categoria_origem=cat_orig or 'freepublicapis',
            descricao=desc,
            url=url,
            dominio=dom,
            auth_raw=auth_raw,
            auth_tipo=auth_tipo,
            https=(p.get('https') or '')[:40],
            cors=(p.get('cors') or '')[:120],
            health=num(f.get('health') if f else r.get('health')),
            reliability=num(f.get('reliability') if f else r.get('reliability')),
            latency_ms=num(f.get('latency_ms') if f else r.get('latency_ms')),
            popularidade=num(r.get('popularidade') or (f.get('popularity') if f else 0)),
            dead_count=num(f.get('dead_count') if f else 0),
            origem=r.get('origem') or ('freepublicapis' if f else 'publicapis'),
            http_status=verify.get(url.rstrip('/').lower(), http_nov.get(dom, 0)),
            curada_origem='apipheny' if url.rstrip('/').lower() in curadas_urls else '',
            primeira_vez=primeira.get(dom, BASELINE_DATE),
        )
        # duplicou domínio? fica a entrada com melhor telemetria
        if dom in vistos:
            outro = vistos[dom]
            if (row['health'] + row['reliability']) <= (outro['health'] + outro['reliability']):
                continue
        vistos[dom] = row

    rows = list(vistos.values())
    rows = merge_descobertas(rows, carregar_descobertas())
    rows = merge_curadoria(rows)
    return rows, ult_nov_date or ''


def carregar_descobertas():
    """Leads coletados fora das listas (WhatsApp, vídeos, artigos) — data/descobertas/*.jsonl."""
    recs = []
    if not os.path.isdir(DESCOBERTAS):
        return recs
    for nome in sorted(os.listdir(DESCOBERTAS)):
        if not nome.endswith('.jsonl'):
            continue
        caminho = os.path.join(DESCOBERTAS, nome)
        for i, linha in enumerate(open(caminho, encoding='utf-8')):
            linha = linha.strip()
            if not linha or linha.startswith('#'):
                continue
            try:
                r = json.loads(linha)
            except json.JSONDecodeError:
                print(f'  ! {nome}:{i+1} JSON inválido, ignorado')
                continue
            if not (r.get('url') or '').startswith('http'):
                continue
            r['_arquivo'] = nome
            recs.append(r)
    if recs:
        print(f'  descobertas: {len(recs)} leads em {DESCOBERTAS}')
    return recs


def merge_descobertas(rows, descobertas):
    """Incorpora leads ao catálogo preservando a origem e a evidência."""
    por_dominio = {r['slug']: r for r in rows}
    novos = 0
    for rec in descobertas:
        dom = slug_de(rec['url'])
        if not dom:
            continue
        evid = rec.get('evidencia') or {}
        nota = (rec.get('descricao') or '').strip()
        if evid.get('post'):
            nota = f"{nota} · visto em {evid['post']}" if nota else f"visto em {evid['post']}"
        fonte = rec.get('fonte') or 'descoberta'

        if dom in por_dominio:
            alvo = por_dominio[dom]
            if nota and nota not in (alvo.get('notas') or ''):
                alvo['notas'] = alvo.get('notas') or nota
            continue

        nome = rec.get('nome') or dom
        cat = rec.get('categoria') or ('Projetos & Ferramentas' if rec.get('tipo') == 'projeto'
                                       else norm_cat('', nome, rec.get('descricao') or ''))
        rows.append(dict(
            slug=dom, nome=nome, categoria=cat,
            categoria_origem=f'descoberta:{fonte}',
            descricao=(rec.get('descricao') or '')[:400], url=rec['url'], dominio=dom,
            auth_raw=rec.get('auth_tipo') or 'desconhecida',
            auth_tipo=rec.get('auth_tipo') or 'desconhecida',
            https='', cors='', health=0, reliability=0, latency_ms=0, popularidade=0,
            dead_count=0, origem=fonte, http_status=0, curada_origem='',
            primeira_vez=(rec.get('coletado_em') or BASELINE_DATE)[:10], notas=nota))
        por_dominio[dom] = rows[-1]
        novos += 1
    if novos:
        print(f'  descobertas: {novos} APIs novas incorporadas ao catálogo')
    return rows


def merge_curadoria(rows):
    """Aplica a curadoria manual: notas por domínio + APIs que as fontes não cobrem."""
    por_slug = {r['slug']: r for r in rows}

    def seed_nota(slug_):
        if slug_ in SEED_NOTAS:
            return SEED_NOTAS[slug_]
        for chave, (nota, prio) in SEED_NOTAS.items():
            if chave in slug_ or slug_ in chave:
                return nota, prio
        return None, 0

    for r in rows:
        nota, prio = seed_nota(r['slug'])
        if nota:
            r['notas'] = nota
            r['prioridade'] = prio

    for i, m in enumerate(MANUAL_SEED):
        prio = 60 - i          # preserva a ordem da lista curada no ranking
        if m['slug'] in por_slug:
            alvo = por_slug[m['slug']]
            alvo.update({k: m[k] for k in ('nome', 'categoria', 'auth_tipo', 'descricao', 'url', 'notas')})
            alvo['auth_raw'] = m['auth_tipo']
            alvo['prioridade'] = prio
            continue
        rows.append(dict(
            slug=m['slug'], nome=m['nome'], categoria=m['categoria'],
            categoria_origem='curadoria-manual', descricao=m['descricao'], url=m['url'],
            dominio=m['slug'], auth_raw=m['auth_tipo'], auth_tipo=m['auth_tipo'],
            https='', cors='', health=0, reliability=0, latency_ms=0, popularidade=0,
            dead_count=0, origem='manual', http_status=0, curada_origem='manual',
            primeira_vez=BASELINE_DATE, notas=m['notas'], prioridade=prio))
        por_slug[m['slug']] = rows[-1]
    return rows



def classify_flag(row, mudou_em):
    """Prioridade: MORTA > INSTAVEL > MUDOU > NOVA > VERIFICADA > SEM_CHECK."""
    h, rel, dead, http = row['health'], row['reliability'], row['dead_count'], row['http_status']
    if h and rel and (h < 40 or rel < 30) or dead >= 5:
        return 'MORTA'
    if 40 <= h < 70 or (rel and rel < 60) or (http and http >= 500):
        return 'INSTAVEL'
    if http in (401, 403, 407):
        return 'BLOQUEADA'
    if http == 429:
        return 'LIMITADA'
    if http in (404, 405, 410):
        return 'URL_BASE'
    if mudou_em:
        return 'MUDOU'
    if row['primeira_vez'] > (date.today() - timedelta(days=14)).isoformat():
        return 'NOVA'
    if 200 <= http < 400 or h >= 70:
        return 'VERIFICADA'
    return 'SEM_CHECK'


def confianca(row):
    """0-8: sinal de que a API é real e usada (filtro anti-spam das listas abertas)."""
    if row['curada_origem'] == 'manual':
        return 4 + (1 if 200 <= (row['http_status'] or 0) < 400 else 0)
    t = 0
    if row['origem'] == 'publicapis' and row['categoria_origem'] not in ('', 'freepublicapis'):
        t += 2
    pop = row['popularidade'] or 0
    t += 3 if pop >= 200 else (2 if pop >= 50 else (1 if pop >= 10 else 0))
    if row['health'] >= 90 and row['reliability'] >= 90:
        t += 1
    if 200 <= (row['http_status'] or 0) < 400:
        t += 2
    if row['curada_origem'] == 'apipheny':
        t += 2
    return t


def score_row(row):
    txt = f"{row['nome']} {row['descricao']} {row['categoria']}".lower()
    motivos, rel = [], 0
    for label, rx, peso in PROFILE:
        if re.search(rx, txt):
            motivos.append(label)
            rel += peso

    q = 0.0
    q += min(row['health'], 100) / 100 * 3
    q += min(row['reliability'], 100) / 100 * 2
    if 0 < row['latency_ms'] < 500:
        q += 1.0
    elif 500 <= row['latency_ms'] < 1500:
        q += 0.5
    q += min((row['popularidade'] or 0) / 500, 1.0)
    bonus = {'livre': 1.5, 'chave': 0.5}.get(row['auth_tipo'], 0.0)
    if row['curada_origem']:
        bonus += 1.0
    bonus += row.get('confianca', 0) * 0.8
    return round(rel * 2 + q * 1.5 + bonus, 2), motivos


# ---------------------------------------------------------------- banco
COLUNAS_NOVAS = {
    'prioridade': 'INTEGER DEFAULT 0',
    'confianca': 'INTEGER DEFAULT 0',
    'falhas_seguidas': 'INTEGER DEFAULT 0',
}


def migrar(con):
    """Adiciona colunas que o schema ganhou depois do banco já existir."""
    atuais = {r['name'] for r in con.execute('PRAGMA table_info(apis)')}
    for col, tipo in COLUNAS_NOVAS.items():
        if col not in atuais:
            con.execute(f'ALTER TABLE apis ADD COLUMN {col} {tipo}')
            print(f'  migração: coluna {col} adicionada')


def connect():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.executescript(open(SCHEMA, encoding='utf-8').read())
    migrar(con)
    return con


CAMPOS_DIFF = ['nome', 'categoria', 'descricao', 'url', 'auth_tipo', 'health',
               'reliability', 'popularidade', 'dead_count']
# variação abaixo do limite não conta como mudança (ruído de telemetria)
TOLERANCIA = {'health': 5, 'reliability': 5, 'popularidade': 50, 'dead_count': 1}


def mudou_de_fato(campo, antigo, novo):
    if str(antigo or '') == str(novo or ''):
        return False
    tol = TOLERANCIA.get(campo)
    if tol is not None:
        try:
            return abs(int(float(antigo)) - int(float(novo))) >= tol
        except (TypeError, ValueError):
            return True
    return True


def upsert(con, rows, ult_nov_date, known):
    agora = hoje()
    cur = con.cursor()
    existentes = {r['slug']: dict(r) for r in cur.execute('SELECT * FROM apis')}
    novas_hist = 0

    for row in rows:
        row['confianca'] = confianca(row)
        score, motivos = score_row(row)
        row['score'] = score
        row['motivos'] = motivos
        antigo = existentes.get(row['slug'])
        if antigo and not row.get('http_status'):
            row['http_status'] = antigo.get('http_status') or 0   # não perder verificação anterior

        mudou_em = antigo.get('mudou_em') if antigo else None
        if antigo:
            for campo in CAMPOS_DIFF:
                a, b = antigo.get(campo), row.get(campo)
                if mudou_de_fato(campo, a, b):
                    cur.execute(
                        'INSERT INTO historico (slug, campo, valor_antigo, valor_novo, detectado_em, tipo) '
                        'VALUES (?,?,?,?,?,?)',
                        (row['slug'], campo, str(a)[:400], str(b)[:400], agora, 'mudanca'))
                    novas_hist += 1
                    mudou_em = agora

        row['flag'] = classify_flag(row, mudou_em if mudou_em and
                                    mudou_em >= (date.today() - timedelta(days=14)).isoformat() else None)
        if antigo and (antigo.get('falhas_seguidas') or 0) >= 3:
            row['flag'] = 'MORTA'          # 3+ falhas ao vivo seguidas vencem a telemetria
        row['mudou_em'] = mudou_em
        row['last_checked'] = (agora if (row['http_status'] or row['health'])
                               else (antigo.get('last_checked') or '') if antigo else '')
        row['ultima_vez'] = agora
        nota_antiga = (antigo.get('notas') or '') if antigo else ''
        row['notas'] = row.get('notas') or nota_antiga
        row['tags'] = ', '.join(motivos)
        row.pop('motivos', None)
        row['prioridade'] = int(row.get('prioridade') or (antigo.get('prioridade') if antigo else 0) or 0)
        row['destaque'] = 0
        row['motivo_destaque'] = ''

        cols = list(row)
        placeholders = ','.join('?' * len(cols))
        updates = ','.join(f'{c}=excluded.{c}' for c in cols if c != 'slug')
        cur.execute(
            f"INSERT INTO apis ({','.join(cols)}) VALUES ({placeholders}) "
            f"ON CONFLICT(slug) DO UPDATE SET {updates}", [row[c] for c in cols])

    # destaques: curadoria manual primeiro, depois top por score com teto por categoria
    cur.execute('UPDATE apis SET destaque=0, motivo_destaque=""')
    cands = cur.execute(
        'SELECT slug, categoria, score, prioridade, confianca, popularidade, notas, tags FROM apis '
        'ORDER BY prioridade DESC, score DESC').fetchall()
    escolhidos, por_cat = [], Counter()
    for c in cands:
        if len(escolhidos) >= TOP_N:
            break
        if c['prioridade'] == 0 and (c['confianca'] or 0) < 4:   # anti-spam
            continue
        if c['prioridade'] == 0 and (c['popularidade'] or 0) < 10:   # precisa de uso real
            continue
        if por_cat[c['categoria']] >= CAT_CAP and c['prioridade'] == 0:
            continue
        escolhidos.append(c)
        por_cat[c['categoria']] += 1
    if len(escolhidos) < TOP_N:      # completa sem teto
        ja = {c['slug'] for c in escolhidos}
        for c in cands:
            if len(escolhidos) >= TOP_N:
                break
            if c['slug'] not in ja:
                escolhidos.append(c)
    for t in escolhidos:
        motivo = t['notas'] if t['prioridade'] else (t['tags'] or 'qualidade da telemetria')
        cur.execute('UPDATE apis SET destaque=1, motivo_destaque=? WHERE slug=?',
                    (motivo, t['slug']))
    top = escolhidos

    # órfãs: sumiram das listas nesta varredura
    slugs_atuais = {r['slug'] for r in rows}
    for s in existentes:
        if s not in slugs_atuais:
            cur.execute('UPDATE apis SET flag=?, ultima_alteracao=? WHERE slug=?',
                        ('SUMIDA', agora, s))

    fontes = known.get('fontes') or {}
    total_uni = known.get('total_unico') or len(rows)
    cur.execute('INSERT INTO varreduras (data, fontes, total_fonte, total_banco, novas, alteracoes) '
                'VALUES (?,?,?,?,?,?)',
                (agora, json.dumps(fontes, ensure_ascii=False), total_uni, len(rows),
                 sum(1 for r in rows if r['primeira_vez'] == ult_nov_date and ult_nov_date),
                 novas_hist))
    con.commit()
    return len(rows), novas_hist, len(top)


# ---------------------------------------------------------------- exports
EXPORT_COLS = ['slug', 'nome', 'categoria', 'categoria_origem', 'descricao', 'url', 'dominio', 'prioridade', 'confianca', 'falhas_seguidas',
               'auth_tipo', 'auth_raw', 'https', 'cors', 'health', 'reliability', 'latency_ms',
               'popularidade', 'dead_count', 'origem', 'curada_origem', 'flag', 'http_status',
               'last_checked', 'destaque', 'score', 'motivo_destaque', 'tags', 'notas',
               'primeira_vez', 'ultima_vez', 'mudou_em']


def export(con):
    os.makedirs(DATA, exist_ok=True)
    cur = con.cursor()
    rows = cur.execute(f"SELECT {','.join(EXPORT_COLS)} FROM apis ORDER BY destaque DESC, score DESC").fetchall()
    with open(os.path.join(DATA, 'apis.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(EXPORT_COLS)
        for r in rows:
            w.writerow([r[c] for c in EXPORT_COLS])
    with open(os.path.join(DATA, 'apis.jsonl'), 'w', encoding='utf-8') as f:
        for r in rows:
            f.write(json.dumps(dict(r), ensure_ascii=False) + '\n')

    hist = cur.execute('SELECT * FROM historico ORDER BY id DESC LIMIT 5000').fetchall()
    with open(os.path.join(DATA, 'historico.jsonl'), 'w', encoding='utf-8') as f:
        for r in hist:
            f.write(json.dumps(dict(r), ensure_ascii=False) + '\n')
    print(f'  exports: data/apis.csv ({len(rows)}), data/apis.jsonl, data/historico.jsonl ({len(hist)})')
    return rows


def write_catalog(con, rows):
    os.makedirs(CATALOG, exist_ok=True)
    for f in os.listdir(CATALOG):
        if f.endswith('.md'):
            os.remove(os.path.join(CATALOG, f))

    stamp = datetime.now().strftime('%d/%m/%Y %H:%M')
    por_cat = defaultdict(list)
    for r in rows:
        por_cat[r['categoria']].append(r)

    # destaques (curadoria manual primeiro)
    destaques = sorted([r for r in rows if r['destaque']],
                       key=lambda r: (-(r.get('prioridade') or 0), -r['score']))[:TOP_N]
    with open(os.path.join(CATALOG, '00-destaques.md'), 'w', encoding='utf-8') as f:
        f.write(f'# 🏆 Destaques — top {len(destaques)} APIs curadas\n\n')
        f.write(f'> Curadoria automática por relevância ao perfil (Brasil, IA local, Home Assistant, '
                f'finanças, hardware, IFMG, automação) + qualidade da telemetria. Atualizado em {stamp}.\n\n')
        f.write('| # | API | O que faz | Categoria | Auth | Saúde | Uso sugerido | Link |\n')
        f.write('|---|-----|-----------|-----------|------|-------|--------------|------|\n')
        for i, r in enumerate(destaques, 1):
            saude = r['health'] or (f"http {r['http_status']}" if r['http_status'] else '–')
            f.write(f"| {i} | **{clean(r['nome'], 40)}** | {clean(r['descricao'], 110)} | "
                    f"{r['categoria']} | {r['auth_tipo']} | {saude} | "
                    f"{clean(r['motivo_destaque'], 130)} | [abrir]({r['url']}) |\n")
        f.write('\n> Flag de cada API: ver `README.md`. Histórico de mudanças: `data/historico.jsonl`.\n')

    cats = sorted(por_cat, key=lambda c: (-len(por_cat[c]), c))
    for i, cat in enumerate(cats, 1):
        itens = sorted(por_cat[cat], key=lambda r: (-r['destaque'], -r['score']))
        nome_arq = f'{i:02d}-{slug(cat)}.md'
        with open(os.path.join(CATALOG, nome_arq), 'w', encoding='utf-8') as f:
            f.write(f'# {cat}\n\n')
            rotulo = 'registros (projetos/ferramentas, fora do ranking de APIs)' \
                if cat == 'Projetos & Ferramentas' else 'APIs'
            f.write(f'{len(itens)} {rotulo} · atualizado em {stamp}\n\n')
            col = 'Projeto' if cat == 'Projetos & Ferramentas' else 'API'
            f.write(f'| ⭐ | {col} | O que faz | Auth | Saúde | Flag | Link |\n')
            f.write('|---|-----|-----------|------|-------|------|------|\n')
            for r in itens:
                star = '⭐' if r['destaque'] else ''
                saude = r['health'] or (f"http {r['http_status']}" if r['http_status'] else '–')
                f.write(f"| {star} | **{clean(r['nome'], 40)}** | {clean(r['descricao'], 120)} | "
                        f"{r['auth_tipo']} | {saude} | {r['flag']} | [abrir]({r['url']}) |\n")
    print(f'  catálogo: {len(cats)} categorias + 00-destaques.md')
    return cats, len(destaques)


def write_readme(con, rows, cats, n_dest, novas_hist):
    cur = con.cursor()
    n_manual = sum(1 for r in rows if (r.get('prioridade') or 0) > 0)
    flags = dict(cur.execute('SELECT flag, COUNT(*) FROM apis GROUP BY flag').fetchall())
    auths = dict(cur.execute('SELECT auth_tipo, COUNT(*) FROM apis GROUP BY auth_tipo').fetchall())
    varreduras = cur.execute('SELECT * FROM varreduras ORDER BY id DESC LIMIT 6').fetchall()
    ult = varreduras[0] if varreduras else None
    stamp = datetime.now().strftime('%d/%m/%Y %H:%M')

    def linha_cat(i, cat):
        n = sum(1 for r in rows if r['categoria'] == cat)
        d = sum(1 for r in rows if r['categoria'] == cat and r['destaque'])
        return (f'| [{cat}](catalog/{i:02d}-{slug(cat)}.md) | {n} | {d} |')

    L = []
    L.append('# 🗂️ Catálogo de APIs — curadoria do Luciano\n')
    L.append('Repositório privado com a coleta contínua de APIs públicas gratuitas, organizada por '
             'categoria, com telemetria de saúde e histórico de mudanças.\n')
    L.append(f'**{len(rows)} APIs** catalogadas · **{n_dest}** destaques curados · '
             f'atualizado em {stamp}.\n')
    L.append('\n## Como está montado\n')
    L.append('```')
    L.append('apis/')
    L.append('├── README.md               este arquivo')
    L.append('├── catalog/                curadoria legível (1 arquivo por categoria + destaques)')
    L.append('├── data/apis.csv|jsonl     fonte canônica versionada (diffável)')
    L.append('├── data/historico.jsonl    o que mudou em cada API, quando')
    L.append('├── db/schema.sql           esquema SQLite')
    L.append('└── scripts/sync_catalog.py coleta → SQLite → exports → catálogo → git')
    L.append('```')
    L.append('\nO banco `db/apis.db` é gerado localmente (fora do Git, para não engordar o histórico): '
             '`python3 scripts/build_db.py` reconstrói a partir de `data/apis.csv`.\n')

    L.append('\n## Categorias\n')
    L.append('| Categoria | APIs | Destaques |')
    L.append('|---|---|---|')
    for i, cat in enumerate(cats, 1):
        L.append(linha_cat(i, cat))

    L.append('\n## Flags (estado de cada API)\n')
    L.append('| Flag | Significado | APIs |')
    L.append('|---|---|---|')
    for f, doc in FLAGS_DOC:
        L.append(f'| `{f}` | {doc} | {flags.get(f, 0)} |')
    L.append(f'| `SUMIDA` | desapareceu das listas de origem na última varredura | {flags.get("SUMIDA", 0)} |')

    verificadas = cur.execute('SELECT COUNT(*) FROM apis WHERE http_status > 0').fetchone()[0]
    tentativas = cur.execute("SELECT COUNT(*) FROM apis WHERE last_checked <> ''").fetchone()[0]
    n_checks = cur.execute('SELECT COUNT(*) FROM checagens').fetchone()[0]
    pct = round(verificadas * 100 / len(rows)) if rows else 0
    L.append('\n## Verificação ao vivo\n')
    L.append(f'{verificadas} de {len(rows)} APIs ({pct}%) responderam ao último health-check · '
             f'{tentativas} já testadas · {n_checks} checagens registradas na tabela `checagens`.')
    L.append('\nO verificador é rotativo: a cada rodada testa ~1/3 do backlog que está sem '
             'verificação (máx. 600 URLs, 20 em paralelo, timeout 5 s), sempre as mais antigas '
             'primeiro. Hosts locais (`localhost`, faixas privadas, `.local`) ficam fora — não faz '
             'sentido testar de fora. 3 falhas seguidas sem resposta → flag `MORTA`.\n')

    L.append('\n## Curadoria\n')
    L.append(f'- **{n_manual} APIs com curadoria manual** (`prioridade` > 0): notas escritas à mão e '
             'uso sugerido no contexto do Luciano. Estão sempre no topo de `catalog/00-destaques.md`.')
    L.append('- **Destaques automáticos** exigem `confianca >= 4` (uso real medido por popularidade, '
             'curadoria da fonte ou health-check ao vivo) e popularidade >= 10 — é o filtro que barra '
             'as APIs de spam geradas em massa que entraram nas listas abertas.')
    L.append('- **Teto de 18 destaques por categoria**, para a curadoria não virar só IA ou só finanças.')
    L.append('- Variação de telemetria abaixo de 5 pontos (health/reliability) não conta como mudança.')
    L.append('- Para incluir uma API que as fontes não cobrem: edite `MANUAL_SEED` em '
             '`scripts/sync_catalog.py` e rode o sync.')
    L.append('- A categoria **Projetos & Ferramentas** fica separada: são links de projeto/ferramenta '
             'achados em conversas e vídeos (`origem=whatsapp`), fora do ranking de APIs. '
             'Relatório da coleta: [docs/coleta-whatsapp-2026-12-22.md](docs/coleta-whatsapp-2026-12-22.md).')

    L.append('\n## Auth\n')
    L.append('| Tipo | APIs |')
    L.append('|---|---|')
    for a, n in sorted(auths.items(), key=lambda kv: -kv[1]):
        L.append(f'| {a} | {n} |')

    L.append('\n## Como funciona a atualização semanal\n')
    L.append('O cron **"Varredura APIs semanal"** (seg 07:15) roda `api_watch.py`, que baixa as listas '
             '(`public-apis`, `freepublicapis`), detecta APIs novas por domínio e grava o log de '
             'novidades. Em seguida `scripts/sync_catalog.py --push`:\n')
    L.append('1. lê os CSVs e o log de novidades **sem re-buscar nada na web**;')
    L.append('2. faz *upsert* no SQLite, comparando com a versão anterior e registrando cada mudança '
             'em `historico`;')
    L.append('3. recalcula flags e destaques;')
    L.append('4. roda o verificador rotativo (`--verify-batch`: ~1/3 do backlog sem health-check);')
    L.append('5. regenera `data/*.csv|jsonl` e `catalog/*.md`;')
    L.append('6. commita e dá push neste repositório.\n')

    L.append('\n### Comandos\n')
    L.append('```bash')
    L.append('python3 scripts/sync_catalog.py            # atualiza tudo (sem commit)')
    L.append('python3 scripts/sync_catalog.py --push     # atualiza + commit + push')
    L.append('python3 scripts/sync_catalog.py --verify-batch --push   # + verificador rotativo')
    L.append('python3 scripts/sync_catalog.py --check      # recheca só as APIs curadas')
    L.append('python3 scripts/build_db.py                # reconstrói db/apis.db a partir de data/')
    L.append('python3 -c "import sqlite3;c=sqlite3.connect(\'db/apis.db\');'
             'print(c.execute(\'SELECT categoria,COUNT(*) FROM apis GROUP BY 1 ORDER BY 2 DESC\').fetchall())"')
    L.append('```')

    L.append('\n## Consultar antes de construir\n')
    L.append('Não construa o que já existe pronto: `scripts/apisearch.py` busca no catálogo por '
             'descrição em português, e o MCP `mcp-apis` expõe o mesmo motor como ferramenta '
             '(`sugerir_para_app`, `buscar_apis`, `detalhe_api`, `estatisticas_catalogo`). '
             'A skill `sugerir-apis-app` dispara essa consulta quando um app novo é planejado.\n')
    L.append('```bash')
    L.append('python3 scripts/apisearch.py sugerir "painel de chuva com alerta no telegram" --verificar')
    L.append('python3 scripts/apisearch.py buscar "gerar qr code" --sem-chave')
    L.append('python3 scripts/apisearch.py detalhe brasilapi.com.br')
    L.append('python3 scripts/apisearch.py stats')
    L.append('python3 scripts/apisearch.py snippet brasilapi.com.br            # chamada pronta')
    L.append('python3 scripts/apisearch.py snippet pncp.gov.br --bruno ~/bruno # coleção de teste')
    L.append('```')
    L.append('\nRegra: só entra como primeira recomendação o que está `VERIFICADA`/`NOVA`/`MUDOU`; '
             '`--verificar` testa as top-5 na hora.\n')

    if ult:
        L.append('\n## Últimas varreduras\n')
        L.append('| Quando | Total na fonte | No banco | Novas | Alterações |')
        L.append('|---|---|---|---|---|')
        for v in varreduras:
            L.append(f"| {v['data'][:16].replace('T', ' ')} | {v['total_fonte']} | {v['total_banco']} | "
                     f"{v['novas']} | {v['alteracoes']} |")

    L.append('\n## Descobertas externas (WhatsApp, vídeos, artigos)\n')
    L.append('API que aparece em conversa/vídeo mas não está nas listas entra por aqui, com a '
             'origem e a evidência preservadas:\n')
    L.append('```bash')
    L.append('python3 scripts/extrair_links_whatsapp.py chat.txt -o links.jsonl   # passo 1')
    L.append('# passo 2: ler legenda/vídeo e montar leads.jsonl (nome, url, evidencia)')
    L.append('python3 scripts/importar_descobertas.py leads.jsonl --fonte whatsapp')
    L.append('python3 scripts/sync_catalog.py --check --push')
    L.append('```')
    L.append('Cada lead fica em `data/descobertas/<fonte>-<data>.jsonl` (rastreável) e entra no '
             'catálogo com `origem=whatsapp` e `primeira_vez` na data da coleta; o verificador '
             'rotativo testa depois como qualquer outra.\n')

    L.append('\n## Fontes\n')
    L.append('- [public-apis](https://github.com/public-apis/public-apis) — ~1.647 APIs com categoria e auth')
    L.append('- [freepublicapis.com](https://freepublicapis.com) — 645 APIs com health/latência/confiabilidade')
    L.append('- [apipheny.io](https://apipheny.io/free-api/) — lista curada "top 15 por categoria"')
    L.append('\nCada linha traz `origem` e `categoria_origem` para rastrear de onde veio.\n')

    open(os.path.join(ROOT, 'README.md'), 'w', encoding='utf-8').write('\n'.join(L) + '\n')
    print('  README.md atualizado')


# ---------------------------------------------------------------- git
def git_push(n_apis, n_dest, n_hist):
    def run(*cmd, check=True):
        return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, check=check)

    run('git', 'add', '-A')
    st = run('git', 'status', '--porcelain')
    if not st.stdout.strip():
        print('  git: nada para commitar')
        return
    msg = (f'catálogo: {n_apis} APIs, {n_dest} destaques, {n_hist} alterações\n\n'
           f'Coleta automática da varredura semanal (api_watch) sincronizada em '
           f'{datetime.now().strftime("%d/%m/%Y %H:%M")}.')
    run('git', 'commit', '-m', msg)
    r = run('git', 'push', 'origin', 'main', check=False)
    print('  git:', (r.stdout or r.stderr).strip()[-300:])
    if r.returncode != 0:
        raise SystemExit(f'git push falhou: {r.stderr[-500:]}')


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', default=os.environ.get('APIS_SRC', DEFAULT_SRC))
    ap.add_argument('--push', action='store_true')
    ap.add_argument('--check', action='store_true', help='health-check ao vivo das APIs curadas')
    ap.add_argument('--verify-batch', action='store_true',
                    help='health-check rotativo de ~1/3 do backlog sem verificação')
    ap.add_argument('--verify-limit', type=int, default=600,
                    help='teto de URLs por rodada do verificador (default 600)')
    args = ap.parse_args()

    src = args.src
    if not os.path.isdir(src):
        raise SystemExit(f'fonte não encontrada: {src}')

    uni, fp, pub_by_url, verify, novidades, known, apipheny = load_sources(src)
    if not uni:
        raise SystemExit('sem unificado.csv — nada a fazer')

    rows, ult_nov = build_rows(uni, fp, pub_by_url, verify, novidades, apipheny)
    if args.check:
        rows = live_check(rows)
    con = connect()
    n, n_hist, n_dest = upsert(con, rows, ult_nov, known)
    if args.verify_batch:
        verificar_lote(con, limite=args.verify_limit)
    rows_db = export(con)
    cats, n_dest = write_catalog(con, [dict(r) for r in rows_db])
    write_readme(con, [dict(r) for r in rows_db], cats, n_dest, n_hist)
    con.close()

    print(f'\nOK: {n} APIs no banco · {n_dest} destaques · {n_hist} alterações registradas')
    if args.push:
        git_push(n, n_dest, n_hist)


if __name__ == '__main__':
    main()
