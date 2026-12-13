const express = require('express');
const helmet = require('helmet');
const cors = require('cors');
const { rateLimit } = require('express-rate-limit');
const config = require('./config');
const pool = require('./db/pool');
const authRoutes = require('./routes/auth.routes');
const itemsRoutes = require('./routes/items.routes');
const itemsController = require('./controllers/items.controller');
const { errorHandler } = require('./middleware/errorHandler');

const app = express();

app.set('trust proxy', config.TRUST_PROXY);
app.use(helmet({ crossOriginResourcePolicy: { policy: 'cross-origin' } }));
app.use(cors({ origin: config.CORS_ORIGIN }));
app.use(express.json({ limit: '100kb' }));

// Health: antes de los rate limiters
app.get('/health', async (req, res) => {
  try {
    await pool.query('SELECT 1');
    res.status(200).json({ status: 'ok', database: 'ok' });
  } catch {
    res.status(503).json({ status: 'error', database: 'unavailable' });
  }
});

const limiter = (max) =>
  rateLimit({
    windowMs: 15 * 60 * 1000,
    limit: max,
    standardHeaders: 'draft-7',
    legacyHeaders: false,
    handler: (req, res) =>
      res.status(429).json({ error: { code: 'TOO_MANY_REQUESTS', message: 'Demasiadas peticiones, inténtalo más tarde' } }),
  });

app.use('/auth', limiter(config.AUTH_RATE_LIMIT_MAX), authRoutes);
app.use(limiter(config.PUBLIC_RATE_LIMIT_MAX));
app.use('/items', itemsRoutes);
app.get('/go/:id', itemsController.go);

// 404 catch-all (sin wildcard)
app.use((req, res) => {
  res.status(404).json({ error: { code: 'NOT_FOUND', message: 'Ruta no encontrada' } });
});

app.use(errorHandler);

module.exports = app;
