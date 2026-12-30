"""Servidor web local para practicar scraping sin tocar sitios reales.

Sirve una carpeta de ``sitio_demo/`` en http://127.0.0.1:<puerto>. Para
enseñar los reintentos, la primera vez que se pide la página 2 responde
``503 Service Unavailable``, como pasa en portales con mucha carga.

Uso manual (para verlo en el navegador):
    python src/servidor_demo.py sitio_demo/2026-12-30 --puerto 8000
"""

from __future__ import annotations

import argparse
import threading
from contextlib import contextmanager
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


class ManejadorDemo(SimpleHTTPRequestHandler):
    """Sirve archivos estáticos y simula una caída temporal en la página 2."""

    fallas_pendientes: dict[str, int] = {}
    candado = threading.Lock()

    def do_GET(self) -> None:  # noqa: N802 (nombre exigido por http.server)
        with self.candado:
            restantes = self.fallas_pendientes.get(self.path, 0)
            if restantes:
                self.fallas_pendientes[self.path] = restantes - 1
        if restantes:
            self.send_response(503)
            self.send_header("Retry-After", "1")
            self.end_headers()
            self.wfile.write(b"Servicio no disponible, intente luego")
            return
        super().do_GET()

    def log_message(self, formato: str, *args) -> None:
        """Silencia el log por petición para que la salida sea legible."""


@contextmanager
def servir(carpeta: Path, puerto: int = 0, fallas: dict[str, int] | None = None):
    """Levanta el servidor en un hilo y devuelve la URL base.

    ``puerto=0`` pide al sistema un puerto libre.
    """
    manejador = partial(ManejadorDemo, directory=str(carpeta))
    ManejadorDemo.fallas_pendientes = dict(
        fallas if fallas is not None else {"/itinerarios/pagina-2.html": 1}
    )
    servidor = ThreadingHTTPServer(("127.0.0.1", puerto), manejador)
    hilo = threading.Thread(target=servidor.serve_forever, daemon=True)
    hilo.start()
    try:
        yield f"http://127.0.0.1:{servidor.server_address[1]}"
    finally:
        servidor.shutdown()
        servidor.server_close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("carpeta", type=Path)
    parser.add_argument("--puerto", type=int, default=8000)
    args = parser.parse_args()
    with servir(args.carpeta, args.puerto) as url:
        print(f"Sirviendo {args.carpeta} en {url} (Ctrl+C para salir)")
        try:
            threading.Event().wait()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
