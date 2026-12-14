PRAGMA journal_mode=WAL;
BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS control(id INTEGER PRIMARY KEY CHECK(id=1), emergency INTEGER NOT NULL, revision INTEGER NOT NULL, epoch INTEGER NOT NULL);
INSERT OR IGNORE INTO control VALUES(1,0,0,0);
CREATE TABLE IF NOT EXISTS projects(
 id TEXT PRIMARY KEY, created_at TEXT, updated_at TEXT, name TEXT NOT NULL, goal TEXT NOT NULL,
 instructions TEXT NOT NULL, archived INTEGER DEFAULT 0 CHECK(archived IN (0,1)));
CREATE TABLE IF NOT EXISTS documents(
 id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects, created_at TEXT, name TEXT,
 size INTEGER, sha256 TEXT, source TEXT, text TEXT NOT NULL, data BLOB NOT NULL,
 UNIQUE(project_id,sha256), UNIQUE(project_id,id));
CREATE VIRTUAL TABLE IF NOT EXISTS chunks USING fts5(project_id UNINDEXED,document_id UNINDEXED,position UNINDEXED,body, tokenize='unicode61 remove_diacritics 2');
CREATE TABLE IF NOT EXISTS operations(
 id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects, created_at TEXT, updated_at TEXT, goal TEXT, kind TEXT,
 criteria TEXT, authorized INTEGER, status TEXT CHECK(status IN ('queued','running','paused','cancelled','failed','completed')),
 steps TEXT, document_ids TEXT, error TEXT DEFAULT '', summary TEXT DEFAULT '', lease TEXT, expires REAL,
 next_run REAL DEFAULT 0, attempts INTEGER DEFAULT 0, UNIQUE(project_id,id));
CREATE INDEX IF NOT EXISTS queue ON operations(status,next_run);
CREATE TABLE IF NOT EXISTS evidence(
 id TEXT PRIMARY KEY,project_id TEXT NOT NULL REFERENCES projects,created_at TEXT,title TEXT,detail TEXT,
 classification TEXT,source TEXT,confidence TEXT,severity TEXT,document_id TEXT,operation_id TEXT,tool TEXT,sha256 TEXT,
 FOREIGN KEY(project_id,document_id) REFERENCES documents(project_id,id),
 FOREIGN KEY(project_id,operation_id) REFERENCES operations(project_id,id));
CREATE UNIQUE INDEX IF NOT EXISTS evidence_scope ON evidence(project_id,id);
CREATE TABLE IF NOT EXISTS evidence_related(
 project_id TEXT NOT NULL, evidence_id TEXT NOT NULL, document_id TEXT NOT NULL,
 PRIMARY KEY(evidence_id,document_id),
 FOREIGN KEY(project_id,evidence_id) REFERENCES evidence(project_id,id),
 FOREIGN KEY(project_id,document_id) REFERENCES documents(project_id,id));
CREATE TABLE IF NOT EXISTS relations(
 id TEXT PRIMARY KEY,project_id TEXT NOT NULL REFERENCES projects,created_at TEXT,subject TEXT,predicate TEXT,object TEXT,
 document_id TEXT,operation_id TEXT,
 FOREIGN KEY(project_id,document_id) REFERENCES documents(project_id,id),
 FOREIGN KEY(project_id,operation_id) REFERENCES operations(project_id,id));
CREATE TABLE IF NOT EXISTS reports(
 id TEXT PRIMARY KEY,project_id TEXT NOT NULL REFERENCES projects,created_at TEXT,title TEXT,content TEXT,
 operation_id TEXT UNIQUE, FOREIGN KEY(project_id,operation_id) REFERENCES operations(project_id,id));
CREATE TABLE IF NOT EXISTS memory(id TEXT PRIMARY KEY,project_id TEXT NOT NULL REFERENCES projects,created_at TEXT,content TEXT);
-- Busca só dentro do projeto. O conteúdo indexado é derivado e fica no mesmo backup.
CREATE VIRTUAL TABLE IF NOT EXISTS context_fts USING fts5(
 project_id UNINDEXED,kind UNINDEXED,record_id UNINDEXED,body,tokenize='unicode61 remove_diacritics 2');
CREATE TRIGGER IF NOT EXISTS note_insert AFTER INSERT ON memory BEGIN
 INSERT INTO context_fts VALUES(new.project_id,'memory',new.id,new.content);
END;
CREATE TRIGGER IF NOT EXISTS note_delete AFTER DELETE ON memory BEGIN
 DELETE FROM context_fts WHERE project_id=old.project_id AND kind='memory' AND record_id=old.id;
END;
CREATE TRIGGER IF NOT EXISTS finding_insert AFTER INSERT ON evidence BEGIN
 INSERT INTO context_fts VALUES(new.project_id,'evidence',new.id,new.title || ' · ' || new.detail);
