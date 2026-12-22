#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
extrair_links_whatsapp.py — passo 1 do fluxo de descoberta por WhatsApp.

Lê o chat.txt de uma exportação do WhatsApp e produz um JSONL com os links,
classificados por tipo, mais o texto da mensagem onde apareceram (evidência).

    python3 scripts/extrair_links_whatsapp.py chat.txt -o links.jsonl
    python3 scripts/extrair_links_whatsapp.py chat.txt --tipo instagram --dominios

O passo 2 (ler legenda de cada post/vídeo e achar menções a APIs) é feito com o
navegador logado; o passo 3 é `importar_descobertas.py` + `sync_catalog.py`.
"""
import argparse
import collections
import json
import re
import sys

URL = re.compile(r'https?://[^\s<>"\)\]]+')
MSG = re.compile(r'^\[\d{1,2}/\d{1,2}/\d{2}, [^\]]+\]\s*([^:]{1,40}):\s?')

TIPOS = [
    ('instagram', re.compile(r'instagram\.com', re.I)),
    ('youtube', re.compile(r'(youtu\.be|youtube\.com)', re.I)),
    ('tiktok', re.compile(r'tiktok\.com', re.I)),
    ('linkedin', re.compile(r'linkedin\.com', re.I)),
    ('encurtador', re.compile(r'(share\.google|bit\.ly|t\.co)', re.I)),
    ('gov', re.compile(r'\.(gov|gov\.br|edu\.br|jus\.br)(/|$)', re.I)),
]


def tipo(url):
    for nome, rx in TIPOS:
        if rx.search(url):
            return nome
    return 'outro'


def dominio(url):
    try:
        d = url.split('//', 1)[1].split('/', 1)[0].lower()
        return d[4:] if d.startswith('www.') else d
    except Exception:
        return ''


def chave(url):
    """Identificador do conteúdo, para juntar o mesmo post compartilhado várias vezes."""
    m = re.search(r'instagram\.com/(?:reel|reels|p|tv)/([A-Za-z0-9_-]+)', url)
    if m:
        return f'ig:{m.group(1)}'
    m = re.search(r'(?:youtu\.be/|youtube\.com/(?:watch\?v=|shorts/))([A-Za-z0-9_-]{6,})', url)
    if m:
        return f'yt:{m.group(1)}'
    return url


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('chat')
    ap.add_argument('-o', '--saida')
    ap.add_argument('--tipo', help='filtra por tipo (instagram, youtube, ...)')
    ap.add_argument('--dominios', action='store_true', help='só o resumo por domínio')
    args = ap.parse_args()

    blocos, atual = [], None
    for linha in open(args.chat, encoding='utf-8', errors='replace'):
        m = MSG.match(linha)
        if m:
            if atual:
                blocos.append(atual)
            atual = {'autor': m.group(1), 'texto': linha[m.end():]}
        elif atual is not None:
            atual['texto'] += linha
    if atual:
        blocos.append(atual)

    recs, vistos = [], {}
    for b in blocos:
        for m in URL.finditer(b['texto']):
            url = m.group(0).rstrip('.,;:!?…"\'')
            k = chave(url)
            if k in vistos:
                vistos[k]['vezes'] += 1
                continue
            rec = {'url': url, 'chave': k, 'tipo': tipo(url), 'dominio': dominio(url),
                   'contexto': b['texto'].strip()[:400], 'autor': b['autor'], 'vezes': 1}
            vistos[k] = rec
            recs.append(rec)

    if args.dominios:
        c = collections.Counter(r['dominio'] for r in recs)
        for d, n in c.most_common():
            print(f'{n:>4}  {d}')
        print(f'\n{len(recs)} conteúdos únicos')
        return 0

    if args.tipo:
        recs = [r for r in recs if r['tipo'] == args.tipo]

    if args.saida:
        with open(args.saida, 'w', encoding='utf-8') as f:
            for r in recs:
                f.write(json.dumps(r, ensure_ascii=False) + '\n')
        print(f'{len(recs)} registros em {args.saida}')
    else:
        for r in recs:
            print(f"[{r['tipo']:<9}] {r['url'][:90]}")
            if r['contexto'][:60]:
                print(f"           {r['contexto'][:100]}")
    print(collections.Counter(r['tipo'] for r in recs).most_common())
    return 0


if __name__ == '__main__':
    sys.exit(main())
