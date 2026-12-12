import argparse
import html
import os
import re
import sys
import tempfile
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path
from urllib.parse import parse_qs, parse_qsl, urlencode, urlsplit, urlunsplit

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from publicar import API_URL, TIMEOUT, obtener_token, publicar_item

AFFILIATE_TAG = os.getenv("AFFILIATE_TAG", "tu-tag-21")

# Fuentes RSS activas (url_feed, nicho_por_defecto)
FEEDS_FUENTES = [
    ("https://www.compradiccion.com/index.xml", "tecnologia"),
    ("https://www.xataka.com/index.xml", "tecnologia"),
    ("https://www.vidaextra.com/index.xml", "gaming"),
    ("https://www.vitonica.com/index.xml", "deporte"),
    ("https://decoracion.trendencias.com/index.xml", "hogar"),
]

TIENDAS_SOPORTADAS = (
    "amazon.es",
    "amzn.to",
    "pccomponentes.com",
    "mediamarkt.es",
    "ebay.es",
    "aliexpress.com",
    "decathlon.es",
    "elcorteingles.es",
    "fnac.es",
    "miravia.es",
)

HEADERS_HTTP = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36",
    "Accept": "application/rss+xml, application/xml, text/xml;q=0.9, */*;q=0.8",
}


def obtener_titulos_existentes() -> set[str]:
    resp = requests.get(f"{API_URL}/items", params={"limit": 100}, timeout=TIMEOUT)
    if resp.status_code != 200:
        sys.exit(f"Error al consultar catalogo existente ({resp.status_code}): {resp.text}")
    return {item["title"].strip().lower() for item in resp.json().get("items", [])}


def clasificar_nicho(categorias_xml: list[str], defecto: str) -> str:
    texto = " ".join(categorias_xml).lower()
    if any(k in texto for k in ("consola", "videojuego", "gaming", "pc gaming")):
        return "gaming"
    if any(k in texto for k in ("deporte", "fitness", "running", "ciclismo", "salud")):
        return "deporte"
    if any(k in texto for k in ("hogar", "electrodoméstic", "electrodomestic", "cocina", "decoraci")):
        return "hogar"
    return defecto


def desenvolver_url(url_bruta: str) -> str:
    limpia = html.unescape(url_bruta).strip()
    partes = urlsplit(limpia)
    if "redirect" in partes.path.lower() or "webedia-afilia" in partes.netloc.lower():
        qs = parse_qs(partes.query)
        if "url" in qs and qs["url"]:
            return qs["url"][0].strip()
    return limpia


def extraer_enlace_tienda(html_contenido: str) -> str:
    enlaces_brutos = re.findall(r'href=["\'](https?://[^"\']+)["\']', html_contenido, re.IGNORECASE)
    candidatos_tienda = []

    for bruto in enlaces_brutos:
        real = desenvolver_url(bruto)
        dominio = urlsplit(real).netloc.lower()
        if any(tienda in dominio for tienda in TIENDAS_SOPORTADAS):
            if urlsplit(real).path not in ("", "/"):
                candidatos_tienda.append(real)

    for url in candidatos_tienda:
        if "amazon.es" in urlsplit(url).netloc.lower():
            return url
    return candidatos_tienda[0] if candidatos_tienda else ""


def inyectar_afiliado(url_tienda: str, tag: str) -> str:
    partes = urlsplit(url_tienda)
    if partes.scheme not in ("http", "https"):
        return ""
    params_filtrados = [
        (k, v)
        for k, v in parse_qsl(partes.query)
        if not k.lower().startswith("utm_")
        and k.lower() not in ("tag", "ref", "ascsubtag", "linkcode", "camp", "creative", "psc")
    ]
    params_filtrados.append(("tag", tag))
    return urlunsplit((partes.scheme, partes.netloc, partes.path, urlencode(params_filtrados), ""))


def limpiar_texto(raw_html: str, max_len: int = 220) -> str:
    sin_tags = re.sub(r"<[^>]+>", " ", raw_html or "")
    limpio = re.sub(r"\s+", " ", html.unescape(sin_tags)).strip()
    if len(limpio) <= max_len:
        return limpio or "Oferta destacada en tienda seleccionada."
    return limpio[: max_len - 3].rsplit(" ", 1)[0] + "..."