END;
CREATE TRIGGER IF NOT EXISTS finding_delete AFTER DELETE ON evidence BEGIN
 DELETE FROM context_fts WHERE project_id=old.project_id AND kind='evidence' AND record_id=old.id;
END;
-- Notas e achados não são editados in-place pela V1. Migração aditiva de bases anteriores.
INSERT INTO context_fts SELECT project_id,'memory',id,content FROM memory
 WHERE NOT EXISTS (SELECT 1 FROM context_fts WHERE kind='memory');
INSERT INTO context_fts SELECT project_id,'evidence',id,title || ' · ' || detail FROM evidence
 WHERE NOT EXISTS (SELECT 1 FROM context_fts WHERE kind='evidence');
CREATE TABLE IF NOT EXISTS conversations(id TEXT PRIMARY KEY,project_id TEXT NOT NULL REFERENCES projects,created_at TEXT,title TEXT, UNIQUE(project_id,id));
CREATE TABLE IF NOT EXISTS messages(
 id TEXT PRIMARY KEY,project_id TEXT NOT NULL REFERENCES projects,created_at TEXT,conversation_id TEXT NOT NULL,
 role TEXT,content TEXT,model TEXT, FOREIGN KEY(project_id,conversation_id) REFERENCES conversations(project_id,id));
CREATE UNIQUE INDEX IF NOT EXISTS message_scope ON messages(project_id,id);
CREATE TABLE IF NOT EXISTS message_sources(
 project_id TEXT NOT NULL, message_id TEXT NOT NULL, document_id TEXT NOT NULL,
 position INTEGER NOT NULL CHECK(position>=0), length INTEGER NOT NULL CHECK(length>0),
 PRIMARY KEY(message_id,document_id,position),
 FOREIGN KEY(project_id,message_id) REFERENCES messages(project_id,id),
 FOREIGN KEY(project_id,document_id) REFERENCES documents(project_id,id));
CREATE TABLE IF NOT EXISTS activity(id TEXT PRIMARY KEY,project_id TEXT REFERENCES projects,created_at TEXT,event TEXT,detail TEXT);
CREATE INDEX IF NOT EXISTS activity_scope ON activity(project_id,created_at);
CREATE TABLE IF NOT EXISTS calls(
 id TEXT PRIMARY KEY,project_id TEXT NOT NULL REFERENCES projects,created_at TEXT,operation_id TEXT,
 conversation_id TEXT,model TEXT,state TEXT CHECK(state IN ('reserved','measured','unknown','failed')),
 reservation INTEGER NOT NULL CHECK(reservation>=0),cost INTEGER NOT NULL DEFAULT 0 CHECK(cost>=0),
 input_tokens INTEGER DEFAULT 0,output_tokens INTEGER DEFAULT 0,cached_tokens INTEGER DEFAULT 0,elapsed_ms INTEGER,
 FOREIGN KEY(project_id,conversation_id) REFERENCES conversations(project_id,id),
 FOREIGN KEY(project_id,operation_id) REFERENCES operations(project_id,id));
CREATE TABLE IF NOT EXISTS switches(id TEXT PRIMARY KEY,enabled INTEGER CHECK(enabled IN (0,1)));
CREATE TABLE IF NOT EXISTS sources(name TEXT PRIMARY KEY,last REAL NOT NULL);
-- Pesquisa pública V2. As duas mensagens e o relatório só nascem na conclusão.
CREATE TABLE IF NOT EXISTS web_cases(
 project_id TEXT NOT NULL, operation_id TEXT PRIMARY KEY, conversation_id TEXT NOT NULL,
 fingerprint TEXT NOT NULL UNIQUE, terms TEXT NOT NULL, providers TEXT NOT NULL, urls TEXT NOT NULL,
 synthesize INTEGER NOT NULL CHECK(synthesize IN (0,1)),
 notes TEXT NOT NULL DEFAULT '[]', answer TEXT NOT NULL DEFAULT '',
 generated INTEGER NOT NULL DEFAULT 0 CHECK(generated IN (0,1)),
 user_message_id TEXT, assistant_message_id TEXT,
 UNIQUE(project_id,operation_id),
 FOREIGN KEY(project_id,operation_id) REFERENCES operations(project_id,id),
 FOREIGN KEY(project_id,conversation_id) REFERENCES conversations(project_id,id),
 FOREIGN KEY(project_id,user_message_id) REFERENCES messages(project_id,id),
 FOREIGN KEY(project_id,assistant_message_id) REFERENCES messages(project_id,id));
