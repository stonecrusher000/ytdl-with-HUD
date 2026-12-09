"""Construye Descargador.exe: un solo archivo con yt-dlp, ffmpeg y Deno dentro.

Solo hay que ejecutarlo una vez (doble clic en construir.bat). Para actualizar
yt-dlp en el futuro, se vuelve a ejecutar y reconstruye el .exe con la última versión.
"""
import importlib.metadata
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
BIN = AQUI / "bin"          # caché de ffmpeg/ffprobe/deno (se descargan una sola vez)
BUILD = AQUI / "build"
SALIDA = AQUI / "salida"

FFMPEG_URLS = [
    "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip",
    "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip",
]
DENO_URLS = [
    "https://github.com/denoland/deno/releases/latest/download/deno-x86_64-pc-windows-msvc.zip",
]

# Paquetes que PyInstaller no detecta solo (yt-dlp carga muchas cosas dinámicamente).
PAQUETES = ["customtkinter", "yt_dlp", "yt_dlp_ejs", "mutagen", "certifi",
            "Cryptodome", "websockets", "brotli"]


def paso(texto):
    print(f"\n=== {texto} ===")


def descargar(urls, destino):
    for url in urls:
        try:
            print("Descargando", url)
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=60) as r, open(destino, "wb") as f:
                total = int(r.headers.get("Content-Length") or 0)
                hecho = 0
                while True:
                    bloque = r.read(1 << 20)
                    if not bloque:
                        break
                    f.write(bloque)
                    hecho += len(bloque)
                    if total:
                        print(f"\r  {hecho * 100 // total}%   ", end="", flush=True)
            print()
            return True
        except Exception as e:  # noqa: BLE001
            print("\n  falló:", e)
    return False


def asegurar(nombres, urls, etiqueta):
    faltan = [n for n in nombres if not (BIN / n).exists()]
    if not faltan:
        print(f"{etiqueta}: ya está en la carpeta bin")
        return
    with tempfile.TemporaryDirectory() as tmp:
        zip_path = Path(tmp) / "descarga.zip"
        if not descargar(urls, zip_path):
            sys.exit(f"\nNo se pudo descargar {etiqueta}. Descárgalo a mano y copia "
                     f"{', '.join(faltan)} dentro de la carpeta bin.")
        with zipfile.ZipFile(zip_path) as z:
            for miembro in z.namelist():
                base = os.path.basename(miembro)
                if base.lower() in faltan and not miembro.endswith("/"):
                    with z.open(miembro) as origen, open(BIN / base.lower(), "wb") as destino:
                        shutil.copyfileobj(origen, destino)
                    print("  extraído:", base)
    for n in nombres:
        if not (BIN / n).exists():
            sys.exit(f"\nNo se encontró {n} dentro de la descarga de {etiqueta}.")


# ------------------------------------------------- arranque propio de PyInstaller
# Los antivirus reconocen el "arranque" (bootloader) precompilado de PyInstaller porque
# es idéntico en miles de programas, muchos de ellos malware. Compilarlo uno mismo
# desde el código fuente genera un arranque distinto y suele reducir las detecciones.
VSWHERE = (Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))
           / "Microsoft Visual Studio" / "Installer" / "vswhere.exe")
MARCA_BOOTLOADER = BIN / "bootloader_compilado.txt"
URL_BUILD_TOOLS = "https://visualstudio.microsoft.com/visual-cpp-build-tools/"


def preguntar(texto):
    try:
        return input(texto + " (s/n): ").strip().lower().startswith("s")
    except EOFError:
        return False


def detectar_compilador():
    """'msvc' (Visual Studio Build Tools), 'mingw' (MinGW-w64) o None."""
    if VSWHERE.exists():
        r = subprocess.run(
            [str(VSWHERE), "-latest", "-products", "*", "-requires",
             "Microsoft.VisualStudio.Component.VC.Tools.x86.x64",
             "-property", "installationPath"],
            capture_output=True, text=True)
        if r.stdout.strip():
            return "msvc"
    if shutil.which("gcc"):
        r = subprocess.run(["gcc", "-dumpmachine"], capture_output=True, text=True)
        if "mingw" in r.stdout.lower():
            return "mingw"
    return None


def instalar_build_tools():
    """Intenta instalar las herramientas de compilación de C++ con winget."""
    if not shutil.which("winget"):
        return False
    print("Instalando Visual Studio Build Tools (varios GB, puede tardar y pedir permisos de administrador)…")
    r = subprocess.run([
        "winget", "install", "--id", "Microsoft.VisualStudio.2022.BuildTools", "-e",
        "--accept-package-agreements", "--accept-source-agreements",
        "--override", "--passive --wait --norestart --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended",
    ])
    return r.returncode == 0


def restaurar_pyinstaller_normal():
    subprocess.call([sys.executable, "-m", "pip", "install", "--force-reinstall", "--no-deps",
                     "--no-cache-dir", "pyinstaller"])


