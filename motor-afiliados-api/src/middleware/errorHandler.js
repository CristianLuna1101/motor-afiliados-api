const multer = require('multer');
const { ZodError } = require('zod');

const CODES = {
  400: 'BAD_REQUEST', 401: 'UNAUTHORIZED', 403: 'FORBIDDEN', 404: 'NOT_FOUND',
  409: 'CONFLICT', 413: 'PAYLOAD_TOO_LARGE', 415: 'UNSUPPORTED_MEDIA_TYPE', 429: 'TOO_MANY_REQUESTS',
  500: 'INTERNAL_ERROR',
};

// eslint-disable-next-line no-unused-vars
function errorHandler(err, req, res, next) {
  let status = 500;
  let message = 'Error interno del servidor';

  if (err instanceof ZodError || err?.name === 'ZodError') {
    status = 400;
    message = (err.issues || err.errors)?.[0]?.message || 'Datos inválidos';
  } else if (err?.type === 'entity.parse.failed') {
    status = 400;
    message = 'JSON inválido';
  } else if (err instanceof multer.MulterError) {
    status = err.code === 'LIMIT_FILE_SIZE' ? 413 : 400;
    message = err.message;
  } else if (Number.isInteger(err?.status)) {
    status = err.status;
    message = status < 500 ? err.message : message;
  }

  if (status >= 500) console.error(err);

  res.status(status).json({ error: { code: CODES[status] || 'ERROR', message } });
}

module.exports = { errorHandler, CODES };