CREATE TABLE IF NOT EXISTS web_access(
 project_id TEXT NOT NULL, operation_id TEXT NOT NULL, step INTEGER NOT NULL,
 provider TEXT NOT NULL, bucket TEXT NOT NULL, started REAL NOT NULL,
 PRIMARY KEY(operation_id,step),
 FOREIGN KEY(project_id,operation_id) REFERENCES web_cases(project_id,operation_id));
CREATE INDEX IF NOT EXISTS web_access_clock ON web_access(started);
CREATE TABLE IF NOT EXISTS web_results(
 id TEXT PRIMARY KEY, created_at TEXT NOT NULL, project_id TEXT NOT NULL,
 operation_id TEXT NOT NULL, number INTEGER NOT NULL CHECK(number BETWEEN 1 AND 22),
 provider TEXT NOT NULL, title TEXT NOT NULL, url TEXT NOT NULL, host TEXT NOT NULL,
 kind TEXT NOT NULL, published TEXT NOT NULL, excerpt TEXT NOT NULL, sha256 TEXT NOT NULL,
 flags TEXT NOT NULL DEFAULT '[]', duplicate_of INTEGER, cited INTEGER NOT NULL DEFAULT 0,
 document_id TEXT, evidence_id TEXT, verdict TEXT NOT NULL DEFAULT 'pending'
 CHECK(verdict IN ('pending','supports','disputes','unclear')), note TEXT NOT NULL DEFAULT '',
 UNIQUE(project_id,operation_id,number),
 FOREIGN KEY(project_id,operation_id) REFERENCES web_cases(project_id,operation_id),
 FOREIGN KEY(project_id,operation_id,duplicate_of) REFERENCES web_results(project_id,operation_id,number),
 FOREIGN KEY(project_id,document_id) REFERENCES documents(project_id,id),
 FOREIGN KEY(project_id,evidence_id) REFERENCES evidence(project_id,id));
CREATE TABLE IF NOT EXISTS web_versions(
 source_id TEXT PRIMARY KEY REFERENCES web_results(id),
 content_sha256 TEXT NOT NULL CHECK(length(content_sha256)=64));
CREATE INDEX IF NOT EXISTS web_url_history ON web_results(project_id,url);
CREATE TABLE IF NOT EXISTS web_questions(
 project_id TEXT NOT NULL, operation_id TEXT NOT NULL, message_id TEXT PRIMARY KEY,
 numbers TEXT NOT NULL,
 FOREIGN KEY(project_id,operation_id) REFERENCES web_cases(project_id,operation_id),
 FOREIGN KEY(project_id,message_id) REFERENCES messages(project_id,id));
-- Inteligência V3. Missões duráveis, rodadas na fila comum e acervo versionado por missão.
CREATE TABLE IF NOT EXISTS intel_missions(
 id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects, created_at TEXT NOT NULL,
 updated_at TEXT NOT NULL, title TEXT NOT NULL, target TEXT NOT NULL,
 target_type TEXT NOT NULL CHECK(target_type IN ('organization','event','technology','own_asset')),
 objective TEXT NOT NULL, plan TEXT NOT NULL, fingerprint TEXT NOT NULL UNIQUE,
 scope_sha256 TEXT NOT NULL CHECK(length(scope_sha256)=64),
 status TEXT NOT NULL CHECK(status IN ('active','paused','completed','cancelled','failed','blocked')),
 rounds INTEGER NOT NULL DEFAULT 0, max_rounds INTEGER NOT NULL CHECK(max_rounds BETWEEN 1 AND 30),
 cadence INTEGER NOT NULL CHECK(cadence BETWEEN 0 AND 604800), deadline TEXT NOT NULL,
 max_requests INTEGER NOT NULL CHECK(max_requests BETWEEN 1 AND 5000), next_round REAL,
 last_operation_id TEXT, failures INTEGER NOT NULL DEFAULT 0, stop_reason TEXT NOT NULL DEFAULT '',
 UNIQUE(project_id,id));
CREATE INDEX IF NOT EXISTS intel_due ON intel_missions(status,next_round);
CREATE TABLE IF NOT EXISTS intel_rounds(
 project_id TEXT NOT NULL, mission_id TEXT NOT NULL, operation_id TEXT PRIMARY KEY,
 number INTEGER NOT NULL CHECK(number>=1), created_at TEXT NOT NULL,
 notes TEXT NOT NULL DEFAULT '[]', UNIQUE(mission_id,number),
 FOREIGN KEY(project_id,mission_id) REFERENCES intel_missions(project_id,id),
 FOREIGN KEY(project_id,operation_id) REFERENCES operations(project_id,id));
