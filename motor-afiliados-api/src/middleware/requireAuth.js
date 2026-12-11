const jwt = require('jsonwebtoken');
const config = require('../config');

const unauthorized = (message) => Object.assign(new Error(message), { status: 401, code: 'UNAUTHORIZED' });

function requireAuth(req, res, next) {
  const [scheme, token] = (req.get('authorization') || '').split(' ');
  if (scheme !== 'Bearer' || !token) return next(unauthorized('Token requerido'));
  try {
    const payload = jwt.verify(token, config.JWT_SECRET, { algorithms: ['HS256'] });
    req.user = { id: payload.sub, email: payload.email };
    return next();
  } catch {
    return next(unauthorized('Token inválido o expirado'));
  }
}

module.exports = requireAuth;
