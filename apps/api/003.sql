CREATE TABLE approvals(token TEXT PRIMARY KEY, action TEXT, payload TEXT, expires INTEGER);
PRAGMA user_version=3;