CREATE TABLE IF NOT EXISTS intel_items(
 id TEXT PRIMARY KEY, created_at TEXT NOT NULL, project_id TEXT NOT NULL, mission_id TEXT NOT NULL,
 operation_id TEXT NOT NULL, number INTEGER NOT NULL CHECK(number BETWEEN 1 AND 6000),
 round INTEGER NOT NULL, last_round INTEGER NOT NULL, provider TEXT NOT NULL, kind TEXT NOT NULL,
 title TEXT NOT NULL, url TEXT NOT NULL, host TEXT NOT NULL, published TEXT NOT NULL,
 last_seen TEXT NOT NULL, seen INTEGER NOT NULL DEFAULT 1, text TEXT NOT NULL,
 sha256 TEXT NOT NULL CHECK(length(sha256)=64), identity TEXT NOT NULL,
 grade TEXT NOT NULL CHECK(grade IN ('A','B','C','D','E','F')), facts TEXT NOT NULL DEFAULT '[]',
 data TEXT NOT NULL DEFAULT '{}', flags TEXT NOT NULL DEFAULT '[]', previous INTEGER,
 current INTEGER NOT NULL DEFAULT 1 CHECK(current IN (0,1)),
 UNIQUE(mission_id,number),
 FOREIGN KEY(project_id,mission_id) REFERENCES intel_missions(project_id,id));
CREATE INDEX IF NOT EXISTS intel_identity ON intel_items(mission_id,identity,current);
CREATE TABLE IF NOT EXISTS intel_access(
 mission_id TEXT NOT NULL, operation_id TEXT NOT NULL, step INTEGER NOT NULL, seq INTEGER NOT NULL,
 provider TEXT NOT NULL, bucket TEXT NOT NULL, started REAL NOT NULL,
 PRIMARY KEY(operation_id,step,seq));
CREATE INDEX IF NOT EXISTS intel_access_clock ON intel_access(started);
CREATE INDEX IF NOT EXISTS intel_access_bucket ON intel_access(bucket,started);
CREATE INDEX IF NOT EXISTS intel_access_mission ON intel_access(mission_id);
CREATE TABLE IF NOT EXISTS intel_assessments(
 project_id TEXT NOT NULL, mission_id TEXT NOT NULL, operation_id TEXT PRIMARY KEY,
 round INTEGER NOT NULL, created_at TEXT NOT NULL, content TEXT NOT NULL,
 sha256 TEXT NOT NULL CHECK(length(sha256)=64), brief TEXT NOT NULL DEFAULT '',
 FOREIGN KEY(project_id,mission_id) REFERENCES intel_missions(project_id,id));
CREATE TABLE IF NOT EXISTS intel_alerts(
 id TEXT PRIMARY KEY, created_at TEXT NOT NULL, project_id TEXT NOT NULL, mission_id TEXT NOT NULL,
 round INTEGER NOT NULL, kind TEXT NOT NULL, severity TEXT NOT NULL CHECK(severity IN ('high','medium','low','info')),
 text TEXT NOT NULL, item INTEGER,
 FOREIGN KEY(project_id,mission_id) REFERENCES intel_missions(project_id,id));
CREATE INDEX IF NOT EXISTS intel_alert_scope ON intel_alerts(mission_id,round);
CREATE TABLE IF NOT EXISTS intel_ratings(
 mission_id TEXT NOT NULL, item INTEGER NOT NULL, hypothesis INTEGER NOT NULL CHECK(hypothesis BETWEEN 0 AND 4),
 rating TEXT NOT NULL CHECK(rating IN ('C','I','N')), created_at TEXT NOT NULL,
 PRIMARY KEY(mission_id,item,hypothesis));
CREATE TABLE IF NOT EXISTS intel_cache(
 url TEXT PRIMARY KEY, fetched REAL NOT NULL, mime TEXT NOT NULL, body BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS intel_assets(
 id TEXT PRIMARY KEY, created_at TEXT NOT NULL, domain TEXT NOT NULL UNIQUE,
 token TEXT NOT NULL CHECK(length(token)=32), verified_at TEXT, checked_at TEXT);
CREATE TABLE IF NOT EXISTS intel_archive(
 id TEXT PRIMARY KEY, created_at TEXT NOT NULL, project_id TEXT NOT NULL, mission_id TEXT NOT NULL,
 origin TEXT NOT NULL CHECK(origin IN ('ai','user')),
 kind TEXT NOT NULL CHECK(kind IN ('link','text','document','image')),
 title TEXT NOT NULL, url TEXT NOT NULL DEFAULT '', note TEXT NOT NULL DEFAULT '', item INTEGER,
 FOREIGN KEY(project_id,mission_id) REFERENCES intel_missions(project_id,id));
CREATE INDEX IF NOT EXISTS intel_archive_scope ON intel_archive(mission_id,created_at);
PRAGMA user_version=1;
COMMIT;
