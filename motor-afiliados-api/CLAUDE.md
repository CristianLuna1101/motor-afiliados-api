# CLAUDE.md — motor-afiliados-api

Spec funcional: ver SPEC.md.

## Stack
Node 22+, CommonJS, dotenv, Express 5, pg (sin ORM), zod, multer (memoryStorage), bcryptjs, jsonwebtoken, helmet, cors, express-rate-limit. Sin tests.

## Capas
- src/config.js — 1ª línea: `require('dotenv').config()`
- src/db/ — pool + migraciones SQL idempotentes
- src/middleware/, src/services/ (incl. image.service.js), src/controllers/, src/routes/
- src/app.js — sin listen
- src/server.js — migra, arranca; SIGTERM/SIGINT cierra server + pool

## Config (zod, preprocesar '' -> undefined antes de defaults)
- PORT int>0 def 3000 · DATABASE_URL obligatoria, `postgres://`|`postgresql://`
- DATABASE_SSL 'true'|'false' -> boolean, def false
- JWT_SECRET obligatoria min 32 · JWT_EXPIRES_IN def '1h'
- MAX_FILE_SIZE_BYTES int>0 def 2097152 · AUTH_RATE_LIMIT_MAX int>0 def 20 · PUBLIC_RATE_LIMIT_MAX int>0 def 120
- TRUST_PROXY int>=0 def 0
- CORS_ORIGIN def '*'; si no '*': split(',') -> trim + quitar '/' final -> filter(Boolean)
- Fallo: `console.error("Configuración inválida:", msg)` + `process.exit(1)`

## BD PostgreSQL (100% stateless, sin disco)
- users(id UUID PK DEFAULT gen_random_uuid(), email TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT NOW())
- `CREATE UNIQUE INDEX IF NOT EXISTS users_single_admin_idx ON users ((true));`
- items(id SERIAL PK, title/description/niche/affiliate_url TEXT NOT NULL, clicks INTEGER NOT NULL DEFAULT 0, created_at TIMESTAMPTZ NOT NULL DEFAULT NOW())
- item_images(item_id INTEGER PK REFERENCES items(id) ON DELETE CASCADE, mime_type TEXT NOT NULL, data BYTEA NOT NULL)
- items + (ALTER ADD COLUMN IF NOT EXISTS) price NUMERIC(10,2) CHECK >=0 (se devuelve `price::float8`), store TEXT, expires_at TIMESTAMPTZ — todos nullable
- item_videos(id SERIAL PK, item_id INTEGER NOT NULL REFERENCES items(id) ON DELETE CASCADE, platform TEXT NOT NULL, url TEXT NOT NULL UNIQUE, created_at) + índice item_id
- Pool: `pool.on('error', e => console.error('PG pool:', e.message))`, idleTimeoutMillis 30000, connectionTimeoutMillis 10000

## Reglas Express 5 / Zod / Seguridad
- `app.set('trust proxy', config.TRUST_PROXY)`; `helmet({ crossOriginResourcePolicy: { policy: 'cross-origin' } })`; `cors({ origin: config.CORS_ORIGIN })`
- GET /health montado ANTES de rate limiters. Limiters -> 429 con formato JSON de error.
- NUNCA reasignar req.query/req.params (getters). safeParse a constantes nuevas; query: '' -> undefined.
- 404 catch-all: `app.use((req, res) => ...)`, nunca `app.all('*')`.
- Auth: email trim+lowercase+regex; password 8..72; PG 23505 -> 403; `jwt.verify(..., { algorithms: ['HS256'] })` en try/catch -> 401.
- POST /items: requireAuth ANTES de `multer.single('image')`. Validar req.file (400 si falta) y req.body (affiliate_url con `new URL()`, solo http:/https:) ANTES de BD.
- Magic bytes (len>=12): PNG `89 50 4E 47 0D 0A 1A 0A`, JPEG `FF D8 FF`, WebP `RIFF....WEBP`; si no -> 415.
- POST /items/:id/videos: PG 23505 -> 409, 23503 -> 404. GET /go/:id: suma clic + 302 a affiliate_url, `Cache-Control: no-store`.
- Insert items + item_images en transacción BEGIN/COMMIT/ROLLBACK, `client.release()` en finally.
- GET /items/:id/image: res.type(mime_type), Content-Length, Cache-Control `public, max-age=31536000, immutable` ANTES de res.send(data).
- Error handler central -> `{ "error": { "code", "message" } }`, sin stack:
  - err.status numérico -> err.status
  - ZodError (`(err.issues||err.errors)?.[0]?.message`) o `entity.parse.failed` -> 400
  - MulterError LIMIT_FILE_SIZE -> 413; resto MulterError -> 400
