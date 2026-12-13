CREATE TABLE channels (
 id TEXT PRIMARY KEY, name TEXT NOT NULL, handle TEXT, subscribers INTEGER,
 captured INTEGER NOT NULL, followed INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE videos (
 id TEXT PRIMARY KEY, channel_id TEXT NOT NULL REFERENCES channels ON DELETE CASCADE,
 title TEXT NOT NULL, published INTEGER, duration INTEGER, format TEXT NOT NULL
);
CREATE INDEX by_channel ON videos(channel_id,published);
CREATE TABLE snapshots (
 video_id TEXT NOT NULL REFERENCES videos ON DELETE CASCADE,
 captured INTEGER NOT NULL, views INTEGER, PRIMARY KEY(video_id,captured)
);
CREATE TABLE history (
 channel_id TEXT NOT NULL REFERENCES channels ON DELETE CASCADE,
 captured INTEGER NOT NULL, subscribers INTEGER, scanned INTEGER,
 PRIMARY KEY(channel_id,captured)
);
PRAGMA user_version=1;
