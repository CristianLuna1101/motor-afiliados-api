require('dotenv').config();
const { z } = require('zod');

const blank = (schema) => z.preprocess((v) => (v === '' ? undefined : v), schema);
const posInt = (def) => blank(z.coerce.number().int().positive().default(def));

const schema = z.object({
  PORT: posInt(3000),
  DATABASE_URL: blank(
    z.string({ error: 'DATABASE_URL es obligatoria' })
      .refine((v) => /^postgres(ql)?:\/\//.test(v), 'DATABASE_URL debe empezar por postgres:// o postgresql://')
  ),
  DATABASE_SSL: blank(z.enum(['true', 'false']).default('false').transform((v) => v === 'true')),
  JWT_SECRET: blank(z.string({ error: 'JWT_SECRET es obligatoria' }).min(32, 'JWT_SECRET debe tener al menos 32 caracteres')),
  JWT_EXPIRES_IN: blank(z.string().default('1h')),
  MAX_FILE_SIZE_BYTES: posInt(2097152),
  AUTH_RATE_LIMIT_MAX: posInt(20),
  PUBLIC_RATE_LIMIT_MAX: posInt(120),
  TRUST_PROXY: blank(z.coerce.number().int().min(0).default(0)),
  CORS_ORIGIN: blank(z.string().default('*')).transform((v) =>
    v === '*' ? '*' : v.split(',').map((o) => o.trim().replace(/\/$/, '')).filter(Boolean)
  ),
});

const parsed = schema.safeParse(process.env);
if (!parsed.success) {
  const msg = parsed.error.issues.map((i) => `${i.path.join('.')}: ${i.message}`).join('; ');
  console.error('Configuración inválida:', msg);
  process.exit(1);
}

module.exports = Object.freeze(parsed.data);
