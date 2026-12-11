const { z } = require('zod');
const authService = require('../services/auth.service');

const credentials = z.object({
  email: z.string({ error: 'email es obligatorio' })
    .trim()
    .toLowerCase()
    .regex(/^[^\s@]+@[^\s@]+\.[^\s@]+$/, 'email inválido'),
  password: z.string({ error: 'password es obligatorio' })
    .min(8, 'password debe tener entre 8 y 72 caracteres')
    .max(72, 'password debe tener entre 8 y 72 caracteres'),
});

async function register(req, res) {
  const { email, password } = credentials.parse(req.body ?? {});
  res.status(201).json(await authService.register(email, password));
}

async function login(req, res) {
  const { email, password } = credentials.parse(req.body ?? {});
  res.status(200).json(await authService.login(email, password));
}

module.exports = { register, login };