def preparar_bootloader(forzar):
    version = importlib.metadata.version("pyinstaller")
    if (not forzar and MARCA_BOOTLOADER.exists()
            and MARCA_BOOTLOADER.read_text(encoding="utf-8").strip() == version):
        print(f"El arranque propio de PyInstaller {version} ya está compilado.")
        return

    compilador = detectar_compilador()
    if compilador is None:
        print("No se encontró un compilador de C en este PC.")
        print("Hace falta 'Visual Studio Build Tools' con el componente 'Desarrollo para el escritorio con C++'.")
        print("Descarga manual:", URL_BUILD_TOOLS)
        if shutil.which("winget") and preguntar("¿Intentar instalarlo ahora con winget?"):
            instalar_build_tools()
            compilador = detectar_compilador()
        if compilador is None:
            print("\nSin compilador no se puede crear el arranque propio.")
            if not preguntar("¿Continuar de todos modos con el arranque normal de PyInstaller?"):
                sys.exit("Instala el compilador y vuelve a ejecutar construir.bat.")
            return
    print(f"Compilador encontrado: {compilador}. Compilando el arranque (unos minutos)…")

    env = dict(os.environ, PYINSTALLER_COMPILE_BOOTLOADER="1")
    if compilador == "mingw":
        env["PYINSTALLER_BOOTLOADER_WAF_ARGS"] = "--gcc"
    pip = [sys.executable, "-m", "pip"]
    try:
        subprocess.check_call(pip + ["uninstall", "-y", "pyinstaller"])
        subprocess.check_call(pip + ["install", "--verbose", "--no-cache-dir",
                                     "--no-binary=pyinstaller", "pyinstaller"], env=env)
        subprocess.check_call([sys.executable, "-m", "PyInstaller", "--version"])
    except subprocess.CalledProcessError:
        print("\n⚠ No se pudo compilar el arranque. Se restaura el PyInstaller normal.")
        restaurar_pyinstaller_normal()
        if not preguntar("¿Continuar con el arranque normal de PyInstaller?"):
            sys.exit("Revisa los mensajes anteriores y vuelve a intentarlo.")
        return
    MARCA_BOOTLOADER.write_text(importlib.metadata.version("pyinstaller"), encoding="utf-8")
    print("✔ Arranque propio compilado.")


def main():
    if os.name != "nt":
        sys.exit("Este script construye el .exe para Windows; ejecútalo en tu PC con Windows.")
    argumentos = sys.argv[1:]
    BIN.mkdir(exist_ok=True)

    paso("1/5  Instalando/actualizando las librerías de Python")
    subprocess.check_call([sys.executable, "-m", "pip", "install", "--upgrade",
                           "yt-dlp[default]", "customtkinter", "pyinstaller"])

    paso("2/5  Compilando el arranque propio de PyInstaller (menos falsos positivos del antivirus)")
    if "--sin-bootloader" in argumentos:
        print("Omitido (--sin-bootloader).")
    else:
        preparar_bootloader(forzar="--bootloader" in argumentos)

    paso("3/5  Preparando ffmpeg y Deno (solo la primera vez se descargan)")
    asegurar(["ffmpeg.exe", "ffprobe.exe"], FFMPEG_URLS, "ffmpeg")
    asegurar(["deno.exe"], DENO_URLS, "Deno")

    paso("4/5  Creando el .exe (puede tardar varios minutos)")
    cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile",
           "--noconsole", "--name", "Descargador",
           "--distpath", str(SALIDA), "--workpath", str(BUILD), "--specpath", str(BUILD)]
    for mod in PAQUETES:
        if importlib.util.find_spec(mod):
            cmd += ["--collect-all", mod]
    for n in ("ffmpeg.exe", "ffprobe.exe", "deno.exe"):
        cmd += ["--add-data", f"{BIN / n}{os.pathsep}."]
    icono = AQUI / "icono.ico"
    if icono.exists():
        # Ícono del archivo .exe, y copia dentro para la ventana y la barra de tareas.
        cmd += ["--icon", str(icono), "--add-data", f"{icono}{os.pathsep}."]
        print("Usando icono.ico")
    else:
        print("No hay icono.ico junto a este script: se usará el ícono por defecto.")
    cmd.append(str(AQUI / "Descargador.py"))
    subprocess.check_call(cmd)

    paso("5/5  Limpiando")
    exe = SALIDA / "Descargador.exe"
    if not exe.exists():
        sys.exit("No se generó el .exe. Revisa los mensajes anteriores.")
    final = AQUI / "Descargador.exe"
    shutil.move(str(exe), str(final))
    shutil.rmtree(BUILD, ignore_errors=True)
    shutil.rmtree(SALIDA, ignore_errors=True)

    mb = final.stat().st_size / (1024 * 1024)
    print(f"\n✔ Listo: {final}  ({mb:.0f} MB)")
    print("  Copia solo ese archivo a cualquier PC con Windows; no necesita instalar nada.")


if __name__ == "__main__":
    main()
