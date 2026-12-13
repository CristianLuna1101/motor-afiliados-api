const pool = require('../db/pool');

const COLUMNS = 'id, title, description, niche, affiliate_url, price::float8 AS price, store, expires_at, clicks, created_at';
const VIDEO_COLUMNS = 'id, item_id, platform, url, created_at';
const withImageUrl = (r) => ({ ...r, image_url: `/items/${r.id}/image` });

async function create({ title, description, niche, affiliate_url, price, store, expires_at }, mimeType, data) {
  const client = await pool.connect();
  try {
    await client.query('BEGIN');
    const { rows } = await client.query(
      `INSERT INTO items (title, description, niche, affiliate_url, price, store, expires_at)
       VALUES ($1, $2, $3, $4, $5, $6, $7) RETURNING ${COLUMNS}`,
      [title, description, niche, affiliate_url, price ?? null, store ?? null, expires_at ?? null]
    );
    const row = rows[0];
    await client.query('INSERT INTO item_images (item_id, mime_type, data) VALUES ($1, $2, $3)', [row.id, mimeType, data]);
    await client.query('COMMIT');
    return withImageUrl(row);
  } catch (e) {
    await client.query('ROLLBACK').catch(() => {});
    throw e;
  } finally {
    client.release();
  }
}

async function list({ niche, has_video, active, limit, offset }) {
  const params = [];
  const where = [];
  if (niche) {
    params.push(niche);
    where.push(`niche = $${params.length}`);
  }
  if (has_video !== undefined) {
    where.push(`${has_video ? '' : 'NOT '}EXISTS (SELECT 1 FROM item_videos v WHERE v.item_id = items.id)`);
  }
  if (active) where.push('(expires_at IS NULL OR expires_at > NOW())');
  params.push(limit, offset);
  const { rows } = await pool.query(
    `SELECT ${COLUMNS} FROM items ${where.length ? `WHERE ${where.join(' AND ')}` : ''}
     ORDER BY id DESC LIMIT $${params.length - 1} OFFSET $${params.length}`,
    params
  );
  return rows.map(withImageUrl);
}

async function getById(id) {
  const { rows } = await pool.query(`SELECT ${COLUMNS} FROM items WHERE id = $1`, [id]);
  if (!rows[0]) return null;
  const videos = await pool.query(`SELECT ${VIDEO_COLUMNS} FROM item_videos WHERE item_id = $1 ORDER BY id`, [id]);
  return { ...withImageUrl(rows[0]), videos: videos.rows };
}

async function getImage(id) {
  const { rows } = await pool.query('SELECT mime_type, data FROM item_images WHERE item_id = $1', [id]);
  return rows[0] || null;
}

async function click(id) {
  const { rows, rowCount } = await pool.query(
    'UPDATE items SET clicks = clicks + 1 WHERE id = $1 RETURNING id, clicks',
    [id]
  );
  return rowCount === 0 ? null : rows[0];
}

// Suma un clic y devuelve el enlace de afiliado (null si no existe)
async function clickAndGetUrl(id) {
  const { rows } = await pool.query(
    'UPDATE items SET clicks = clicks + 1 WHERE id = $1 RETURNING affiliate_url',
    [id]
  );
  return rows[0]?.affiliate_url ?? null;
}

// Devuelve null si el item no existe; PG 23505 (url repetida) se propaga
async function addVideo(itemId, { platform, url }) {
  try {
    const { rows } = await pool.query(
      `INSERT INTO item_videos (item_id, platform, url) VALUES ($1, $2, $3) RETURNING ${VIDEO_COLUMNS}`,
      [itemId, platform, url]
    );
    return rows[0];
  } catch (e) {
    if (e.code === '23503') return null;
    throw e;
  }
}

async function remove(id) {
  const { rowCount } = await pool.query('DELETE FROM items WHERE id = $1', [id]);
  return rowCount > 0;
}

module.exports = { create, list, getById, getImage, click, clickAndGetUrl, addVideo, remove };
