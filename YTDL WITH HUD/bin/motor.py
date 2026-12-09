"""Motor de descargas: usa yt-dlp como librería (sin interfaz gráfica)."""
import json
import os
import re
import sys
from pathlib import Path

import yt_dlp
from yt_dlp.utils import DownloadCancelled

CONFIG_ARCHIVO = Path.home() / ".descargador_multimedia.json"

MODOS = ["Música", "Video"]
FORMATOS_AUDIO = ["mp3", "m4a", "opus", "flac", "wav"]
CALIDADES_AUDIO = {
    "Mejor": "0",
    "320 kbps": "320",
    "256 kbps": "256",
    "192 kbps": "192",
    "128 kbps": "128",
}
RESOLUCIONES = {
    "Mejor disponible": None,
    "4K (2160p)": 2160,
    "1440p": 1440,
    "1080p": 1080,
    "720p": 720,
    "480p": 480,
    "360p": 360,
}
FORMATOS_VIDEO = ["mp4", "mkv"]

DEFAULTS = {
    "modo": "Música",
    # Vacías a propósito: la primera vez, la app pide elegir la carpeta.
    "carpeta_musica": "",
    "carpeta_video": "",
    # música
    "m_formato": "mp3",
    "m_calidad": "Mejor",
    "m_meta": True,
    "m_thumb": True,
    # video
    "v_res": "Mejor disponible",
    "v_formato": "mp4",
    "v_compat": True,
    "v_subs": False,
    "v_meta": True,
    "v_thumb": False,
    # comunes
    "playlist": False,
    "detalles": False,
}


# ---------------------------------------------------------------- ajustes
def cargar_config():
    cfg = dict(DEFAULTS)
    try:
        datos = json.loads(CONFIG_ARCHIVO.read_text(encoding="utf-8"))
        if isinstance(datos, dict):
            cfg.update({k: v for k, v in datos.items() if k in DEFAULTS})
    except Exception:
        pass
    # Si el archivo trae valores que ya no existen, vuelve a los de fábrica.
    if cfg["modo"] not in MODOS:
        cfg["modo"] = DEFAULTS["modo"]
    if cfg["m_formato"] not in FORMATOS_AUDIO:
        cfg["m_formato"] = DEFAULTS["m_formato"]
    if cfg["m_calidad"] not in CALIDADES_AUDIO:
        cfg["m_calidad"] = DEFAULTS["m_calidad"]
    if cfg["v_res"] not in RESOLUCIONES:
        cfg["v_res"] = DEFAULTS["v_res"]
    if cfg["v_formato"] not in FORMATOS_VIDEO:
        cfg["v_formato"] = DEFAULTS["v_formato"]
    return cfg


