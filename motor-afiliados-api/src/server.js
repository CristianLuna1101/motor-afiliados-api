const config = require('./config');
const app = require('./app');
const pool = require('./db/pool');
const migrate = require('./db/migrate');

async function start() {
  await migrate();
  const server = app.listen(config.PORT, () => console.log(`API escuchando en puerto ${config.PORT}`));

  let closing = false;
  const shutdown = (signal) => {
    if (closing) return;
    closing = true;
    console.log(`${signal} recibido, cerrando...`);
    server.close(async () => {
      await pool.end().catch(() => {});
      process.exit(0);
    });
    setTimeout(() => process.exit(1), 10000).unref();
  };
  process.on('SIGTERM', () => shutdown('SIGTERM'));
  process.on('SIGINT', () => shutdown('SIGINT'));
}

start().catch(async (e) => {
  console.error('Error al arrancar:', e.message);
  await pool.end().catch(() => {});
  process.exit(1);
});
