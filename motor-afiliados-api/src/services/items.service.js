const pool = require('../db/pool');

const COLUMNS = 'id, title, description, niche, affiliate_url, clicks, created_at';
const withImageUrl = (r) => ({ ...r, image_url: `/items/${r.id}/image` });

async function create({ title, description, niche, affiliate_url }, mimeType, data) {
  const client = await pool.connect();
  try {
    await client.query('BEGIN');
    const { rows } = await client.query(
      `INSERT INTO items (title, description, niche, affiliate_url) VALUES ($1, $2, $3, $4) RETURNING ${COLUMNS}`,
      [title, description, niche, affiliate_url]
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

async function list({ niche, limit, offset }) {
  const params = [];
  let where = '';
  if (niche) {
    params.push(niche);
    where = 'WHERE niche = $1';
  }
  params.push(limit, offset);
  const { rows } = await pool.query(
    `SELECT ${COLUMNS} FROM items ${where} ORDER BY id DESC LIMIT $${params.length - 1} OFFSET $${params.length}`,
    params
  );
  return rows.map(withImageUrl);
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

async function remove(id) {
  const { rowCount } = await pool.query('DELETE FROM items WHERE id = $1', [id]);
  return rowCount > 0;
}

module.exports = { create, list, getImage, click, remove };
