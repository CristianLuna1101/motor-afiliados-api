import argparse
import html
import os
import re
import sys
import tempfile
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from publicar import API_URL, TIMEOUT, obtener_token, publicar_item

# El tag de Amazon Afiliados es publico (va en cada enlace); AFFILIATE_TAG permite sobrescribirlo
AFFILIATE_TAG = (os.getenv("AFFILIATE_TAG") or "cristianlun06-21").strip()
TAG_VALIDO = re.compile(r"^[a-z0-9][a-z0-9-]*-21$")

FEEDS_CHOLLOMETRO = [
    "https://www.chollometro.com/rss",
    "https://www.chollometro.com/rss/nuevos",
]

TIENDAS_SOPORTADAS = (
    "amazon",
    "pccomponentes",
    "mediamarkt",
    "aliexpress",
    "decathlon",
    "el corte ingles",
    "fnac",
    "miravia",
    "ebay",
)

HEADERS_HTTP = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "application/rss+xml, application/xml, text/xml;q=0.9, */*;q=0.8",
    "Accept-Language": "es-ES,es;q=0.9",
}


def obtener_titulos_existentes() -> set[str]:
    resp = requests.get(f"{API_URL}/items", params={"limit": 100}, timeout=TIMEOUT)
    if resp.status_code != 200:
        sys.exit(f"Error al consultar catalogo existente ({resp.status_code}): {resp.text}")
    return {item["title"].strip().lower() for item in resp.json().get("items", [])}


def clasificar_nicho(categoria_xml: str, titulo: str) -> str:
    texto = f"{categoria_xml} {titulo}".lower()
    if any(k in texto for k in ("videojuego", "consola", "playstation", "ps5", "xbox", "nintendo", "switch", "steam", "gaming", "rtx")):
        return "gaming"
    if any(k in texto for k in ("hogar", "cocina", "aspirador", "freidora", "cafetera", "bricolaje", "herramienta", "jardín", "colchón", "electrodoméstic", "plancha", "luces")):
        return "hogar"
    if any(k in texto for k in ("deporte", "fitness", "gimnasio", "ciclismo", "bicicleta", "running", "zapatillas", "montaña", "senderismo", "camping")):
        return "deporte"
    if any(k in texto for k in ("electrónica", "informática", "telefonía", "móvil", "portátil", "tablet", "auricular", "altavoz", "televisor", "smart tv", "monitor", "ssd", "cargador", "buds")):
        return "tecnologia"
    return ""


def resolver_url_tienda(deal_id: str) -> str:
    visit_url = f"https://www.chollometro.com/visit/threadmain/{deal_id}"
    try:
        with requests.get(visit_url, headers=HEADERS_HTTP, allow_redirects=True, stream=True, timeout=15) as resp:
            url_final = resp.url
        dominio = urlsplit(url_final).netloc.lower()
        if not dominio or "chollometro.com" in dominio:
            return ""
        return url_final
    except requests.RequestException:
        return ""


def inyectar_afiliado(url_tienda: str, tag: str) -> str:
    partes = urlsplit(url_tienda)
    if partes.scheme not in ("http", "https"):
        return ""
    params_filtrados = [
        (k, v)
        for k, v in parse_qsl(partes.query)
        if not k.lower().startswith(("utm_", "aff_"))
        and k.lower()
        not in (
            "tag",
            "ref",
            "ascsubtag",
            "linkcode",
            "camp",
            "creative",
            "psc",
            "smid",
            "dp",
            "sk",
            "tt",
            "terminal_id",
            "afsmartredirect",
        )
    ]
    if "amazon." in partes.netloc.lower():
        params_filtrados.append(("tag", tag))
    return urlunsplit((partes.scheme, partes.netloc, partes.path, urlencode(params_filtrados), ""))