def extraer_url_imagen(entrada: ET.Element, html_contenido: str) -> str:
    for elem in entrada.iter():
        tag_local = elem.tag.split("}")[-1].lower()
        if tag_local in ("enclosure", "content", "thumbnail"):
            url = elem.attrib.get("url", "")
            tipo = elem.attrib.get("type", "")
            if url.startswith("http") and (not tipo or tipo.startswith("image/")):
                return url

    match = re.search(r'<img[^>]+src=["\'](https?://[^"\']+)["\']', html_contenido, re.IGNORECASE)
    return match.group(1) if match else ""


def descargar_imagen_valida(url_img: str) -> str | None:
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


def parsear_feed_ofertas(url_feed: str, nicho_defecto: str) -> list[dict]:
    resp = requests.get(url_feed, headers=HEADERS_HTTP, timeout=25)
    resp.raise_for_status()
    raiz = ET.fromstring(resp.content)
    resultados = []

    entradas = [el for el in raiz.iter() if el.tag.split("}")[-1].lower() in ("item", "entry")]

    for entrada in entradas:
        titulo = ""
        cuerpo_html = ""
        categorias = []

        for hijo in entrada:
            nombre = hijo.tag.split("}")[-1].lower()
            if nombre == "title" and hijo.text:
                titulo = html.unescape(hijo.text).strip()
            elif nombre == "category" and hijo.text:
                categorias.append(hijo.text.strip())
            elif nombre in ("description", "summary", "content", "encoded") and hijo.text:
                if len(hijo.text) > len(cuerpo_html):
                    cuerpo_html = hijo.text

        url_tienda = extraer_enlace_tienda(cuerpo_html)
        if not url_tienda:
            continue

        img_url = extraer_url_imagen(entrada, cuerpo_html)
        if titulo and img_url:
            resultados.append(
                {
                    "title": titulo[:140],
                    "description": limpiar_texto(cuerpo_html),
                    "niche": clasificar_nicho(categorias, nicho_defecto),
                    "store_url": url_tienda,
                    "image_url": img_url,
                }
            )
    return resultados


def main():
    parser = argparse.ArgumentParser(description="Recolector de ofertas reales multi-nicho")
    parser.add_argument("--max-por-nicho", type=int, default=2, help="Máximo de ofertas nuevas por nicho")
    args = parser.parse_args()

    email = os.getenv("AFILIADOS_EMAIL")
    password = os.getenv("AFILIADOS_PASSWORD")
    if not email or not password:
        sys.exit("Faltan las variables de entorno AFILIADOS_EMAIL y AFILIADOS_PASSWORD")

    print("1/3 Autenticando y descargando índice de productos existentes...")
    token = obtener_token(email, password)
    existentes = obtener_titulos_existentes()
    subidos_por_nicho = defaultdict(int)
    total_subidos = 0

    for feed_url, nicho_defecto in FEEDS_FUENTES:
        print(f"\n2/3 Analizando feed -> {feed_url}")
        try:
            candidatos = parsear_feed_ofertas(feed_url, nicho_defecto)
        except Exception as err:
            print(f"  [Aviso] Feed omitido: {err}")
            continue

        for item in candidatos:
            nicho = item["niche"]
            if subidos_por_nicho[nicho] >= args.max_por_nicho:
                continue
            if item["title"].lower() in existentes:
                continue

            url_monetizada = inyectar_afiliado(item["store_url"], AFFILIATE_TAG)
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
                subidos_por_nicho[nicho] += 1
                total_subidos += 1
                print(f"  + Oferta [{nicho}] ID {creado.get('id')}: {item['title']}")
                print(f"    -> Enlace tienda: {url_monetizada}")
            except SystemExit as err:
                print(f"  ! Error subiendo '{item['title']}': {err}")
            finally:
                if os.path.exists(ruta_tmp):
                    os.remove(ruta_tmp)

    print(f"\n3/3 Proceso completado. Nuevas ofertas publicadas: {total_subidos}")


if __name__ == "__main__":
    main()
