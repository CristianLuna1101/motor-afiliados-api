# SPEC — motor-afiliados-api

## Qué hace
API REST para un único admin que publica productos de afiliado (título, descripción, nicho, URL de afiliado, imagen almacenada en PostgreSQL), los lista públicamente y cuenta clics. 100% stateless.

## Endpoints

1. **GET /health** (público, 200)
   `{ "status": "ok", "database": "ok" }`
2. **POST /auth/register** (público, 201; 403 si ya hay admin)
   `{ "id", "email", "created_at" }`
3. **POST /auth/login** (público, 200; 401)
   `{ "token" }`
4. **POST /items** (Bearer, multipart campo `image`, 201) — opcionales: `price` (número >=0), `store` (<=100 chars), `expires_at` (ISO 8601 con zona)
   `{ "id", "title", "description", "niche", "affiliate_url", "price", "store", "expires_at", "clicks", "created_at", "image_url": "/items/:id/image" }`
5. **GET /items** (público, 200; orden id DESC; `?niche=`, `?has_video=true|false`, `?active=true` (sin caducar), `?limit=` 1..100 def 50, `?offset=` >=0 def 0)
   `{ "items": [ ...mismo objeto que POST /items ] }`
5b. **GET /items/:id** (público, 200; 404) — objeto de POST /items + `"videos": [ { "id", "item_id", "platform", "url", "created_at" } ]`
6. **GET /items/:id/image** (público, 200; 404) — binario con Content-Type real
6b. **POST /items/:id/videos** (Bearer, JSON `{ "platform": "youtube"|"tiktok"|"instagram" (def youtube), "url" }`, 201; 404; 409 si la url ya existe)
6c. **GET /go/:id** (público, 302 a affiliate_url sumando un clic; 404)
7. **POST /items/:id/click** (público, 200; 404)
   `{ "id", "clicks" }`
8. **DELETE /items/:id** (Bearer, 204; 404) — cuerpo vacío

Errores: `{ "error": { "code", "message" } }`.

## Qué NO hace
Multiusuario, carrito, pagos, roles, disco local, frontend.

## Criterios de aceptación
- Imagen > 2 MB -> 413
- Magic bytes no PNG/JPEG/WebP -> 415
- affiliate_url no http/https -> 400
- `:id` no entero > 0 -> 400
- Falta imagen o body inválido -> 400 (sin tocar BD)
- Segundo registro -> 403
- Token ausente/inválido -> 401
- Exceso de peticiones -> 429 JSON

## Resumen

| # | Método | Ruta | Auth | Éxito | Errores |
|---|--------|------|------|-------|---------|
| 1 | GET | /health | — | 200 | — |
| 2 | POST | /auth/register | — | 201 | 400, 403, 429 |
| 3 | POST | /auth/login | — | 200 | 400, 401, 429 |
| 4 | POST | /items | Bearer | 201 | 400, 401, 413, 415 |
| 5 | GET | /items | — | 200 | 400, 429 |
| 5b | GET | /items/:id | — | 200 | 400, 404 |
| 6 | GET | /items/:id/image | — | 200 | 400, 404 |
| 6b | POST | /items/:id/videos | Bearer | 201 | 400, 401, 404, 409 |
| 6c | GET | /go/:id | — | 302 | 400, 404, 429 |
| 7 | POST | /items/:id/click | — | 200 | 400, 404, 429 |
| 8 | DELETE | /items/:id | Bearer | 204 | 400, 401, 404 |
