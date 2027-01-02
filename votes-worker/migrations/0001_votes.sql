CREATE TABLE votes (
  article_key TEXT PRIMARY KEY,
  vote TEXT NOT NULL CHECK (vote IN ('good', 'bad')),
  reason TEXT NOT NULL DEFAULT '',
  title TEXT NOT NULL,
  source TEXT NOT NULL DEFAULT '',
  category TEXT NOT NULL DEFAULT '',
  voted_at TEXT NOT NULL
);
