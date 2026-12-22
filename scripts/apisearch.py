#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
apisearch.py — motor de busca do catálogo de APIs (usado pelo MCP e pela skill).

Responde "já existe API pronta para o que eu vou construir?".
Lê o catálogo do repositório: db/apis.db se existir, senão data/apis.csv
(então funciona em clone limpo, sem banco).

Uso:
    python3 scripts/apisearch.py buscar "consulta de cnpj" --sem-chave
    python3 scripts/apisearch.py sugerir "painel de chuva por município com alerta no telegram"
    python3 scripts/apisearch.py detalhe brasilapi.com.br
    python3 scripts/apisearch.py stats
    ... --json   (saída estruturada, para consumo por agente)
"""
import argparse
import csv
import json
import os
import re
import sqlite3
import sys
import unicodedata

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(ROOT, 'db', 'apis.db')
CSV_PATH = os.path.join(ROOT, 'data', 'apis.csv')

# flags que podem ser primeira recomendação
FLAGS_OK = ('VERIFICADA', 'NOVA', 'MUDOU')
FLAGS_AVISO = {'SEM_CHECK': 'ainda não verificada ao vivo',
               'BLOQUEADA': 'exige token ou bloqueia acesso automatizado',
               'URL_BASE': 'a URL é base/docs, não o endpoint de dados',
               'LIMITADA': 'limite de requisições atingido no último teste',
               'INSTAVEL': 'respondeu mal / confiabilidade baixa',
               'MORTA': 'não responde'}

# tokens curtos que são decisivos e não podem ser descartados pelo filtro de tamanho
SHORT_OK = {'qr', 'ia', 'ip', 'ui', 'ux', 'pdf', 'csv', 'dns', 'ssl', 'sms', 'cep',
            'api', 'pix', 'nfe', 'doi', 'tv', 'bg'}

STOP = set('''a o as os e de da do das dos para por com sem em no na nos nas um uma uns umas
que meu minha meus minhas seu sua preciso quero criar fazer novo nova aplicacao aplicativo app
sistema projeto ferramenta painel tela preciso gostaria queria vai ser estou usando usar'''.split())

# português -> termos que aparecem nas descrições (normalmente em inglês)
SINONIMOS = {
    'clima': 'weather forecast temperature climate',
    'chuva': 'rain precipitation weather forecast',
    'temperatura': 'temperature weather',
    'previsao': 'forecast weather',
    'cidade': 'city geocoding municipality',
    'municipio': 'city municipality census population',
    'estado': 'state region',
    'endereco': 'address postal geocoding',
    'cep': 'postal code zip cep',
    'cnpj': 'cnpj company business',
    'empresa': 'company business cnpj',
    'fornecedor': 'supplier company cnpj',
    'contratacao': 'procurement tender contract',
    'licitacao': 'procurement tender bidding contract',
    'governo': 'government public data',
    'nota': 'invoice document fiscal',
    'fiscal': 'invoice fiscal tax',
    'pagamento': 'payment billing checkout',
    'cotacao': 'exchange rate currency quote',
    'cambio': 'exchange rate currency',
    'moeda': 'currency exchange',
    'acao': 'stock equity market',
    'cripto': 'crypto bitcoin coin',
    'email': 'email mail smtp',
    'sms': 'sms text message',
    'whatsapp': 'whatsapp message chat',
    'telegram': 'telegram bot message',
    'notificacao': 'notification push alert',
    'alerta': 'alert notification webhook push',
    'qr': 'qr code qrcode barcode',
    'codigo': 'code barcode',
    'pdf': 'pdf document ocr',
    'planilha': 'spreadsheet excel csv',
    'foto': 'image photo picture',
    'imagem': 'image picture photo',
    'video': 'video',
    'audio': 'audio music speech',
    'voz': 'voice speech text to speech',
    'traducao': 'translate translation language',
    'traduzir': 'translate',
    'texto': 'text analysis nlp',
    'ia': 'ai llm machine learning model',
    'llm': 'llm gpt model inference',
    'chat': 'chat conversation llm',
    'embedding': 'embedding vector',
    'mapa': 'map geocoding route',
    'rota': 'route directions distance',
    'distancia': 'distance route',
    'ip': 'ip geolocation address',
    'dns': 'dns domain',
    'servidor': 'server status uptime monitor',
    'uptime': 'uptime status monitor',
    'monitoramento': 'monitor status uptime',
    'feriado': 'holiday calendar',
    'calendario': 'calendar event',
    'evento': 'event calendar',
    'cracha': 'badge qr code credential',
    'credenciamento': 'badge qr code registration event',
    'aluno': 'education school student',
    'escola': 'school education',
    'universidade': 'university education',
    'livro': 'book isbn library',
    'isbn': 'isbn book',
    'artigo': 'article paper doi citation',
    'doi': 'doi citation crossref',
    'pesquisa': 'research paper search',
    'senha': 'password authentication',
    'login': 'authentication oauth login',
    'autenticacao': 'authentication oauth',
    'arquivo': 'file storage upload',
    'dados': 'data open dataset',
    'populacao': 'population census demographic',
    'ibge': 'ibge census population localidades',
    'selic': 'selic interest rate',
    'inflacao': 'inflation ipca index',
    'fipe': 'fipe vehicle car price',
    'veiculo': 'vehicle car',
    'voo': 'flight airport',
    'transporte': 'transport transit',
    'entrega': 'shipping delivery logistics',
    'produto': 'product price shopping',
    'preco': 'price pricing',
    'noticia': 'news article',
    'filme': 'movie film tv',
    'serie': 'tv series movie',
    'musica': 'music song artist',
    'jogo': 'game gaming',
    'esporte': 'sport football score',
    'futebol': 'football soccer',
    'saude': 'health medical',
    'medicamento': 'drug medical health',
    'alimento': 'food nutrition',
    'receita': 'recipe food',
    'energia': 'energy electricity power',
    'solar': 'solar energy',
    'iot': 'iot sensor device',
    'casa': 'home smart home',
    'automacao': 'automation webhook workflow',
    'status': 'status uptime health',
    'seguranca': 'security vulnerability threat',
    'cve': 'cve vulnerability',
    'rede': 'network ip dns',
    'backup': 'storage archive file',
}

# necessidades típicas de uma aplicação -> (regex do gatilho, termos de busca, categorias preferidas)
NECESSIDADES = {
    'clima e previsão': (r'\b(clima|chuva|previs[ãa]o|temperatura|meteorolog|weather|vento|umidade)',
                         'weather forecast climate rain temperature precipitation',
                         ('Clima & Meio Ambiente',)),
    'localização e mapas': (r'\b(mapa|geocod|rota|dist[âa]ncia|localiza|coordenada|onde fica)',
                            'map geocoding route distance coordinates',
                            ('Mapas & Geolocalização',)),
    'CEP e endereço BR': (r'\b(cep|logradouro|endere[çc]o)',
                          'postal code zip address brazil cep',
                          ('Mapas & Geolocalização', 'Governo & Dados Públicos')),
    'CNPJ e empresas': (r'\b(cnpj|empresa|fornecedor|receita federal)',
                        'cnpj company business supplier receita empresas',
                        ('Governo & Dados Públicos', 'Dados Abertos & Analytics')),
    'contratações públicas': (r'\b(licita|contrata|edital|pncp|compras p[úu]blica|preg[ãa]o)',
                              'procurement tender bidding contrata contratacoes edital pregao licitacao',
                              ('Governo & Dados Públicos',)),
    'câmbio e cotações': (r'\b(c[âa]mbio|cota[çc][ãa]o|d[óo]lar|euro|moeda|exchange)',
                          'exchange rate currency conversion quote',
                          ('Finanças & Cripto',)),
    'indicadores econômicos': (r'\b(selic|ipca|infla|juros|indicador econ|pib)',
                               'interest rate inflation index economic indicator',
                               ('Finanças & Cripto', 'Dados Abertos & Analytics')),
    'cripto': (r'\b(cripto|bitcoin|ethereum|blockchain)',
               'crypto bitcoin cryptocurrency market price',
               ('Finanças & Cripto',)),
    'notificação e alerta': (r'\b(alerta|notifica|push|telegram|whatsapp|sms|aviso)',
                             'notification push alert webhook message',
                             ('Comunicação & Mensageria', 'Social & Comunidades')),
    'e-mail': (r'\b(e-?mail|smtp|correio)',
               'email mail smtp send message',
               ('Comunicação & Mensageria',)),
    'QR code e crachá': (r'\b(qr|barcode|c[óo]digo de barras|cracha|credenciament)',
                         'qr code barcode generate',
                         ('Imagens, Vídeo & Design', 'Desenvolvimento & DevOps', 'Utilidades & Ferramentas')),
    'PDF e documentos': (r'\b(pdf|documento|contrato|declara[çc][ãa]o)',
                         'pdf document ocr convert generate',
                         ('Documentos & Produtividade', 'Imagens, Vídeo & Design')),
    'planilha e dados tabulares': (r'\b(planilha|excel|csv|xlsx|tabela)',
                                   'spreadsheet excel csv data table',
                                   ('Documentos & Produtividade', 'Dados Abertos & Analytics')),
    'IA e LLM': (r'\b(ia|llm|gpt|chatbot|agente|embedding|resumo autom|classifica)',
                 'llm ai model inference embedding chat completion',
                 ('IA & LLM',)),
    'tradução': (r'\b(tradu|idioma|language)',
                 'translate translation language detect',
                 ('IA & LLM', 'Ciência & Educação')),
    'imagens e vídeo': (r'\b(imagem|foto|v[íi]deo|thumbnail|captura de tela)',
                        'image photo picture video thumbnail',
                        ('Imagens, Vídeo & Design',)),
    'música e áudio': (r'\b(m[úu]sica|[áa]udio|podcast|voz|texto para fala)',
                       'music song audio podcast speech',
                       ('Música & Áudio', 'IA & LLM')),
    'dados do IBGE e censo': (r'\b(ibge|censo|popula|demograf)',
                              'population census demographic statistics brazil',
                              ('Dados Abertos & Analytics', 'Governo & Dados Públicos')),
    'dados abertos': (r'\b(dados abertos|dataset|transpar[êe]ncia|indicador)',
                      'open data dataset government statistics',
                      ('Dados Abertos & Analytics', 'Governo & Dados Públicos')),
    'educação e pesquisa': (r'\b(artigo|paper|doi|cita[çc][ãa]o|acad[êe]mic|livro|isbn|aluno)',
                            'academic paper citation doi book isbn education',
                            ('Ciência & Educação',)),
    'IP e rede': (r'\b(ip|dns|ssl|firewall|whois)',
                  'ip geolocation dns ssl whois network',
                  ('Segurança & Rede',)),
    'infra e monitoramento': (r'\b(monitor|uptime|status|docker|container|servidor)',
                              'status uptime monitor server health',
                              ('Desenvolvimento & DevOps', 'Segurança & Rede')),
    'automação e webhook': (r'\b(webhook|automa|integra|workflow|fila)',
                            'webhook automation workflow queue integration',
                            ('Desenvolvimento & DevOps',)),
    'produtos e preços': (r'\b(pre[çc]o|produto|oferta|loja|e-?commerce)',
                          'product price shopping ecommerce deal',
                          ('Compras & Produtos',)),
    'notícias': (r'\b(not[íi]cia|news|manchete)',
                 'news article headline rss',
                 ('Notícias & Mídia',)),
    'filmes e séries': (r'\b(filme|s[ée]rie|cinema)',
                        'movie film tv series',
                        ('Imagens, Vídeo & Design', 'Jogos & Cultura Pop')),
    'jogos e cultura pop': (r'\b(jogo|game|anime|manga|pokemon)',
                            'game gaming anime manga pokemon',
                            ('Jogos & Cultura Pop',)),
    'esportes': (r'\b(esporte|futebol|campeonato|placar)',
                 'sport football soccer score league',
                 ('Esportes & Fitness',)),
    'saúde': (r'\b(sa[úu]de|m[ée]dic|rem[ée]dio|hospital)',
              'health medical drug hospital',
              ('Saúde & Bem-estar',)),
    'alimentos e nutrição': (r'\b(aliment|nutri|caloria)',
                             'food nutrition calorie recipe',
                             ('Saúde & Bem-estar', 'Compras & Produtos')),
    'energia e elétrica': (r'\b(energia|el[ée]tric|solar|consumo)',
                           'energy electricity power solar',
                           ('Clima & Meio Ambiente', 'Dados Abertos & Analytics')),
}


def _norm(txt):
    txt = unicodedata.normalize('NFKD', (txt or '').lower())
    txt = ''.join(c for c in txt if not unicodedata.combining(c))
    return re.sub(r'[^a-z0-9\s]', ' ', txt)


def carregar():
    """Linhas do catálogo: do SQLite se existir, senão do CSV versionado."""
    if os.path.exists(DB):
        con = sqlite3.connect(DB)
        con.row_factory = sqlite3.Row
        linhas = [dict(r) for r in con.execute('SELECT * FROM apis')]
        con.close()
        if linhas:
            return linhas, 'db'
    if os.path.exists(CSV_PATH):
        with open(CSV_PATH, encoding='utf-8', errors='replace') as f:
            return [dict(r) for r in csv.DictReader(f)], 'csv'
    raise SystemExit(f'catálogo não encontrado (esperado {DB} ou {CSV_PATH})')


def _int(v, d=0):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return d


def _float(v, d=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return d


def montar_indice(linhas):
    """Índice FTS5 em memória (bm25) — mesmo comportamento com .db ou .csv."""
    con = sqlite3.connect(':memory:')
    con.execute('CREATE VIRTUAL TABLE idx USING fts5(slug UNINDEXED, nome, cat, desc, tags)')
    dados = []
    for r in linhas:
        dados.append((r['slug'],
                      _norm(r.get('nome')),
                      _norm(r.get('categoria')),
                      _norm(r.get('descricao')),
                      _norm(' '.join(filter(None, [r.get('tags'), r.get('notas')])))))
    con.executemany('INSERT INTO idx VALUES (?,?,?,?,?)', dados)
    return con, {r['slug']: r for r in linhas}


def _consulta(termos):
    partes = []
    for t in termos:
        if (len(t) >= 3 or t in SHORT_OK) and t not in STOP:
            partes.append(f'{t}*')
    return ' OR '.join(partes)


def expandir(descricao):
    base = [t for t in _norm(descricao).split()
            if t not in STOP and (len(t) > 2 or t in SHORT_OK)]
    exp = []
    for t in base:
        exp.append(t)
        if t in SINONIMOS:
            exp.extend(SINONIMOS[t].split())
    # também procura sinônimos por prefixo (ex.: 'notificacoes' -> 'notificacao')
    for chave in SINONIMOS:
        if any(t.startswith(chave[:6]) and len(chave) > 5 for t in base):
            exp.extend(SINONIMOS[chave].split())
    vistos, saida = set(), []
    for t in exp:
        if t not in vistos:
            vistos.add(t)
            saida.append(t)
    return saida


def _pontuar(r, bm25):
    """bm25 (menor é melhor) + sinais de qualidade e relevância ao perfil."""
    p = -bm25
    p += _int(r.get('confianca')) * 0.7
    p += min(_int(r.get('health')), 100) / 100 * 1.2
    p += 1.5 if _int(r.get('destaque')) else 0
    p += min(_int(r.get('prioridade')) / 60, 1.0) * 3.0   # curadoria manual manda mais
    p += 0.6 if r.get('auth_tipo') == 'livre' else 0
    p += min(_int(r.get('popularidade')) / 1000, 1.0)
    if r.get('flag') == 'MORTA':
        p -= 6
    elif r.get('flag') in ('INSTAVEL', 'BLOQUEADA', 'URL_BASE'):
        p -= 2
    elif r.get('flag') == 'SEM_CHECK':
        p -= 1
    return p


def _fmt(r, nota=None):
    return {
        'slug': r['slug'],
        'nome': r.get('nome'),
        'categoria': r.get('categoria'),
        'o_que_faz': (r.get('descricao') or '')[:300],
        'url': r.get('url'),
        'auth': r.get('auth_tipo'),
        'flag': r.get('flag'),
        'aviso': FLAGS_AVISO.get(r.get('flag'), ''),
        'http_status': _int(r.get('http_status')),
        'health': _int(r.get('health')),
        'confianca': _int(r.get('confianca')),
        'popularidade': _int(r.get('popularidade')),
        'destaque': bool(_int(r.get('destaque'))),
        'nota': r.get('notas') or '',
        'por_que': nota or r.get('motivo_destaque') or '',
    }


def buscar(descricao, categoria=None, sem_chave=False, limite=12,
           incluir_nao_verificadas=True, so_vivas=False, preferir=None,
           incluir_projetos=False):
    """Busca textual no catálogo. Retorna lista de dicts ordenada por utilidade."""
    linhas, fonte = carregar()
    con, por_slug = montar_indice(linhas)
    termos = expandir(descricao)
    q = _consulta(termos)
    if not q:
        return []

    sql = ('SELECT slug, bm25(idx, 0.0, 10.0, 4.0, 2.0, 3.0) AS bm FROM idx '
           'WHERE idx MATCH ? LIMIT 400')
    try:
        achados = con.execute(sql, (q,)).fetchall()
    except sqlite3.OperationalError:
        return []

    out = []
    for slug, bm in achados:
        r = por_slug.get(slug)
        if not r:
            continue
        if categoria and _norm(categoria) not in _norm(r.get('categoria')):
            continue
        if not incluir_projetos and r.get('categoria') == 'Projetos & Ferramentas':
            continue        # projetos/ferramentas ficam fora da sugestão de API
        if sem_chave and r.get('auth_tipo') not in ('livre', 'user-agent'):
            continue
        if so_vivas and r.get('flag') not in FLAGS_OK:
            continue
        if not incluir_nao_verificadas and r.get('flag') not in FLAGS_OK:
            continue
        item = _fmt(r)
        item['_p'] = _pontuar(r, bm)
        if preferir and r.get('categoria') in preferir:
            item['_p'] += 4.0        # categoria certa para a necessidade
        item['_p'] = round(item['_p'], 2)
        out.append(item)

    out.sort(key=lambda x: (-x['_p'], -x['confianca']))
    for i in out:
        i.pop('_p', None)
    return out[:limite]


# necessidades que não fazem sentido juntas (evita bloco de ruído)
CONFLITOS = {
    'produtos e preços': ('contratações públicas', 'CNPJ e empresas', 'dados do IBGE e censo'),
    'cripto': ('contratações públicas',),
    'filmes e séries': ('contratações públicas',),
}


def sugerir(descricao, necessidades=None, maximo=5):
    """Agrupa a sugestão por necessidade da aplicação: melhor opção + alternativas."""
    if necessidades:
        nomes = [n for n in necessidades if n in NECESSIDADES]
    else:
        nomes = [n for n, (rx, _t, _c) in NECESSIDADES.items()
                 if re.search(rx, descricao, re.I)]
    if not nomes:
        nomes = ['dados abertos', 'automação e webhook', 'IA e LLM']
    for n, conflita in CONFLITOS.items():
        if n in nomes and any(c in nomes for c in conflita):
            nomes.remove(n)

    blocos, ja_usadas = [], set()
    for nome in nomes[:maximo]:
        _rx, termos, cats = NECESSIDADES[nome]
        # busca só com os termos da necessidade (a descrição inteira poluía o ranking)
        cands = buscar(termos, limite=10, preferir=cats)
        disp = [c for c in cands if c['slug'] not in ja_usadas]
        if not disp:
            continue
        principal = disp[0]
        if principal['flag'] not in FLAGS_OK:      # 1ª escolha doente: prefere uma viva próxima
            viva = next((c for c in disp[:4] if c['flag'] in FLAGS_OK), None)
            if viva:
                principal = viva
        ja_usadas.add(principal['slug'])
        alts = [c for c in cands if c['slug'] != principal['slug']][:2]
        evitar = [c for c in cands if c['slug'] != principal['slug']
                  and c['flag'] in ('MORTA', 'INSTAVEL')][:1]
        blocos.append({'necessidade': nome, 'api': principal,
                       'alternativas': alts, 'evitar': evitar})
    return blocos


def verificar_ao_vivo(itens, n=5, timeout=5):
    """Testa as N primeiras agora (1 requisição cada) e anota o resultado."""
    import concurrent.futures
    import urllib.request
    import urllib.error

    UA = ('Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) '
          'Chrome/126.0 Safari/537.36')
    alvos = [i for i in itens[:n] if i.get('url')]
    if not alvos:
        return itens

    def check(url):
        req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': '*/*',
                                                  'Range': 'bytes=0-2048'})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.status
        except urllib.error.HTTPError as e:
            return e.code
        except Exception:
            return 0

    with concurrent.futures.ThreadPoolExecutor(max_workers=len(alvos)) as ex:
        codigos = dict(zip([a['url'] for a in alvos], ex.map(check, [a['url'] for a in alvos])))
    for a in alvos:
        c = codigos.get(a['url'], 0)
        a['http_agora'] = c
        a['respondeu_agora'] = bool(c) and c < 500
        if 200 <= c < 400:
            a['aviso'] = (a.get('aviso') or '') + ('' if a.get('flag') in FLAGS_OK
                                                   else ' — respondeu 200 agora')
    return itens


def detalhe(slug):
    linhas, fonte = carregar()
    r = next((x for x in linhas if x['slug'] == slug), None)
    if not r:
        cands = [x for x in linhas if slug in x['slug'] or _norm(slug) in _norm(x.get('nome'))]
        if not cands:
            return {'erro': f'{slug} não encontrado'}
        r = cands[0]
    d = _fmt(r)
    d['descricao_completa'] = r.get('descricao')
    d['reliability'] = _int(r.get('reliability'))
    d['latency_ms'] = _int(r.get('latency_ms'))
    d['primeira_vez'] = r.get('primeira_vez')
    d['ultima_vez'] = r.get('ultima_vez')
    d['falhas_seguidas'] = _int(r.get('falhas_seguidas'))
    if fonte == 'db':
        con = sqlite3.connect(DB)
        con.row_factory = sqlite3.Row
        d['historico'] = [dict(x) for x in con.execute(
            'SELECT campo, valor_antigo, valor_novo, detectado_em FROM historico '
            'WHERE slug=? ORDER BY id DESC LIMIT 8', (r['slug'],))]
        d['ultimas_checagens'] = [dict(x) for x in con.execute(
            'SELECT http_status, verificado_em FROM checagens WHERE slug=? '
            'ORDER BY id DESC LIMIT 5', (r['slug'],))]
        con.close()
    return d


def estatisticas():
    linhas, fonte = carregar()
    cats, flags = {}, {}
    for r in linhas:
        cats[r.get('categoria') or '—'] = cats.get(r.get('categoria') or '—', 0) + 1
        flags[r.get('flag') or '—'] = flags.get(r.get('flag') or '—', 0) + 1
    vivas = sum(1 for r in linhas if r.get('flag') in FLAGS_OK)
    confiaveis = sum(1 for r in linhas if _int(r.get('confianca')) >= 4 and r.get('flag') in FLAGS_OK)
    sem_chave = sum(1 for r in linhas if r.get('auth_tipo') == 'livre' and r.get('flag') in FLAGS_OK)
    return {
        'fonte': fonte,
        'total': len(linhas),
        'vivas': vivas,
        'confiaveis': confiaveis,
        'vivas_sem_chave': sem_chave,
        'por_categoria': dict(sorted(cats.items(), key=lambda kv: -kv[1])),
        'por_flag': dict(sorted(flags.items(), key=lambda kv: -kv[1])),
        'verificadas_http': sum(1 for r in linhas if _int(r.get('http_status')) > 0),
    }


# ---------------------------------------------------------------- snippets
# Chamadas reais, testadas, para as APIs mais recomendadas. Renderizadas em
# Python (requests) e curl a partir da mesma definição — sem duplicar texto.
SNIPPETS = {
    'brasilapi.com.br': dict(
        metodo='GET', url='https://brasilapi.com.br/api/cep/v2/01001000',
        nota='CEP 01001000 (Praça da Sé/SP). Troque pelo CEP desejado; '
             'cnpj: /api/cnpj/v1/19131243000197; feriados: /api/feriados/v1/2027.'),
    'viacep.com.br': dict(
        metodo='GET', url='https://viacep.com.br/ws/01001000/json/',
        nota='Aceita /json/, /xml/ e /pint/; busca por logradouro: '
             '/ws/MG/Ponte%20Nova/Rua%20Sao%20Jose/json/'),
    'api.open-meteo.com': dict(
        metodo='GET',
        url='https://api.open-meteo.com/v1/forecast?latitude=-20.4164&longitude=-42.9086'
            '&daily=precipitation_sum,temperature_2m_max,temperature_2m_min'
            '&timezone=America%2FSao_Paulo&forecast_days=7',
        nota='Ponte Nova/MG, 7 dias. hourly=precipitation para alerta de chuva por hora.'),
    'docs.awesomeapi.com.br': dict(
        metodo='GET', url='https://economia.awesomeapi.com.br/json/last/USD-BRL,EUR-BRL,BTC-BRL',
        nota='Câmbio BRL sem chave. /json/last/USD-BRL retorna bid/ask e timestamp.'),
    'pncp.gov.br': dict(
        metodo='GET',
        url='https://pncp.gov.br/api/consulta/v1/contratacoes/publicacao'
            '?dataInicial=20261201&dataFinal=20261207&codigoModalidadeContratacao=6&pagina=1',
        nota='Contratações publicadas na semana. codigoModalidadeContratacao: 6=pregão '
             'eletrônico, 8=dispensa. Paginação por pagina=1,2,3...'),
    'publica.cnpj.ws': dict(
        metodo='GET', url='https://publica.cnpj.ws/cnpj/19131243000197',
        nota='CNPJ da USP como exemplo. Retorna sócios, CNAE e situação cadastral.'),
    'servicodados.ibge.gov.br': dict(
        metodo='GET', url='https://servicodados.ibge.gov.br/api/v1/localidades/municipios/3152105',
        nota='Município de Ponte Nova/MG (código IBGE 3152105). /estados, /mesorregioes e /municipios?orderBy=nome '
             'também disponíveis; agregados ficam em /api/v3/agregados.'),
    'api.qrserver.com': dict(
        metodo='GET', modo='bytes',
        url='https://api.qrserver.com/v1/create-qr-code/?data=IFMG-Ponte-Nova&size=300x300',
        nota='Resposta é image/png — salve os bytes, não faça json().'),
    'musicbrainz.org': dict(
        metodo='GET', url='https://musicbrainz.org/ws/2/artist?query=nirvana&fmt=json&limit=3',
        headers={'User-Agent': 'apis-catalog/1.0 (lucianovilasboas@gmail.com)'},
        nota='Exige User-Agent identificando a aplicação e máx. 1 req/s. Pode responder 200 com '
             '{"error": "The MusicBrainz web server is currently busy"} — valide o corpo.'),
    'api.crossref.org': dict(
        metodo='GET', url='https://api.crossref.org/works/10.1038/nature12373',
        nota='Metadados por DOI. Para busca: /works?query.bibliographic=...&rows=5'),
    'info.arxiv.org': dict(
        metodo='GET', modo='text',
        url='http://export.arxiv.org/api/query?search_query=all:transformer&max_results=3',
        nota='Resposta em Atom/XML, não JSON.'),
    'openlibrary.org': dict(
        metodo='GET', url='https://openlibrary.org/isbn/9780140328721.json',
        nota='Capa: https://covers.openlibrary.org/b/isbn/9780140328721-M.jpg'),
    'frankfurter.dev': dict(
        metodo='GET', url='https://api.frankfurter.app/latest?from=USD&to=BRL',
        nota='Câmbio do BCE (referência diária), sem chave.'),
    'ip-api.com': dict(
        metodo='GET', url='http://ip-api.com/json/8.8.8.8?fields=status,country,city,isp,query',
        nota='Plano livre é HTTP (não HTTPS) e 45 req/min.'),
    'nominatim.openstreetmap.org': dict(
        metodo='GET', url='https://nominatim.openstreetmap.org/search?q=Ponte+Nova,MG&format=json&limit=1',
        headers={'User-Agent': 'apis-catalog/1.0 (lucianovilasboas@gmail.com)'},
        nota='Exige User-Agent próprio e máx. 1 req/s.'),
    'ntfy.sh': dict(
        metodo='POST', url='https://ntfy.sh/hermes-alerta-teste',
        corpo='Alerta de teste do catálogo',
        headers={'Title': 'Teste do catálogo', 'Tags': 'white_check_mark'},
        nota='POST no tópico; assine o mesmo tópico no app. Self-host troca o host.'),
    'api.zerotier.com': dict(
        metodo='GET', url='https://api.zerotier.com/api/v1/status',
        headers={'Authorization': 'token SEU_TOKEN'},
        nota='Crie o token no painel; use variável de ambiente.'),
}


def _snippet_def(slug, api=None):
    """Definição da chamada: template curado ou esqueleto a partir da URL."""
    d = SNIPPETS.get(slug)
    if d:
        return dict(d, tipo='testado')
    url = (api or {}).get('url') or ''
    auth = (api or {}).get('auth')
    headers = {}
    if auth in ('chave', 'oauth'):
        headers = {'Authorization': 'Bearer SEU_TOKEN'}
    return dict(metodo='GET', url=url or 'https://exemplo.com/api', headers=headers,
                nota='Esqueleto genérico: ajuste endpoint e autenticação conforme a documentação.',
                tipo='generico')


def gerar_snippet(slug, linguagem='python', api=None):
    """Devolve a chamada pronta (python|curl) para a API indicada."""
    d = _snippet_def(slug, api)
    metodo, url = d['metodo'], d['url']
    headers, corpo = d.get('headers') or {}, d.get('corpo')

    if linguagem == 'curl':
        partes = ['curl -s', repr(url)]
        for k, v in headers.items():
            partes += ['-H', repr(f'{k}: {v}')]
        if corpo:
            partes += ['-d', repr(corpo)]
        codigo = ' '.join(partes) + ' | head -c 600'
    else:
        h = 'headers=HEADERS, ' if headers else ''
        pre = 'HEADERS = ' + repr(headers) + '\n\n' if headers else ''
        if corpo:
            chamada = f"requests.post(URL, data={corpo!r}, {h}timeout=15)"
        else:
            chamada = f"requests.{metodo.lower()}(URL, {h}timeout=15)"
        modo = d.get('modo', 'json')
        final = {'json': 'print(r.json())',
                 'text': 'print(r.text[:500])',
                 'bytes': "open('/tmp/resposta.bin','wb').write(r.content); "
                          "print('bytes:', len(r.content), r.headers.get('content-type'))"}[modo]
        codigo = (f"import requests\n\n"
                  f"URL = {url!r}\n{pre}"
                  f"r = {chamada}\n"
                  f"r.raise_for_status()\n"
                  f"{final}\n")

    return {'slug': slug, 'linguagem': linguagem, 'tipo': d['tipo'],
            'metodo': metodo, 'url': url, 'nota': d.get('nota', ''), 'codigo': codigo}


def gerar_bruno(slug, api=None, nome=None):
    """Coleção Bruno (.bru) com a requisição da API."""
    d = _snippet_def(slug, api)
    titulo = nome or slug
    hdr = ''.join(f'  {k.lower()}: {v}\n' for k, v in (d.get('headers') or {}).items())
    corpo = f"\nbody:text\n  {d['corpo']}\n" if d.get('corpo') else ''
    return (f"meta {{\n  name: {titulo}\n  type: http\n  seq: 1\n}}\n\n"
            f"{d['metodo'].lower()} {{\n  url: {d['url']}\n  body: {'text' if d.get('corpo') else 'none'}\n"
            f"  auth: none\n}}\n" + (f"\nheaders {{\n{hdr}}}\n" if hdr else '') + corpo)



# ---------------------------------------------------------------- CLI
def _imprimir_busca(itens):
    if not itens:
        print('Nenhuma API encontrada no catálogo para essa descrição.')
        return
    for i, a in enumerate(itens, 1):
        marca = '⭐' if a['destaque'] else ' '
        print(f"{i:>2}.{marca} {a['nome']}  [{a['categoria']}]")
        agora = f" | agora: http {a['http_agora']}" if a.get('http_agora') is not None else ''
        print(f"     auth: {a['auth']} | flag: {a['flag']} {('(' + a['aviso'] + ')') if a['aviso'] else ''}{agora}")
        print(f"     {a['o_que_faz'][:160]}")
        if a['nota']:
            print(f"     uso: {a['nota'][:150]}")
        print(f"     {a['url']}")


def _imprimir_sugestao(blocos):
    if not blocos:
        print('Nada no catálogo cobre essa descrição — vale buscar fonte externa.')
        return
    for b in blocos:
        a = b['api']
        print(f"\n## {b['necessidade']}")
        agora = f", http {a['http_agora']} agora" if a.get('http_agora') is not None else ''
        print(f"→ {a['nome']} (auth: {a['auth']}, flag: {a['flag']}{agora})")
        print(f"  {a['o_que_faz'][:170]}")
        if a['nota']:
            print(f"  por quê: {a['nota'][:150]}")
        print(f"  {a['url']}")
        for alt in b['alternativas']:
            print(f"  alt: {alt['nome']} ({alt['auth']}, {alt['flag']}) — {alt['o_que_faz'][:80]}")
        for ev in b['evitar']:
            print(f"  evitar: {ev['nome']} — {ev['aviso'] or ev['flag']}")


def main():
    ap = argparse.ArgumentParser(description='Busca APIs prontas no catálogo.')
    sub = ap.add_subparsers(dest='cmd', required=True)

    b = sub.add_parser('buscar')
    b.add_argument('descricao')
    b.add_argument('--categoria')
    b.add_argument('--sem-chave', action='store_true')
    b.add_argument('--limite', type=int, default=12)
    b.add_argument('--so-vivas', action='store_true')
    b.add_argument('--verificar', action='store_true')
    b.add_argument('--incluir-projetos', action='store_true')
    b.add_argument('--json', action='store_true')

    s = sub.add_parser('sugerir')
    s.add_argument('descricao')
    s.add_argument('--necessidades', nargs='*')
    s.add_argument('--maximo', type=int, default=5)
    s.add_argument('--verificar', action='store_true')
    s.add_argument('--json', action='store_true')

    d = sub.add_parser('detalhe')
    d.add_argument('slug')
    d.add_argument('--json', action='store_true')

    sp = sub.add_parser('snippet', help='chamada pronta (python/curl) para uma API')
    sp.add_argument('slug')
    sp.add_argument('--linguagem', choices=['python', 'curl'], default='python')
    sp.add_argument('--bruno', metavar='DIR', help='grava um arquivo .bru nesse diretório')
    sp.add_argument('--json', action='store_true')

    st = sub.add_parser('stats')
    st.add_argument('--json', action='store_true')

    args = ap.parse_args()
    if args.cmd == 'buscar':
        itens = buscar(args.descricao, categoria=args.categoria, sem_chave=args.sem_chave,
                       limite=args.limite, so_vivas=args.so_vivas,
                       incluir_projetos=args.incluir_projetos)
        if args.verificar:
            itens = verificar_ao_vivo(itens)
        print(json.dumps(itens, ensure_ascii=False, indent=1) if args.json else '', end='')
        if not args.json:
            _imprimir_busca(itens)
    elif args.cmd == 'sugerir':
        blocos = sugerir(args.descricao, necessidades=args.necessidades, maximo=args.maximo)
        if args.verificar:
            for b in blocos:
                verificar_ao_vivo([b['api']] + b['alternativas'])
        print(json.dumps(blocos, ensure_ascii=False, indent=1) if args.json else '', end='')
        if not args.json:
            _imprimir_sugestao(blocos)
    elif args.cmd == 'snippet':
        s = gerar_snippet(args.slug, args.linguagem, api=detalhe(args.slug))
        if args.bruno:
            os.makedirs(args.bruno, exist_ok=True)
            nome = detalhe(args.slug).get('nome') or args.slug
            arq = os.path.join(args.bruno, re.sub(r'[^a-z0-9]+', '-', args.slug.lower()) + '.bru')
            open(arq, 'w', encoding='utf-8').write(gerar_bruno(args.slug, nome=nome))
            s['bruno'] = arq
        if args.json:
            print(json.dumps(s, ensure_ascii=False, indent=1))
        else:
            print(s['codigo'])
            if s['nota']:
                print(f"\n# {s['nota']}")
            if s.get('bruno'):
                print(f"# arquivo Bruno: {s['bruno']}")
    elif args.cmd == 'detalhe':
        d_ = detalhe(args.slug)
        print(json.dumps(d_, ensure_ascii=False, indent=1) if args.json else _imprimir_ficha(d_))
    else:
        e = estatisticas()
        print(json.dumps(e, ensure_ascii=False, indent=1))


def _imprimir_ficha(d):
    if 'erro' in d:
        return d['erro']
    linhas = [f"{d['nome']} [{d['categoria']}]",
              f"auth: {d['auth']} | flag: {d['flag']} {d['aviso']}",
              f"health {d['health']} · confiabilidade {d['reliability']} · "
              f"latência {d['latency_ms']}ms · popularidade {d['popularidade']}",
              f"http: {d['http_status']} · falhas seguidas: {d['falhas_seguidas']}",
              f"descrição: {d['descricao_completa']}",
              f"url: {d['url']}"]
    if d.get('nota'):
        linhas.append(f"uso sugerido: {d['nota']}")
    for h in d.get('historico', [])[:5]:
        linhas.append(f"mudou {h['detectado_em'][:10]}: {h['campo']} "
                      f"{str(h['valor_antigo'])[:40]} → {str(h['valor_novo'])[:40]}")
    return '\n'.join(linhas)


if __name__ == '__main__':
    main()
