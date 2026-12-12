import argparse
import html
import os
import re
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import requests

# Permite importar publicar.py tanto si se ejecuta desde la raíz como desde scripts/
sys.path.insert(0, str(Path(__file__).resolve().parent))
from publicar import API_URL, TIMEOUT, obtener_token, publicar_item

AFFILIATE_TAG = os.getenv("AFFILIATE_TAG", "tu-tag-21")

# Configura aquí todos los nichos que quieras alimentar automáticamente
NICHOS_FEEDS = {
    "tecnologia": "https://www.xataka.com/index.xml",
    "gaming": "https://www.vidaextra.com/index.xml",
    "deporte": "https://www.vitonica.com/index.xml",
    "hogar": "https://www.decoesfera.com/index.xml",
}

HEADERS_HTTP = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36",
    "Accept": "application/rss+xml, application/xml, text/xml;q=0.9, */*;q=0.8",
}


def obtener_titulos_existentes() -> set[str]:
    """Consulta los items actuales en la API para no publicar duplicados."""
    resp = requests.get(f"{API_URL}/items", params={"limit": 100}, timeout=TIMEOUT)
    if resp.status_code != 200:
        sys.exit(f"Error al consultar catalogo existente ({resp.status_code}): {resp.text}")
    return {item["title"].strip().lower() for item in resp.json().get("items", [])}


def inyectar_afiliado(url_original: str, tag: str) -> str:
    """Limpia parametros de rastreo previos e inyecta el tag de afiliado."""
    partes = urlsplit(url_original.strip())
    if partes.scheme not in ("http", "https"):
        return ""
    params_filtrados = [
        (k, v)
        for k, v in parse_qsl(partes.query)
        if not k.lower().startswith("utm_") and k.lower() not in ("tag", "ref", "ascsubtag")
    ]
    params_filtrados.append(("tag", tag))
    return urlunsplit((partes.scheme, partes.netloc, partes.path, urlencode(params_filtrados), ""))


def limpiar_texto(raw_html: str, max_len: int = 220) -> str:
    sin_tags = re.sub(r"<[^>]+>", " ", raw_html or "")
    limpio = re.sub(r"\s+", " ", html.unescape(sin_tags)).strip()
    if len(limpio) <= max_len:
        return limpio or "Oferta destacada seleccionada automáticamente."
    return limpio[: max_len - 3].rsplit(" ", 1)[0] + "..."


def extraer_url_imagen(entrada: ET.Element, html_contenido: str) -> str:
    # 1. Busca en <enclosure> o <media:content> / <media:thumbnail>
    for elem in entrada.iter():
        tag_local = elem.tag.split("}")[-1].lower()
        if tag_local in ("enclosure", "content", "thumbnail"):
            url = elem.attrib.get("url", "")
            tipo = elem.attrib.get("type", "")
            if url.startswith("http") and (not tipo or tipo.startswith("image/")):
                return url

    # 2. Busca la primera etiqueta <img src="..."> dentro del HTML del feed
    match = re.search(r'<img[^>]+src=["\'](https?://[^"\']+)["\']', html_contenido, re.IGNORECASE)
    return match.group(1) if match else ""


def descargar_imagen_valida(url_img: str) -> str | None:
    """Descarga la imagen a un archivo temporal y valida sus magic bytes."""
    if not url_img:
        return None
    try:
        resp = requests.get(url_img, headers=HEADERS_HTTP, timeout=20)
        if resp.status_code != 200 or len(resp.content) < 512:
            return None
        cabecera = resp.content[:12]
        if cabecera.startswith(b"\x89PNG\r\n\x1a\n"):
            ext = ".png"
        elif cabecera.startswith(b"\xff\xd8\xff"):
            ext = ".jpg"
        elif cabecera[:4] == b"RIFF" and cabecera[8:12] == b"WEBP":
            ext = ".webp"
        else:
            return None

        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=ext)
        tmp.write(resp.content)
        tmp.close()
        return tmp.name
    except requests.RequestException:
        return None


def parsear_feed(url_feed: str) -> list[dict]:
    resp = requests.get(url_feed, headers=HEADERS_HTTP, timeout=25)
    resp.raise_for_status()
    raiz = ET.fromstring(resp.content)
    resultados = []

    # Soporta tanto RSS 2.0 (<item>) como Atom (<entry>)
    entradas = [el for el in raiz.iter() if el.tag.split("}")[-1].lower() in ("item", "entry")]

    for entrada in entradas:
        titulo = ""
        enlace = ""
        cuerpo_html = ""

        for hijo in entrada:
            nombre = hijo.tag.split("}")[-1].lower()
            if nombre == "title" and hijo.text:
                titulo = html.unescape(hijo.text).strip()
            elif nombre == "link":
                enlace = (hijo.attrib.get("href") or hijo.text or "").strip()
            elif nombre in ("description", "summary", "content", "encoded") and hijo.text:
                if len(hijo.text) > len(cuerpo_html):
                    cuerpo_html = hijo.text

        img_url = extraer_url_imagen(entrada, cuerpo_html)
        if titulo and enlace and img_url:
            resultados.append(
                {
                    "title": titulo[:140],
                    "description": limpiar_texto(cuerpo_html),
                    "url": enlace,
                    "image_url": img_url,
                }
            )
    return resultados


def main():
    parser = argparse.ArgumentParser(description="Recolector y publicador multi-nicho")
    parser.add_argument("--max-por-nicho", type=int, default=2, help="Máximo de items nuevos a subir por nicho")
    args = parser.parse_args()

    email = os.getenv("AFILIADOS_EMAIL")
    password = os.getenv("AFILIADOS_PASSWORD")
    if not email or not password:
        sys.exit("Faltan las variables de entorno AFILIADOS_EMAIL y AFILIADOS_PASSWORD")

    print("1/3 Autenticando y descargando índice de productos existentes...")
    token = obtener_token(email, password)
    existentes = obtener_titulos_existentes()
    total_subidos = 0

    for nicho, feed_url in NICHOS_FEEDS.items():
        print(f"\n2/3 Explorando nicho [{nicho}] -> {feed_url}")
        try:
            candidatos = parsear_feed(feed_url)
        except Exception as err:
            print(f"  [Aviso] No se pudo leer el feed de {nicho}: {err}")
            continue

        subidos_nicho = 0
        for item in candidatos:
            if subidos_nicho >= args.max_por_nicho:
                break
            if item["title"].lower() in existentes:
                continue

            url_monetizada = inyectar_afiliado(item["url"], AFFILIATE_TAG)
            if not url_monetizada:
                continue

            ruta_tmp = descargar_imagen_valida(item["image_url"])
            if not ruta_tmp:
                continue

            try:
                creado = publicar_item(
                    token=token,
                    title=item["title"],
                    description=item["description"],
                    niche=nicho,
                    url=url_monetizada,
                    image_path=ruta_tmp,
                )
                existentes.add(item["title"].lower())
                subidos_nicho += 1
                total_subidos += 1
                print(f"  + Publicado [{nicho}] ID {creado.get('id')}: {item['title']}")
            except SystemExit as err:
                print(f"  ! Error subiendo '{item['title']}': {err}")
            finally:
                if os.path.exists(ruta_tmp):
                    os.remove(ruta_tmp)

    print(f"\n3/3 Proceso completado. Nuevos productos publicados: {total_subidos}")


if __name__ == "__main__":
    main()
