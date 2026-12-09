"""Descargador de música y video (interfaz). El trabajo pesado está en motor.py."""
import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog

import customtkinter as ctk

import motor

# En el .exe sin consola, stdout/stderr no existen: se evita que algo falle al escribir.
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w")

FONDO = "#12121a"
TARJETA = "#1c1c28"
TARJETA_HOVER = "#2a2a3c"
ACENTO = "#7c5cff"
ACENTO_HOVER = "#6a49f2"
TEXTO = "#e8e8f0"
TEXTO_SUAVE = "#8b8ba3"
VERDE = "#4ade80"
NARANJA = "#fbbf24"
ROJO = "#f87171"
OPACO = "#52526b"   # textos de créditos y aviso: se ven, pero discretos
VERSION = "1.2.3"


class App(ctk.CTk):
    ALTO_LOG = 150

    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("dark")
        self.title("Descargador de Música y Video")
        self.geometry("760x770")
        self.minsize(700, 730)
        self.configure(fg_color=FONDO)

        self.cfg = motor.cargar_config()
        self.modo = self.cfg["modo"]
        self.q = queue.Queue()
        self.cancelado = threading.Event()
        self.trabajando = False
        self._cargando = True
        self._log_visible = False

        self.f_titulo = ctk.CTkFont(family="Segoe UI", size=26, weight="bold")
        self.f_sub = ctk.CTkFont(family="Segoe UI", size=14, weight="bold")
        self.f_normal = ctk.CTkFont(family="Segoe UI", size=13)
        self.f_boton = ctk.CTkFont(family="Segoe UI", size=16, weight="bold")
        self.f_mono = ctk.CTkFont(family="Consolas", size=12)
        self.f_pie = ctk.CTkFont(family="Segoe UI", size=11)

        self._crear_variables()
        self._construir()
        self._actualizar_dependencias()
        self.cambiar_modo(self.modo, inicial=True)
        self._cargando = False

        for var in list(self.v.values()) + [self.v_carpeta]:
            var.trace_add("write", self._guardar)

        if self.cfg.get("detalles"):
            # La ventana aún no se muestra: se fija el tamaño directamente.
            self._log_visible = True
            self.log.pack(fill="both", expand=True, pady=(8, 0))
            self.geometry(f"760x{770 + self.ALTO_LOG}")

        self.protocol("WM_DELETE_WINDOW", self._cerrar)
        self.after(100, self._sondear)
        self._poner_icono()
        # Primera vez (o carpeta vacía): pide elegir dónde guardar, con la ventana ya visible.
        self.after(500, self._pedir_carpeta_si_falta)

    def _poner_icono(self):
        """Ícono de la ventana y la barra de tareas (usa icono.ico si existe)."""
        for base in (motor.carpeta_binarios(), os.path.dirname(os.path.abspath(__file__))):
            ruta = os.path.join(str(base), "icono.ico")
            if os.path.exists(ruta):
                def aplicar(r=ruta):
                    try:
                        self.iconbitmap(r)
                    except Exception:
                        pass
                # customtkinter pone su ícono propio al arrancar; se reemplaza un instante después.
                self.after(250, aplicar)
                return

    # ------------------------------------------------------------ ajustes
    def _crear_variables(self):
        c = self.cfg
        self.v = {
            "m_formato": tk.StringVar(value=c["m_formato"]),
            "m_calidad": tk.StringVar(value=c["m_calidad"]),
            "m_meta": tk.BooleanVar(value=c["m_meta"]),
            "m_thumb": tk.BooleanVar(value=c["m_thumb"]),
            "v_res": tk.StringVar(value=c["v_res"]),
            "v_formato": tk.StringVar(value=c["v_formato"]),
            "v_compat": tk.BooleanVar(value=c["v_compat"]),
            "v_subs": tk.BooleanVar(value=c["v_subs"]),
            "v_meta": tk.BooleanVar(value=c["v_meta"]),
            "v_thumb": tk.BooleanVar(value=c["v_thumb"]),
            "playlist": tk.BooleanVar(value=c["playlist"]),
            "detalles": tk.BooleanVar(value=c["detalles"]),
        }
        self.v_carpeta = tk.StringVar(value="")

    def _clave_carpeta(self):
        return "carpeta_musica" if self.modo == "Música" else "carpeta_video"

    def _leer_cfg(self):
        cfg = dict(self.cfg)
        for k, var in self.v.items():
            cfg[k] = var.get()
        cfg["modo"] = self.modo
        cfg[self._clave_carpeta()] = self.v_carpeta.get().strip()
        return cfg

    def _guardar(self, *_):
        if self._cargando:
            return
        self.cfg = self._leer_cfg()
        motor.guardar_config(self.cfg)

    # ----------------------------------------------------------- interfaz
    def _tarjeta(self):
        t = ctk.CTkFrame(self, corner_radius=14, fg_color=TARJETA)
        t.pack(fill="x", padx=22, pady=6)
        return t

    def _menu(self, padre, fila, col, texto, valores, clave, comando=None):
        ctk.CTkLabel(padre, text=texto, font=self.f_normal, text_color=TEXTO_SUAVE).grid(
            row=fila, column=col, sticky="w", padx=(0, 10), pady=6)
        m = ctk.CTkOptionMenu(
            padre, values=valores, variable=self.v[clave], command=comando,
            font=self.f_normal, dropdown_font=self.f_normal, height=32,
            fg_color=TARJETA_HOVER, button_color=TARJETA_HOVER,
            button_hover_color=ACENTO, dropdown_fg_color=TARJETA)
        m.grid(row=fila, column=col + 1, sticky="ew", padx=(0, 22), pady=6)
        return m

    def _switch(self, padre, texto, clave, fila=None, col=None):
        s = ctk.CTkSwitch(
            padre, text=texto, variable=self.v[clave], font=self.f_normal,
            progress_color=ACENTO, button_color=TEXTO, button_hover_color="#ffffff")
        if fila is not None:
            s.grid(row=fila, column=col, columnspan=2, sticky="w", pady=6)
        return s

    def _construir(self):
        # Créditos (arriba a la izquierda) y aviso legal (abajo del todo)
        ctk.CTkLabel(
            self, text="Produced by @NK/Easier-life", font=self.f_pie, text_color=OPACO,
            anchor="w").pack(fill="x", padx=24, pady=(10, 0))
        ctk.CTkLabel(
            self,
            text="Todos los programas y librerías usadas son de licencia pública, "
                 "@NK no se hace responsable por el mal uso de esta herramienta",
            font=self.f_pie, text_color=OPACO, wraplength=680, justify="center").pack(
            side="bottom", fill="x", padx=24, pady=(0, 10))

        # Cabecera
        cab = ctk.CTkFrame(self, fg_color="transparent")
        cab.pack(fill="x", padx=22, pady=(6, 8))
        ctk.CTkLabel(cab, text="Descargador", font=self.f_titulo, text_color=TEXTO).pack(side="left")
        ctk.CTkLabel(cab, text=f"versión {VERSION}", font=self.f_normal, text_color=TEXTO_SUAVE).pack(
            side="left", padx=(10, 0), pady=(10, 0))
        self.selector = ctk.CTkSegmentedButton(
            cab, values=motor.MODOS, command=self.cambiar_modo, height=36,
            font=self.f_sub, selected_color=ACENTO, selected_hover_color=ACENTO_HOVER,
            fg_color=TARJETA, unselected_color=TARJETA, unselected_hover_color=TARJETA_HOVER)
        self.selector.pack(side="right")

        # Enlaces
        c1 = self._tarjeta()
        fila = ctk.CTkFrame(c1, fg_color="transparent")
        fila.pack(fill="x", padx=16, pady=(12, 0))
        ctk.CTkLabel(fila, text="Enlaces  (uno por línea)", font=self.f_sub, text_color=TEXTO).pack(side="left")
        ctk.CTkLabel(
            c1, text="[Oprimir Enter para cambiar de línea]", font=self.f_pie,
            text_color=TEXTO_SUAVE, anchor="w").pack(fill="x", padx=16, pady=(0, 0))
        ctk.CTkButton(
            fila, text="Limpiar", width=72, height=28, font=self.f_normal, fg_color="transparent",
            border_width=1, border_color=TARJETA_HOVER, hover_color=TARJETA_HOVER,
            command=self.limpiar).pack(side="right")
        ctk.CTkButton(
            fila, text="Pegar", width=72, height=28, font=self.f_normal, fg_color=ACENTO,
            hover_color=ACENTO_HOVER, command=self.pegar).pack(side="right", padx=(0, 8))
        self.txt = ctk.CTkTextbox(
            c1, height=96, wrap="char", font=self.f_normal, fg_color=FONDO, corner_radius=10)
        self.txt.pack(fill="x", padx=16, pady=(6, 12))

        # Opciones
        c2 = self._tarjeta()
        self.zona = ctk.CTkFrame(c2, fg_color="transparent")
        self.zona.pack(fill="x", padx=16, pady=(12, 0))
        self.zona.columnconfigure(0, weight=1)

        self.panel_musica = ctk.CTkFrame(self.zona, fg_color="transparent")
        self.panel_musica.columnconfigure((1, 3), weight=1)
        self.panel_musica.grid(row=0, column=0, sticky="ew")
        self._menu(self.panel_musica, 0, 0, "Formato", motor.FORMATOS_AUDIO, "m_formato",
                   self._actualizar_dependencias)
        self._menu(self.panel_musica, 0, 2, "Calidad", list(motor.CALIDADES_AUDIO), "m_calidad")
        self._switch(self.panel_musica, "Metadatos (título, artista)", "m_meta", 1, 0)
        self.sw_m_thumb = self._switch(self.panel_musica, "Miniatura como portada", "m_thumb", 1, 2)

        self.panel_video = ctk.CTkFrame(self.zona, fg_color="transparent")
        self.panel_video.columnconfigure((1, 3), weight=1)
        self.panel_video.grid(row=0, column=0, sticky="ew")
        self._menu(self.panel_video, 0, 0, "Resolución", list(motor.RESOLUCIONES), "v_res")
        self._menu(self.panel_video, 0, 2, "Formato", motor.FORMATOS_VIDEO, "v_formato",
                   self._actualizar_dependencias)
        self.sw_v_compat = self._switch(self.panel_video, "Máxima compatibilidad (H.264)", "v_compat", 1, 0)
        self._switch(self.panel_video, "Subtítulos (español / inglés)", "v_subs", 1, 2)
        self._switch(self.panel_video, "Metadatos", "v_meta", 2, 0)
        self._switch(self.panel_video, "Miniatura como portada", "v_thumb", 2, 2)

        self._switch(c2, "Permitir listas de reproducción completas", "playlist").pack(
            anchor="w", padx=16, pady=(4, 14))

        # Carpeta
        c3 = self._tarjeta()
        fila = ctk.CTkFrame(c3, fg_color="transparent")
        fila.pack(fill="x", padx=16, pady=14)
        fila.columnconfigure(1, weight=1)
        ctk.CTkLabel(fila, text="Guardar en", font=self.f_normal, text_color=TEXTO_SUAVE).grid(
            row=0, column=0, padx=(0, 10))
        self.entry_carpeta = ctk.CTkEntry(
            fila, textvariable=self.v_carpeta, height=34, font=self.f_normal,
            fg_color=FONDO, border_width=0)
        self.entry_carpeta.grid(row=0, column=1, sticky="ew")
        self.btn_cambiar = ctk.CTkButton(
            fila, text="Cambiar", width=80, height=34, font=self.f_normal, fg_color=TARJETA_HOVER,
            hover_color=ACENTO, command=self.elegir_carpeta)
        self.btn_cambiar.grid(row=0, column=2, padx=(8, 0))
        ctk.CTkButton(
            fila, text="Abrir", width=70, height=34, font=self.f_normal, fg_color=TARJETA_HOVER,
            hover_color=ACENTO, command=self.abrir_carpeta).grid(row=0, column=3, padx=(8, 0))

        # Acciones
        acciones = ctk.CTkFrame(self, fg_color="transparent")
        acciones.pack(fill="x", padx=22, pady=(10, 4))
        acciones.columnconfigure(0, weight=1)
        self.btn_descargar = ctk.CTkButton(
            acciones, text="Descargar", height=48, corner_radius=12, font=self.f_boton,
            fg_color=ACENTO, hover_color=ACENTO_HOVER, command=self.iniciar)
        self.btn_descargar.grid(row=0, column=0, sticky="ew")
        self.btn_detener = ctk.CTkButton(
            acciones, text="Detener", width=100, height=48, corner_radius=12, font=self.f_sub,
            fg_color=TARJETA_HOVER, hover_color=ROJO, state="disabled", command=self.detener)
        self.btn_detener.grid(row=0, column=1, padx=(10, 0))

        # Progreso
        self.barra = ctk.CTkProgressBar(self, height=8, progress_color=ACENTO, fg_color=TARJETA)
        self.barra.pack(fill="x", padx=22, pady=(12, 4))
        self.barra.set(0)
        self.lbl_estado = ctk.CTkLabel(self, text="Listo.", font=self.f_sub, text_color=TEXTO, anchor="w")
        self.lbl_estado.pack(fill="x", padx=22)
        self.lbl_detalle = ctk.CTkLabel(
            self, text="", font=self.f_normal, text_color=TEXTO_SUAVE, anchor="w", wraplength=700, justify="left")
        self.lbl_detalle.pack(fill="x", padx=22)

        # Detalles (registro)
        self.sw_detalles = ctk.CTkSwitch(
            self, text="Mostrar detalles", variable=self.v["detalles"], font=self.f_normal,
            progress_color=ACENTO, command=self._toggle_detalles)
        self.sw_detalles.pack(anchor="w", padx=22, pady=(10, 0))
        self.zona_log = ctk.CTkFrame(self, fg_color="transparent")
        self.zona_log.pack(fill="both", expand=True, padx=22, pady=(0, 14))
        self.log = ctk.CTkTextbox(
            self.zona_log, height=self.ALTO_LOG - 20, font=self.f_mono, fg_color=TARJETA,
            text_color=TEXTO_SUAVE, corner_radius=10, state="disabled")

    # ------------------------------------------------------------- modos
    def cambiar_modo(self, valor, inicial=False):
        if self.trabajando:
            self.selector.set(self.modo)
            return
        if not inicial:
            self.cfg = self._leer_cfg()  # guarda la carpeta del modo que se deja
        self.modo = valor
        self.selector.set(valor)
        if valor == "Música":
            self.panel_video.grid_remove()
            self.panel_musica.grid()
            self.btn_descargar.configure(text="Descargar música")
        else:
            self.panel_musica.grid_remove()
            self.panel_video.grid()
            self.btn_descargar.configure(text="Descargar video")

        previo = self._cargando
        self._cargando = True
        self.v_carpeta.set(self.cfg[self._clave_carpeta()])
        self._cargando = previo
        if not inicial:
            self._guardar()
            self.after(150, self._pedir_carpeta_si_falta)

    def _actualizar_dependencias(self, *_):
        # WAV no admite portada; MKV no necesita el modo de compatibilidad H.264.
        if self.v["m_formato"].get() == "wav":
            self.v["m_thumb"].set(False)
            self.sw_m_thumb.configure(state="disabled")
        else:
            self.sw_m_thumb.configure(state="normal")
        self.sw_v_compat.configure(
            state="disabled" if self.v["v_formato"].get() == "mkv" else "normal")

    # ----------------------------------------------------------- acciones
    def pegar(self):
        try:
            texto = self.clipboard_get().strip()
        except tk.TclError:
            return
        if not texto:
            return
        actual = self.txt.get("1.0", "end-1c")
        if actual and not actual.endswith("\n"):
            self.txt.insert("end", "\n")
        self.txt.insert("end", texto + "\n")

    def limpiar(self):
        self.txt.delete("1.0", "end")

    def elegir_carpeta(self, titulo="Elige la carpeta de destino"):
        actual = self.v_carpeta.get().strip()
        inicio = actual if os.path.isdir(actual) else os.path.expanduser("~")
        c = filedialog.askdirectory(initialdir=inicio, title=titulo, parent=self)
        if c:
            self.v_carpeta.set(os.path.normpath(c))
            self._mostrar_estado("Listo.", TEXTO, "")

    def _pedir_carpeta_si_falta(self):
        """Si el modo actual no tiene carpeta, avisa y abre el selector."""
        if self.trabajando or self.v_carpeta.get().strip():
            return
        para = "tu música" if self.modo == "Música" else "tus videos"
        self._mostrar_estado(f"Elige la carpeta para {para}.", NARANJA, "")
        self.elegir_carpeta(f"Elige la carpeta para {para}")

    def abrir_carpeta(self):
        c = self.v_carpeta.get().strip()
        if not c:
            self._mostrar_estado("Primero elige una carpeta de descarga.", NARANJA, "")
            return
        try:
            os.makedirs(c, exist_ok=True)
            if os.name == "nt":
                os.startfile(c)
            else:
                subprocess.Popen(["xdg-open", c])
        except Exception as e:
            self._mostrar_estado(f"No se pudo abrir la carpeta: {e}", ROJO)

    def _mostrar_estado(self, texto, color=TEXTO, detalle=None):
        self.lbl_estado.configure(text=texto, text_color=color)
        if detalle is not None:
            self.lbl_detalle.configure(text=detalle)

    def iniciar(self):
        if self.trabajando:
            return
        urls = [l.strip() for l in self.txt.get("1.0", "end").splitlines() if l.strip()]
        if not urls:
            self._mostrar_estado("Pega al menos un enlace.", NARANJA, "")
            return
        carpeta = self.v_carpeta.get().strip()
        if not carpeta:
            self._pedir_carpeta_si_falta()
            carpeta = self.v_carpeta.get().strip()
            if not carpeta:
                self._mostrar_estado("Indica la carpeta donde guardar.", NARANJA, "")
                return
        try:
            os.makedirs(carpeta, exist_ok=True)
        except OSError as e:
            self._mostrar_estado("No se puede usar esa carpeta.", ROJO, str(e))
            return

        self._guardar()
        self.cancelado.clear()
        self._set_trabajando(True)
        self.barra.set(0)
        self._mostrar_estado("Iniciando…", TEXTO, "")
        threading.Thread(
            target=self._hilo, args=(urls, self.modo, self._leer_cfg(), carpeta), daemon=True).start()

    def detener(self):
        self.cancelado.set()
        self._mostrar_estado("Cancelando…", NARANJA)

    def _set_trabajando(self, valor):
        self.trabajando = valor
        self.btn_descargar.configure(state="disabled" if valor else "normal")
        self.btn_detener.configure(state="normal" if valor else "disabled")
        self.btn_cambiar.configure(state="disabled" if valor else "normal")
        self.selector.configure(state="disabled" if valor else "normal")

    def _hilo(self, urls, modo, cfg, carpeta):
        try:
            errores, cancelado, ultimo = motor.ejecutar(
                urls, modo, cfg, carpeta, lambda *a: self.q.put(a), self.cancelado)
        except Exception as e:  # noqa: BLE001
            errores, cancelado, ultimo = len(urls), False, str(e)
        self.q.put(("fin", errores, cancelado, ultimo, len(urls)))

    # ------------------------------------------------- comunicación (hilo)
    def _sondear(self):
        try:
            while True:
                self._procesar(self.q.get_nowait())
        except queue.Empty:
            pass
        self.after(100, self._sondear)

    def _procesar(self, msg):
        tipo = msg[0]
        if tipo == "log":
            self._log(msg[1])
        elif tipo == "estado":
            self._mostrar_estado(msg[1])
        elif tipo == "progreso":
            self.barra.set(max(0.0, min(1.0, msg[1])))
            self.lbl_detalle.configure(text=msg[2])
        elif tipo == "fin":
            self._fin(*msg[1:])

    def _fin(self, errores, cancelado, ultimo_error, total):
        self._set_trabajando(False)
        if cancelado:
            self._mostrar_estado("Cancelado.", NARANJA, "")
        elif errores == 0:
            self.barra.set(1)
            self._mostrar_estado("Listo ✔", VERDE, "Guardado en " + self.v_carpeta.get().strip())
        else:
            if errores < total:
                self._mostrar_estado(f"Terminó con {errores} error(es).", NARANJA, ultimo_error)
            else:
                self._mostrar_estado("No se pudo descargar.", ROJO, ultimo_error)
            if not self._log_visible:
                self.v["detalles"].set(True)
                self._toggle_detalles()

    def _log(self, texto):
        self.log.configure(state="normal")
        self.log.insert("end", texto + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _toggle_detalles(self):
        visible = self.v["detalles"].get()
        if visible == self._log_visible:
            return
        self._log_visible = visible
        self.update_idletasks()
        ancho, alto = self.winfo_width(), self.winfo_height()
        if visible:
            self.log.pack(fill="both", expand=True, pady=(8, 0))
            self.geometry(f"{ancho}x{alto + self.ALTO_LOG}")
        else:
            self.log.pack_forget()
            self.geometry(f"{ancho}x{max(alto - self.ALTO_LOG, 730)}")

    def _cerrar(self):
        self.cancelado.set()
        if not self._cargando:
            self._guardar()
        self.destroy()


if __name__ == "__main__":
    App().mainloop()
