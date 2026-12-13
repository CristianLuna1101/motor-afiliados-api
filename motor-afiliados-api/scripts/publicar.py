import argparse
import mimetypes
import os
import sys
import requests

API_URL = os.getenv("API_URL", "https://motor-afiliados-api-1.onrender.com").rstrip("/")
TIMEOUT = 65  # Margen para despertar el contenedor gratuito de Render


def obtener_token(email: str, password: str) -> str:
    resp = requests.post(
        f"{API_URL}/auth/login",
        json={"email": email, "password": password},
        timeout=TIMEOUT,
    )
    if resp.status_code != 200:
        sys.exit(f"Error en login ({resp.status_code}): {resp.text}")
    return resp.json()["token"]


def publicar_item(
    token: str,
    title: str,
    description: str,
    niche: str,
    url: str,
    image_path: str,
    price: float | None = None,
    store: str | None = None,
) -> dict:
    if not os.path.isfile(image_path):
        sys.exit(f"No existe la imagen: {image_path}")

    mime_type = mimetypes.guess_type(image_path)[0] or "application/octet-stream"
    datos = {
        "title": title,
        "description": description,
        "niche": niche,
        "affiliate_url": url,
    }
    if price is not None:
        datos["price"] = f"{price:.2f}"
    if store:
        datos["store"] = store

    with open(image_path, "rb") as f:
        archivos = {"image": (os.path.basename(image_path), f, mime_type)}
        resp = requests.post(
            f"{API_URL}/items",
            headers={"Authorization": f"Bearer {token}"},
            data=datos,
            files=archivos,
            timeout=TIMEOUT,
        )

    if resp.status_code != 201:
        sys.exit(f"Error al crear item ({resp.status_code}): {resp.text}")
    return resp.json()


def main():
    parser = argparse.ArgumentParser(description="Publica un producto de afiliado en la API")
    parser.add_argument("--title", required=True, help="Título del producto")
    parser.add_argument("--description", required=True, help="Descripción breve")
    parser.add_argument("--niche", required=True, help="Categoría o nicho")
    parser.add_argument("--url", required=True, help="Enlace de afiliado http/https")
    parser.add_argument("--image", required=True, help="Ruta local de la imagen (jpg/png/webp)")
    parser.add_argument("--price", type=float, default=None, help="Precio en euros (opcional), ej. 19.99")
    parser.add_argument("--store", default=None, help="Tienda (opcional), ej. Amazon")
    args = parser.parse_args()

    email = os.getenv("AFILIADOS_EMAIL")
    password = os.getenv("AFILIADOS_PASSWORD")
    if not email or not password:
        sys.exit("Faltan las variables de entorno AFILIADOS_EMAIL y AFILIADOS_PASSWORD")

    print("1/2 Autenticando contra la API...")
    token = obtener_token(email, password)

    print("2/2 Subiendo producto e imagen...")
    creado = publicar_item(
        token, args.title, args.description, args.niche, args.url, args.image, price=args.price, store=args.store
    )
    print(f"Publicado correctamente -> ID: {creado.get('id')} | Título: {creado.get('title')}")


if __name__ == "__main__":
    main()
