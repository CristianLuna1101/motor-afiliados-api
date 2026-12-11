const unsupported = () =>
  Object.assign(new Error('Formato de imagen no soportado (PNG, JPEG o WebP)'), {
    status: 415,
    code: 'UNSUPPORTED_MEDIA_TYPE',
  });

const PNG = Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]);

// Devuelve el mime real según magic bytes o lanza 415.
function detectImageMime(buf) {
  if (!Buffer.isBuffer(buf) || buf.length < 12) throw unsupported();
  if (buf.subarray(0, 8).equals(PNG)) return 'image/png';
  if (buf[0] === 0xff && buf[1] === 0xd8 && buf[2] === 0xff) return 'image/jpeg';
  if (buf.toString('ascii', 0, 4) === 'RIFF' && buf.toString('ascii', 8, 12) === 'WEBP') return 'image/webp';
  throw unsupported();
}

module.exports = { detectImageMime };
