-- Esquema do catálogo de APIs (SQLite 3)
-- Gerado/atualizado por scripts/sync_catalog.py

PRAGMA journal_mode = WAL;

CREATE TABLE IF NOT EXISTS apis (
    id                INTEGER PRIMARY KEY,
    slug              TEXT NOT NULL UNIQUE,   -- domínio normalizado; chave lógica
    nome              TEXT NOT NULL,
    categoria         TEXT NOT NULL,          -- taxonomia PT-BR (curadoria)
    categoria_origem  TEXT,                   -- categoria da fonte (public-apis/freepublicapis)
    descricao         TEXT,
    url               TEXT,
    dominio           TEXT,
    auth_raw          TEXT,                   -- campo auth como veio da fonte
    auth_tipo         TEXT,                   -- livre | chave | oauth | user-agent | outra | desconhecida
    https             TEXT,
    cors              TEXT,
    health            INTEGER DEFAULT 0,      -- 0-100 (freepublicapis)
    reliability       INTEGER DEFAULT 0,      -- 0-100
    latency_ms        INTEGER DEFAULT 0,
    popularidade      INTEGER DEFAULT 0,
    dead_count        INTEGER DEFAULT 0,
    origem            TEXT,                   -- publicapis | freepublicapis
    curada_origem     TEXT,                   -- apipheny (se está na lista curada)
    flag              TEXT,                   -- VERIFICADA|NOVA|MUDOU|INSTAVEL|MORTA|SEM_CHECK|SUMIDA
    http_status       INTEGER DEFAULT 0,      -- último health-check ao vivo
    last_checked      TEXT,
    destaque          INTEGER DEFAULT 0,      -- 1 = entrou no top curado
    score             REAL DEFAULT 0,         -- relevância ao perfil + qualidade
    prioridade        INTEGER DEFAULT 0,      -- >0 = curadoria manual (sempre destaque)
    confianca         INTEGER DEFAULT 0,      -- 0-8: uso real + curadoria da fonte (anti-spam)
    falhas_seguidas   INTEGER DEFAULT 0,      -- health-checks consecutivos sem resposta
    motivo_destaque   TEXT,                   -- por que foi destacada
    tags              TEXT,
    notas             TEXT,                   -- anotações manuais (preservadas entre syncs)
    primeira_vez      TEXT,                   -- YYYY-MM-DD
    ultima_vez        TEXT,                   -- último sync em que apareceu
    mudou_em          TEXT,
    ultima_alteracao  TEXT
);

CREATE INDEX IF NOT EXISTS idx_apis_categoria ON apis(categoria);
CREATE INDEX IF NOT EXISTS idx_apis_flag      ON apis(flag);
CREATE INDEX IF NOT EXISTS idx_apis_destaque  ON apis(destaque);
CREATE INDEX IF NOT EXISTS idx_apis_score     ON apis(score DESC);

-- cada mudança detectada entre duas sincronizações
CREATE TABLE IF NOT EXISTS historico (
    id            INTEGER PRIMARY KEY,
    slug          TEXT NOT NULL,
    campo         TEXT NOT NULL,
    valor_antigo  TEXT,
    valor_novo    TEXT,
    detectado_em  TEXT NOT NULL,
    tipo          TEXT,          -- mudanca | novidade | nota
    FOREIGN KEY (slug) REFERENCES apis(slug)
);

CREATE INDEX IF NOT EXISTS idx_hist_slug ON historico(slug);
CREATE INDEX IF NOT EXISTS idx_hist_data ON historico(detectado_em);

-- histórico de health-checks (1 linha por URL testada); base para uptime
CREATE TABLE IF NOT EXISTS checagens (
    id           INTEGER PRIMARY KEY,
    slug         TEXT NOT NULL,
    http_status  INTEGER,
    verificado_em TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_check_slug ON checagens(slug);
CREATE INDEX IF NOT EXISTS idx_check_data ON checagens(verificado_em);

-- uma linha por execução de sincronização
CREATE TABLE IF NOT EXISTS varreduras (
    id           INTEGER PRIMARY KEY,
    data         TEXT NOT NULL,
    fontes       TEXT,          -- JSON {fonte: n}
    total_fonte  INTEGER,
    total_banco  INTEGER,
    novas        INTEGER,
    alteracoes   INTEGER
);

-- consultas úteis
-- destaques livres e saudáveis:
--   SELECT nome, categoria, url FROM apis
--   WHERE destaque=1 AND auth_tipo='livre' AND flag IN ('VERIFICADA','NOVA') ORDER BY score DESC;
-- o que mudou essa semana:
--   SELECT slug, campo, valor_antigo, valor_novo FROM historico
--   WHERE detectado_em >= date('now','-7 day') ORDER BY id DESC;
