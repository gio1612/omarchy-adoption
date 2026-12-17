-- A version-1 tracker.db written by the v1 Storage code (commit 96230b2),
-- days in UTC. 2026-08-01 has rollup rows only: retention pruned its raw
-- rows. Built by a throwaway script; regenerate only from v1 code.
BEGIN TRANSACTION;
CREATE TABLE app_launch_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    occurred_at INTEGER NOT NULL,
    method TEXT NOT NULL CHECK (method IN ('keybind','panel'))
);
INSERT INTO "app_launch_events" VALUES(2,1796911200,'keybind');
INSERT INTO "app_launch_events" VALUES(3,1796911260,'keybind');
INSERT INTO "app_launch_events" VALUES(4,1796911320,'keybind');
INSERT INTO "app_launch_events" VALUES(5,1796911380,'keybind');
INSERT INTO "app_launch_events" VALUES(6,1796911440,'panel');
INSERT INTO "app_launch_events" VALUES(7,1796997600,'keybind');
INSERT INTO "app_launch_events" VALUES(8,1796997660,'keybind');
INSERT INTO "app_launch_events" VALUES(9,1796997720,'keybind');
INSERT INTO "app_launch_events" VALUES(10,1796997780,'keybind');
INSERT INTO "app_launch_events" VALUES(11,1796997840,'keybind');
INSERT INTO "app_launch_events" VALUES(12,1796997900,'keybind');
INSERT INTO "app_launch_events" VALUES(13,1796997960,'panel');
INSERT INTO "app_launch_events" VALUES(14,1796998020,'panel');
CREATE TABLE cheatsheet_invocations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    occurred_at INTEGER NOT NULL
);
INSERT INTO "cheatsheet_invocations" VALUES(2,1796907600);
INSERT INTO "cheatsheet_invocations" VALUES(3,1796907660);
CREATE TABLE daily_rollup (
    day TEXT PRIMARY KEY,
    typing_burst_count INTEGER NOT NULL DEFAULT 0,
    typing_keystroke_total INTEGER NOT NULL DEFAULT 0,
    typing_wpm_avg REAL,
    typing_wpm_max REAL,
    nav_keyboard_count INTEGER NOT NULL DEFAULT 0,
    nav_mouse_count INTEGER NOT NULL DEFAULT 0,
    cheatsheet_count INTEGER NOT NULL DEFAULT 0,
    updated_at INTEGER NOT NULL
, app_launch_keybind_count INTEGER NOT NULL DEFAULT 0, app_launch_panel_count INTEGER NOT NULL DEFAULT 0);
INSERT INTO "daily_rollup" VALUES('2026-08-01',3,100,44.333333333333336,48.0,7,3,1,1797545064,1,0);
INSERT INTO "daily_rollup" VALUES('2026-12-10',3,193,132.0,312.0,30,10,2,1797545064,4,1);
INSERT INTO "daily_rollup" VALUES('2026-12-11',2,60,87.5,120.0,5,20,0,1797545064,6,2);
CREATE TABLE key_counts (
    day TEXT NOT NULL,
    device TEXT NOT NULL,
    code INTEGER NOT NULL,
    mods INTEGER NOT NULL,
    count INTEGER NOT NULL,
    PRIMARY KEY (day, device, code, mods)
) WITHOUT ROWID;
INSERT INTO "key_counts" VALUES('2026-12-10','Corne',30,0,412);
INSERT INTO "key_counts" VALUES('2026-12-10','Corne',37,16,9);
INSERT INTO "key_counts" VALUES('2026-12-11','Laptop',30,1,3);
CREATE TABLE meta (
    key TEXT PRIMARY KEY,
    value TEXT
);
INSERT INTO "meta" VALUES('schema_version','1');
INSERT INTO "meta" VALUES('retention_days','90');
INSERT INTO "meta" VALUES('mouse_weight','1.5');
INSERT INTO "meta" VALUES('logging_enabled','1');
INSERT INTO "meta" VALUES('last_prune_day','2026-12-11');
CREATE TABLE nav_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    occurred_at INTEGER NOT NULL,
    method TEXT NOT NULL CHECK (method IN ('keyboard','mouse'))
);
INSERT INTO "nav_events" VALUES(11,1796904000,'keyboard');
INSERT INTO "nav_events" VALUES(12,1796904060,'keyboard');
INSERT INTO "nav_events" VALUES(13,1796904120,'keyboard');
INSERT INTO "nav_events" VALUES(14,1796904180,'keyboard');
INSERT INTO "nav_events" VALUES(15,1796904240,'keyboard');
INSERT INTO "nav_events" VALUES(16,1796904300,'keyboard');
INSERT INTO "nav_events" VALUES(17,1796904360,'keyboard');
INSERT INTO "nav_events" VALUES(18,1796904420,'keyboard');
INSERT INTO "nav_events" VALUES(19,1796904480,'keyboard');
INSERT INTO "nav_events" VALUES(20,1796904540,'keyboard');
INSERT INTO "nav_events" VALUES(21,1796904600,'keyboard');
INSERT INTO "nav_events" VALUES(22,1796904660,'keyboard');
INSERT INTO "nav_events" VALUES(23,1796904720,'keyboard');
INSERT INTO "nav_events" VALUES(24,1796904780,'keyboard');
INSERT INTO "nav_events" VALUES(25,1796904840,'keyboard');
INSERT INTO "nav_events" VALUES(26,1796904900,'keyboard');
INSERT INTO "nav_events" VALUES(27,1796904960,'keyboard');
INSERT INTO "nav_events" VALUES(28,1796905020,'keyboard');
INSERT INTO "nav_events" VALUES(29,1796905080,'keyboard');
INSERT INTO "nav_events" VALUES(30,1796905140,'keyboard');
INSERT INTO "nav_events" VALUES(31,1796905200,'keyboard');
INSERT INTO "nav_events" VALUES(32,1796905260,'keyboard');
INSERT INTO "nav_events" VALUES(33,1796905320,'keyboard');
INSERT INTO "nav_events" VALUES(34,1796905380,'keyboard');
INSERT INTO "nav_events" VALUES(35,1796905440,'keyboard');
INSERT INTO "nav_events" VALUES(36,1796905500,'keyboard');
INSERT INTO "nav_events" VALUES(37,1796905560,'keyboard');
INSERT INTO "nav_events" VALUES(38,1796905620,'keyboard');
INSERT INTO "nav_events" VALUES(39,1796905680,'keyboard');
INSERT INTO "nav_events" VALUES(40,1796905740,'keyboard');
INSERT INTO "nav_events" VALUES(41,1796905800,'mouse');
INSERT INTO "nav_events" VALUES(42,1796905860,'mouse');
INSERT INTO "nav_events" VALUES(43,1796905920,'mouse');
INSERT INTO "nav_events" VALUES(44,1796905980,'mouse');
INSERT INTO "nav_events" VALUES(45,1796906040,'mouse');
INSERT INTO "nav_events" VALUES(46,1796906100,'mouse');
INSERT INTO "nav_events" VALUES(47,1796906160,'mouse');
INSERT INTO "nav_events" VALUES(48,1796906220,'mouse');
INSERT INTO "nav_events" VALUES(49,1796906280,'mouse');
INSERT INTO "nav_events" VALUES(50,1796906340,'mouse');
INSERT INTO "nav_events" VALUES(51,1796990400,'keyboard');
INSERT INTO "nav_events" VALUES(52,1796990460,'keyboard');
INSERT INTO "nav_events" VALUES(53,1796990520,'keyboard');
INSERT INTO "nav_events" VALUES(54,1796990580,'keyboard');
INSERT INTO "nav_events" VALUES(55,1796990640,'keyboard');
INSERT INTO "nav_events" VALUES(56,1796990700,'mouse');
INSERT INTO "nav_events" VALUES(57,1796990760,'mouse');
INSERT INTO "nav_events" VALUES(58,1796990820,'mouse');
INSERT INTO "nav_events" VALUES(59,1796990880,'mouse');
INSERT INTO "nav_events" VALUES(60,1796990940,'mouse');
INSERT INTO "nav_events" VALUES(61,1796991000,'mouse');
INSERT INTO "nav_events" VALUES(62,1796991060,'mouse');
INSERT INTO "nav_events" VALUES(63,1796991120,'mouse');
INSERT INTO "nav_events" VALUES(64,1796991180,'mouse');
INSERT INTO "nav_events" VALUES(65,1796991240,'mouse');
INSERT INTO "nav_events" VALUES(66,1796991300,'mouse');
INSERT INTO "nav_events" VALUES(67,1796991360,'mouse');
INSERT INTO "nav_events" VALUES(68,1796991420,'mouse');
INSERT INTO "nav_events" VALUES(69,1796991480,'mouse');
INSERT INTO "nav_events" VALUES(70,1796991540,'mouse');
INSERT INTO "nav_events" VALUES(71,1796991600,'mouse');
INSERT INTO "nav_events" VALUES(72,1796991660,'mouse');
INSERT INTO "nav_events" VALUES(73,1796991720,'mouse');
INSERT INTO "nav_events" VALUES(74,1796991780,'mouse');
INSERT INTO "nav_events" VALUES(75,1796991840,'mouse');
CREATE TABLE typing_bursts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ended_at INTEGER NOT NULL,
    duration_ms INTEGER NOT NULL,
    keystroke_count INTEGER NOT NULL,
    wpm REAL NOT NULL
);
INSERT INTO "typing_bursts" VALUES(4,1796893200,300,13,312.0);
INSERT INTO "typing_bursts" VALUES(5,1796900400,15000,60,48.0);
INSERT INTO "typing_bursts" VALUES(6,1796914800,40000,120,36.0);
INSERT INTO "typing_bursts" VALUES(7,1796979600,300,5,120.0);
INSERT INTO "typing_bursts" VALUES(8,1797012000,12000,55,55.0);
CREATE INDEX idx_typing_bursts_ended_at ON typing_bursts(ended_at);
CREATE INDEX idx_nav_events_occurred_at ON nav_events(occurred_at);
CREATE INDEX idx_cheatsheet_occurred_at ON cheatsheet_invocations(occurred_at);
CREATE INDEX idx_app_launch_events_occurred_at ON app_launch_events(occurred_at);
DELETE FROM "sqlite_sequence";
INSERT INTO "sqlite_sequence" VALUES('typing_bursts',8);
INSERT INTO "sqlite_sequence" VALUES('nav_events',75);
INSERT INTO "sqlite_sequence" VALUES('cheatsheet_invocations',3);
INSERT INTO "sqlite_sequence" VALUES('app_launch_events',14);
COMMIT;
