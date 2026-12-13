CREATE TABLE groups_list (
    id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE NOT NULL COLLATE NOCASE
);
CREATE TABLE group_channels (
    group_id INTEGER NOT NULL REFERENCES groups_list(id) ON DELETE CASCADE,
    channel_id TEXT NOT NULL REFERENCES channels(id) ON DELETE CASCADE,
    PRIMARY KEY(group_id,channel_id)
);
CREATE TRIGGER leave_groups AFTER UPDATE OF followed ON channels
WHEN NEW.followed=0 BEGIN
    DELETE FROM group_channels WHERE channel_id=NEW.id;
END;
PRAGMA user_version=4;
