// POST /votes … スマホから1件記録する（vote が "none" なら取り消し）
// GET  /votes … Macが全部受け取る
const REASONS = new Set(['', 'topic', 'known', 'quality']);
const MAX_ROWS = 5000;

async function sameKey(request, expected) {
  const given = (request.headers.get('Authorization') ?? '').replace(/^Bearer /, '');
  if (!expected || !given) return false;
  const digest = (text) => crypto.subtle.digest('SHA-256', new TextEncoder().encode(text));
  const [a, b] = await Promise.all([digest(given), digest(expected)]);
  return crypto.subtle.timingSafeEqual(a, b);
}

function readVote(data) {
  const text = (value, max) => (typeof value === 'string' ? value.trim().slice(0, max) : '');
  const vote = {
    key: text(data?.key, 500), vote: text(data?.vote, 10), reason: text(data?.reason, 10),
    title: text(data?.title, 300), source: text(data?.source, 100), category: text(data?.category, 50),
  };
  if (!vote.key || !['good', 'bad', 'none'].includes(vote.vote) || !REASONS.has(vote.reason)) return null;
  if (vote.vote !== 'none' && !vote.title) return null;
  if (vote.vote !== 'bad') vote.reason = '';
  return vote;
}

export default {
  async fetch(request, env) {
    const headers = {
      'Access-Control-Allow-Origin': env.ALLOWED_ORIGIN, 'Vary': 'Origin',
      'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff',
    };
    const reply = (status, body) => Response.json(body, { status, headers });
    if (new URL(request.url).pathname !== '/votes') return reply(404, { error: 'not found' });

    if (request.method === 'OPTIONS') {
      return new Response(null, { status: 204, headers: {
        ...headers, 'Access-Control-Allow-Methods': 'POST',
        'Access-Control-Allow-Headers': 'Authorization, Content-Type', 'Access-Control-Max-Age': '86400',
      } });
    }
    if (request.method === 'GET') {
      if (!(await sameKey(request, env.READ_KEY))) return reply(401, { error: 'unauthorized' });
      const { results } = await env.DB.prepare('SELECT * FROM votes ORDER BY voted_at').all();
      return reply(200, { votes: results });
    }
    if (request.method !== 'POST') return reply(405, { error: 'method not allowed' });

    if (!(await sameKey(request, env.PHONE_KEY))) return reply(401, { error: 'unauthorized' });
    const body = await request.text();
    if (body.length > 4000) return reply(413, { error: 'too large' });
    let vote = null;
    try { vote = readVote(JSON.parse(body)); } catch { /* 形が違うものは下で断る */ }
    if (!vote) return reply(400, { error: 'bad request' });

    if (vote.vote === 'none') {
      await env.DB.prepare('DELETE FROM votes WHERE article_key = ?').bind(vote.key).run();
      return reply(200, { ok: true });
    }
    const saved = await env.DB.prepare(
      `INSERT INTO votes (article_key, vote, reason, title, source, category, voted_at)
       SELECT ?1, ?2, ?3, ?4, ?5, ?6, ?7
       WHERE (SELECT COUNT(*) FROM votes) < ${MAX_ROWS} OR EXISTS (SELECT 1 FROM votes WHERE article_key = ?1)
       ON CONFLICT(article_key) DO UPDATE SET vote = ?2, reason = ?3, title = ?4, source = ?5, category = ?6, voted_at = ?7`,
    ).bind(vote.key, vote.vote, vote.reason, vote.title, vote.source, vote.category, new Date().toISOString()).run();
    return saved.meta.changes ? reply(200, { ok: true }) : reply(507, { error: 'full' });
  },
};