def precio_a_numero(precio: str) -> float | None:
    """'19,99€' | '1.299,00 €' | '2.499€' | '1,299.00' -> float; None si no se puede interpretar.

    El ultimo separador es decimal solo si le siguen 1-2 digitos; el resto son de miles.
    """
    texto = re.sub(r"[^\d.,]", "", precio or "")
    if not re.search(r"\d", texto):
        return None
    corte = max(texto.rfind("."), texto.rfind(","))
    if corte != -1 and 1 <= len(texto) - corte - 1 <= 2:
        texto = re.sub(r"[.,]", "", texto[:corte]) + "." + texto[corte + 1:]
    else:
        texto = re.sub(r"[.,]", "", texto)
    try:
        valor = float(texto)
    except ValueError:
        return None
    return valor if valor >= 0 else None


def limpiar_descripcion(raw_html: str, tienda: str, max_len: int = 220) -> str:
    """Texto plano sin precio ni tienda al inicio: ya van en los campos price y store."""
    sin_tags = re.sub(r"<[^>]+>", " ", raw_html or "")
    limpio = re.sub(r"\s+", " ", html.unescape(sin_tags)).strip()
    # Chollometro empieza con "21,90€ - Amazon"; Amazon añade "Acerca de este producto"
    limpio = re.sub(rf"^[\d.,]+\s*€?\s*[-–·]\s*{re.escape(tienda)}\s*", "", limpio, flags=re.IGNORECASE)
    limpio = re.sub(r"^Acerca de este producto\s*[•·:-]?\s*", "", limpio, flags=re.IGNORECASE)
    texto_completo = limpio or f"Oferta en {tienda}."
    if len(texto_completo) <= max_len:
        return texto_completo
    return texto_completo[: max_len - 3].rsplit(" ", 1)[0] + "..."


def descargar_imagen_valida(url_img: str) -> str | None:
    if not url_img:
        return None
    url_hd = re.sub(r"/re/\d+x\d+/qt/\d+/", "/re/768x768/qt/80/", url_img)
    candidatas = [url_hd, url_img] if url_hd != url_img else [url_img]

    for candidata in candidatas:
        try:
            resp = requests.get(candidata, headers=HEADERS_HTTP, timeout=15)
            if resp.status_code != 200 or len(resp.content) < 512:
                continue
            cabecera = resp.content[:12]
            if cabecera.startswith(b"\x89PNG\r\n\x1a\n"):
                ext = ".png"
            elif cabecera.startswith(b"\xff\xd8\xff"):
                ext = ".jpg"
            elif cabecera[:4] == b"RIFF" and cabecera[8:12] == b"WEBP":
                ext = ".webp"
            else:
                continue

            tmp = tempfile.NamedTemporaryFile(delete=False, suffix=ext)
            tmp.write(resp.content)
            tmp.close()
            return tmp.name
        except requests.RequestException:
            continue
    return None


def parsear_feed_chollometro(url_feed: str) -> list[dict]:
    resp = requests.get(url_feed, headers=HEADERS_HTTP, timeout=20)
    resp.raise_for_status()
    raiz = ET.fromstring(resp.content)
    ofertas = []

    for it in raiz.findall(".//item"):
        titulo = html.unescape((it.findtext("title") or "").strip())
        if not titulo or "recopilatorio" in titulo.lower():
            continue

        merchant_el = next((el for el in it if el.tag.split("}")[-1] == "merchant"), None)
        if merchant_el is None:
            continue

        tienda = merchant_el.attrib.get("name", "").strip()
        precio = merchant_el.attrib.get("price", "").strip()
        if not any(t in tienda.lower() for t in TIENDAS_SOPORTADAS):
            continue

        categoria = (it.findtext("category") or "").strip()
        nicho = clasificar_nicho(categoria, titulo)
        if not nicho:
            continue

        guid = (it.findtext("guid") or it.findtext("link") or "").strip()
        match_id = re.search(r"-(\d+)(?:\?|$)", guid)
        if not match_id:
            continue

        img_url = ""
        for el in it:
            if el.tag.split("}")[-1] in ("content", "thumbnail") and el.attrib.get("url"):
                img_url = el.attrib["url"].strip()
                break

        if img_url:
            ofertas.append(
                {
                    "deal_id": match_id.group(1),
                    "title": titulo[:140],
                    "description": limpiar_descripcion(it.findtext("description") or "", tienda),
                    "niche": nicho,
                    "tienda": tienda,
                    "precio": precio,
                    "image_url": img_url,
                }
            )
    return ofertas


