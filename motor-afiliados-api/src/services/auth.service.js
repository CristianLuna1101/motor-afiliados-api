const bcrypt = require('bcryptjs');
const jwt = require('jsonwebtoken');
const pool = require('../db/pool');
const config = require('../config');

const httpError = (status, code, message) => Object.assign(new Error(message), { status, code });

async function register(email, password) {
  const hash = await bcrypt.hash(password, 12);
  try {
    const { rows } = await pool.query(
      'INSERT INTO users (email, password_hash) VALUES ($1, $2) RETURNING id, email, created_at',
      [email, hash]
    );
    return rows[0];
  } catch (e) {
    if (e.code === '23505') throw httpError(403, 'FORBIDDEN', 'Ya existe un administrador');
    throw e;
  }
}

async function login(email, password) {
  const { rows } = await pool.query('SELECT id, email, password_hash FROM users WHERE email = $1', [email]);
  const user = rows[0];
  const ok = user ? await bcrypt.compare(password, user.password_hash) : false;
  if (!ok) throw httpError(401, 'UNAUTHORIZED', 'Credenciales inválidas');
  const token = jwt.sign({ sub: user.id, email: user.email }, config.JWT_SECRET, {
    algorithm: 'HS256',
    expiresIn: config.JWT_EXPIRES_IN,
  });
  return { token };
}

module.exports = { register, login };
