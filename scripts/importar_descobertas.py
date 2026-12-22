#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
importar_descobertas.py — valida e grava leads de API achados fora das listas
(WhatsApp, vídeos, artigos) em data/descobertas/<fonte>-<data>.jsonl.

O sync_catalog.py lê esses arquivos e incorpora ao catálogo com a origem certa,
preservando histórico (primeira_vez, historico de mudanças, checagens).

Entrada: JSONL com campos {nome, url, categoria?, auth_tipo?, descricao?, evidencia?}
Uso:
    python3 scripts/importar_descobertas.py leads.jsonl --fonte whatsapp
    python3 scripts/importar_descobertas.py leads.jsonl --fonte whatsapp --dry-run
"""
import argparse
import json
import os
import re
import sys
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEST = os.path.join(ROOT, 'data', 'descobertas')
CSV = os.path.join(ROOT, 'data', 'apis.csv')

# URLs que não são API: rede social, vídeo, encurtador, imagem
LIXO = re.compile(r'(instagram\.com|youtube\.com|youtu\.be|tiktok\.com|facebook\.com|'
                  r'twitter\.com|x\.com|linkedin\.com|share\.google|bit\.ly|'
                  r'makerworld\.com|drive\.google\.com|wa\.me)', re.I)
# sinal de que o link é API/docs
SINAL_API = re.compile(r'(/api\b|api\.|/v\d+/|developer|developers|docs?\.|swagger|'
                       r'openapi|rapidapi|/graphql|rest)', re.I)


def dominio(url):
    try:
        d = url.split('//', 1)[1].split('/', 1)[0].lower()
        return d[4:] if d.startswith('www.') else d
    except Exception:
        return ''


def slug_de(url):
    """Identidade do lead: domínio, ou dono/repo quando é forja de código."""
    dom = dominio(url)
    if dom in ('github.com', 'gitlab.com', 'codeberg.org'):
        partes = [p for p in url.split('//', 1)[1].split('/', 1)[1].split('/') if p]
        if len(partes) >= 2:
            return f'{dom}/{partes[0]}/{partes[1]}'.lower()
    return dom


def existentes():
    doms = set()
    if os.path.isdir(DEST):
        for f in os.listdir(DEST):
            if f.endswith('.jsonl'):
                for linha in open(os.path.join(DEST, f), encoding='utf-8'):
                    try:
                        doms.add(dominio(json.loads(linha).get('url', '')))
                    except Exception:
                        pass
    if os.path.exists(CSV):
        import csv as _csv
        with open(CSV, encoding='utf-8') as f:
            doms.update(r['dominio'] for r in _csv.DictReader(f))
    return doms


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('entrada')
    ap.add_argument('--fonte', default='whatsapp')
    ap.add_argument('--categoria', default='Projetos & Ferramentas',
                    help='categoria aplicada a links que não são endpoint de API')
    ap.add_argument('--dry-run', action='store_true')
    args = ap.parse_args()

    ja = existentes()
    aceitos, recusados = [], []
    vistos = set()
    for i, linha in enumerate(open(args.entrada, encoding='utf-8')):
        linha = linha.strip()
        if not linha:
            continue
        try:
            r = json.loads(linha)
        except json.JSONDecodeError:
            recusados.append((i + 1, 'json inválido', linha[:60]))
            continue
        url = (r.get('url') or '').strip()
        dom = slug_de(url)
        if not url.startswith('http') or not dom:
            recusados.append((i + 1, 'url inválida', url[:60]))
            continue
        if LIXO.search(dom):
            recusados.append((i + 1, 'não é API (rede social/vídeo)', dom))
            continue
        if dom in ja or dom in vistos:
            recusados.append((i + 1, 'já catalogada', dom))
            continue
        r['url'] = url
        r.setdefault('nome', dom)
        r.setdefault('fonte', args.fonte)
        r.setdefault('coletado_em', date.today().isoformat())
        # endpoint de API ou projeto/ferramenta? Projeto vai para categoria separada.
        r['sinal_api'] = bool(SINAL_API.search(url))
        r['tipo'] = 'api' if r['sinal_api'] else 'projeto'
        if r['tipo'] == 'projeto':
            r.setdefault('categoria', args.categoria)
        aceitos.append(r)
        vistos.add(dom)

    print(f'aceitos: {len(aceitos)} · recusados: {len(recusados)}')
    for idx, motivo, ref in recusados[:15]:
        print(f'  - linha {idx}: {motivo} ({ref})')
    apis = [r for r in aceitos if r['tipo'] == 'api']
    projs = [r for r in aceitos if r['tipo'] == 'projeto']
    print(f'  {len(apis)} como API · {len(projs)} como projeto/ferramenta '
          f'(categoria "{args.categoria}")')

    if args.dry_run or not aceitos:
        return 0

    os.makedirs(DEST, exist_ok=True)
    destino = os.path.join(DEST, f'{args.fonte}-{date.today().isoformat()}.jsonl')
    with open(destino, 'a', encoding='utf-8') as f:
        for r in aceitos:
            f.write(json.dumps(r, ensure_ascii=False) + '\n')
    print(f'gravado em {destino}')
    print('agora rode: python3 scripts/sync_catalog.py --check --push')
    return 0


if __name__ == '__main__':
    sys.exit(main())
