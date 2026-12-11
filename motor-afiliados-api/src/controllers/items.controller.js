const { z } = require('zod');
const items = require('../services/items.service');
const { detectImageMime } = require('../services/image.service');

const emptyToUndefined = (s) => z.preprocess((v) => (v === '' ? undefined : v), s);
const httpError = (status, code, message) => Object.assign(new Error(message), { status, code });
const notFound = () => httpError(404, 'NOT_FOUND', 'Item no encontrado');

const text = (name) => z.string({ error: `${name} es obligatorio` }).trim().min(1, `${name} es obligatorio`);

const createSchema = z.object({
  title: text('title'),
  description: text('description'),
  niche: text('niche'),
  affiliate_url: text('affiliate_url').refine((v) => {
    try {
      const { protocol } = new URL(v);
      return protocol === 'http:' || protocol === 'https:';
    } catch {
      return false;
    }
  }, 'affiliate_url debe ser una URL http o https válida'),
});

const listSchema = z.object({
  niche: emptyToUndefined(z.string().trim().optional()),
  limit: emptyToUndefined(z.coerce.number().int().min(1).max(100).default(50)),
  offset: emptyToUndefined(z.coerce.number().int().min(0).default(0)),
});

const idSchema = z.object({
  id: z.string().regex(/^[1-9]\d*$/, 'id debe ser un entero positivo').transform(Number)
    .refine((n) => n <= 2147483647, 'id fuera de rango'),
});

async function create(req, res) {
  if (!req.file) throw httpError(400, 'BAD_REQUEST', 'El campo image es obligatorio');
  const body = createSchema.parse(req.body ?? {});
  const mime = detectImageMime(req.file.buffer);
  res.status(201).json(await items.create(body, mime, req.file.buffer));
}

async function list(req, res) {
  const query = listSchema.parse(req.query);
  res.status(200).json({ items: await items.list(query) });
}

async function image(req, res) {
  const { id } = idSchema.parse(req.params);
  const row = await items.getImage(id);
  if (!row) throw notFound();
  res.type(row.mime_type);
  res.set('Content-Length', String(row.data.length));
  res.set('Cache-Control', 'public, max-age=31536000, immutable');
  res.send(row.data);
}

async function click(req, res) {
  const { id } = idSchema.parse(req.params);
  const row = await items.click(id);
  if (!row) throw notFound();
  res.status(200).json(row);
}

async function remove(req, res) {
  const { id } = idSchema.parse(req.params);
  if (!(await items.remove(id))) throw notFound();
  res.status(204).end();
}

module.exports = { create, list, image, click, remove };