def cargar_env(ruta: str) -> None:
    """Lee CLAVE=valor de un .env (sin dependencias) sin pisar variables ya definidas en el entorno."""
    try:
        lineas = Path(ruta).read_text(encoding="utf-8-sig").splitlines()
    except OSError as err:
        sys.exit(f"No se pudo leer {ruta}: {err}")
    for linea in lineas:
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        clave, valor = (p.strip() for p in linea.split("=", 1))
        if len(valor) >= 2 and valor[0] == valor[-1] and valor[0] in "\"'":
            valor = valor[1:-1]
        if clave and clave not in os.environ:
            os.environ[clave] = valor


def main():
    parser = argparse.ArgumentParser(description="Recolector de productos individuales reales")
    parser.add_argument("--max-por-nicho", type=int, default=2, help="Máximo de productos nuevos por nicho")
    parser.add_argument("--env-file", default=None,
                        help="Archivo .env del que leer AFILIADOS_EMAIL / AFILIADOS_PASSWORD (y opcionalmente AFFILIATE_TAG)")
    args = parser.parse_args()
    if args.env_file:
        cargar_env(args.env_file)
    tag = (os.getenv("AFFILIATE_TAG") or AFFILIATE_TAG).strip()

    if not TAG_VALIDO.match(tag) or tag == "tu-tag-21":
        sys.exit(f"AFFILIATE_TAG invalido ({tag!r}): debe ser tu tag real de Amazon.es, ej. tunombre-21")

    email = os.getenv("AFILIADOS_EMAIL")
    password = os.getenv("AFILIADOS_PASSWORD")
    if not email or not password:
        sys.exit("Faltan las variables de entorno AFILIADOS_EMAIL y AFILIADOS_PASSWORD")

    print("1/3 Autenticando y descargando índice de productos existentes...")
    token = obtener_token(email, password)
    existentes = obtener_titulos_existentes()
    subidos_por_nicho = defaultdict(int)
    total_subidos = 0

    for feed_url in FEEDS_CHOLLOMETRO:
        print(f"\n2/3 Analizando feed de productos -> {feed_url}")
        try:
            candidatos = parsear_feed_chollometro(feed_url)
        except Exception as err:
            print(f"  [Aviso] Feed omitido: {err}")
            continue

        for item in candidatos:
            nicho = item["niche"]
            if subidos_por_nicho[nicho] >= args.max_por_nicho:
                continue
            if item["title"].lower() in existentes:
                continue

            url_bruta = resolver_url_tienda(item["deal_id"])
            if not url_bruta:
                continue

            url_monetizada = inyectar_afiliado(url_bruta, tag)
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
                    price=precio_a_numero(item["precio"]),
                    store=item["tienda"],
                )
                existentes.add(item["title"].lower())
                subidos_por_nicho[nicho] += 1
                total_subidos += 1
                print(f"  + [{nicho}] ID {creado.get('id')} ({item['precio']} - {item['tienda']}): {item['title']}")
                print(f"    -> Enlace final: {url_monetizada}")
            except SystemExit as err:
                print(f"  ! Error subiendo '{item['title']}': {err}")
            finally:
                if os.path.exists(ruta_tmp):
                    os.remove(ruta_tmp)

    print(f"\n3/3 Proceso completado. Nuevos productos individuales publicados: {total_subidos}")


if __name__ == "__main__":
    main()