def guardar_config(cfg):
    try:
        CONFIG_ARCHIVO.write_text(
            json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


# ------------------------------------------------------------ herramientas
def _nombre_exe(nombre):
    return nombre + (".exe" if os.name == "nt" else "")


def carpeta_binarios():
    """Dentro del .exe, los binarios se extraen en _MEIPASS; en desarrollo,
    se buscan en la carpeta 'bin' junto a este archivo."""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parent / "bin"


def ubicar_herramientas():
    """Devuelve (carpeta_de_ffmpeg, ruta_de_deno); None si no están empaquetados
    (entonces yt-dlp los busca en el PATH del sistema)."""
    base = carpeta_binarios()
    ffmpeg_dir = str(base) if (base / _nombre_exe("ffmpeg")).exists() else None
    deno = base / _nombre_exe("deno")
    return ffmpeg_dir, (str(deno) if deno.exists() else None)


# --------------------------------------------------------------- opciones
def construir_opciones(modo, cfg, carpeta, ffmpeg_dir=None, deno_path=None):
    """Traduce los ajustes de la interfaz a opciones de yt-dlp."""
    o = {
        "paths": {"home": carpeta},
        "outtmpl": "%(title)s.%(ext)s",
        "noplaylist": not cfg.get("playlist", False),
        "retries": 5,
        "fragment_retries": 5,
        "noprogress": True,
    }
    if ffmpeg_dir:
        o["ffmpeg_location"] = ffmpeg_dir
    if deno_path:
        o["js_runtimes"] = {"deno": {"path": deno_path}}

    pps = []

    if modo == "Música":
        fmt = cfg["m_formato"]
        o["format"] = "bestaudio/best"
        pps.append({
            "key": "FFmpegExtractAudio",
            "preferredcodec": fmt,
            "preferredquality": CALIDADES_AUDIO.get(cfg["m_calidad"], "0"),
        })
        if cfg.get("m_meta"):
            pps.append({"key": "FFmpegMetadata", "add_chapters": True, "add_metadata": True})
        if cfg.get("m_thumb") and fmt != "wav":  # wav no admite portada
            o["writethumbnail"] = True
            pps.append({"key": "EmbedThumbnail", "already_have_thumbnail": False})
    else:
        altura = RESOLUCIONES.get(cfg["v_res"])
        filtro = f"[height<={altura}]" if altura else ""
        contenedor = cfg["v_formato"]
        if contenedor == "mp4" and cfg.get("v_compat"):
            # H.264 + AAC: se reproduce en cualquier dispositivo.
            o["format"] = f"bv*{filtro}[vcodec^=avc1]+ba[ext=m4a]/bv*{filtro}+ba/b{filtro}/b"
        else:
            o["format"] = f"bv*{filtro}+ba/b{filtro}/b"
        o["merge_output_format"] = contenedor
        if cfg.get("v_subs"):
            o["writesubtitles"] = True
            o["subtitleslangs"] = ["es.*", "en.*"]
            pps.append({"key": "FFmpegEmbedSubtitle", "already_have_subtitle": False})
        if cfg.get("v_meta"):
            pps.append({"key": "FFmpegMetadata", "add_chapters": True, "add_metadata": True})
        if cfg.get("v_thumb"):
            o["writethumbnail"] = True
            pps.append({"key": "EmbedThumbnail", "already_have_thumbnail": False})

    o["postprocessors"] = pps
    return o


# ------------------------------------------------------------------ util
_ANSI = re.compile(r"\x1b\[[0-9;]*m")


def _limpiar(texto):
    texto = _ANSI.sub("", str(texto)).strip()
    return texto[7:] if texto.startswith("ERROR: ") else texto


def _bytes(n):
    n = float(n or 0)
    for unidad in ("B", "KB", "MB", "GB"):
        if n < 1024 or unidad == "GB":
            return f"{n:.1f} {unidad}" if unidad != "B" else f"{n:.0f} B"
        n /= 1024


def _tiempo(seg):
    seg = int(seg or 0)
    m, s = divmod(seg, 60)
    h, m = divmod(m, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def mensaje_amigable(e):
    txt = _limpiar(e)
    bajo = txt.lower()
    if "ffprobe" in bajo or "ffmpeg" in bajo:
        return "Falló el procesado con ffmpeg. " + txt[:200]
    if "not a bot" in bajo or "sign in to confirm" in bajo:
        return "YouTube pidió verificación anti-bot. Espera un rato o prueba desde otra red."
    if "unsupported url" in bajo:
        return "Ese enlace no es compatible."
    if "private video" in bajo or "video unavailable" in bajo:
        return "El video es privado o no está disponible."
    if "getaddrinfo" in bajo or "unable to download" in bajo or "timed out" in bajo:
        return "No se pudo conectar. Revisa tu conexión a internet."
    return txt[:300]


class _Registro:
    """Logger de yt-dlp: reenvía sus mensajes a la interfaz."""

    def __init__(self, emitir):
        self.emitir = emitir

    def debug(self, msg):
        if not str(msg).startswith("[debug]"):
            self.info(msg)

    def info(self, msg):
        self.emitir("log", _limpiar(msg))

    def warning(self, msg):
        self.emitir("log", "Aviso: " + _limpiar(msg))

    def error(self, msg):
        self.emitir("log", "Error: " + _limpiar(msg))


_NOMBRES_PP = {
    "ExtractAudio": "Convirtiendo audio…",
    "Merger": "Uniendo video y audio…",
    "VideoRemuxer": "Preparando archivo…",
    "EmbedThumbnail": "Incrustando miniatura…",
    "Metadata": "Escribiendo metadatos…",
    "EmbedSubtitle": "Incrustando subtítulos…",
}


# --------------------------------------------------------------- ejecución
def ejecutar(urls, modo, cfg, carpeta, emitir, cancelado):
    """Descarga los enlaces uno tras otro.

    emitir(tipo, ...) recibe: ("log", texto), ("estado", texto),
    ("progreso", fracción, texto). cancelado es un threading.Event.
    Devuelve (errores, fue_cancelado, ultimo_error)."""
    ffmpeg_dir, deno_path = ubicar_herramientas()
    total = len(urls)
    errores = 0
    ultimo_error = ""

    def hook(d):
        if cancelado.is_set():
            raise DownloadCancelled("Cancelado por el usuario")
        if d.get("status") == "downloading":
            tot = d.get("total_bytes") or d.get("total_bytes_estimate")
            hecho = d.get("downloaded_bytes") or 0
            frac = (hecho / tot) if tot else 0.0
            partes = [f"{frac * 100:.0f}%"]
            if d.get("speed"):
                partes.append(_bytes(d["speed"]) + "/s")
            if d.get("eta") is not None:
                partes.append("quedan " + _tiempo(d["eta"]))
            titulo = (d.get("info_dict") or {}).get("title") or ""
            texto = "  ·  ".join(partes)
            if titulo:
                texto = (titulo[:55] + "…" if len(titulo) > 55 else titulo) + "   —   " + texto
            emitir("progreso", frac, texto)
        elif d.get("status") == "finished":
            emitir("progreso", 1.0, "Procesando archivo…")

    def pp_hook(d):
        if cancelado.is_set():
            raise DownloadCancelled("Cancelado por el usuario")
        if d.get("status") == "started":
            emitir("progreso", 1.0, _NOMBRES_PP.get(d.get("postprocessor"), "Procesando…"))

    for i, url in enumerate(urls, 1):
        if cancelado.is_set():
            break
        emitir("estado", f"Descargando {i} de {total}" if total > 1 else "Descargando…")
        emitir("progreso", 0.0, "Preparando…")
        emitir("log", f"\n=== ({i}/{total}) {url} ===")

        opts = construir_opciones(modo, cfg, carpeta, ffmpeg_dir, deno_path)
        opts.update({
            "quiet": True,
            "logger": _Registro(emitir),
            "progress_hooks": [hook],
            "postprocessor_hooks": [pp_hook],
        })
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                codigo = ydl.download([url])
            if codigo:
                errores += 1
                ultimo_error = ultimo_error or "yt-dlp terminó con errores (ver detalles)."
        except Exception as e:  # noqa: BLE001
            if cancelado.is_set() or isinstance(e, DownloadCancelled):
                break
            errores += 1
            ultimo_error = mensaje_amigable(e)
            emitir("log", "Falló: " + ultimo_error)

    return errores, cancelado.is_set(), ultimo_error
