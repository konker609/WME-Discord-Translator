"""One private Argos process. Only the translation thread owns the pipe."""
import multiprocessing as mp
import time
from diagnostics import LOGGER, TranslationAnomaly, measured_backend
from engine import argos_backend

def _serve(conn, backend):
    try:
        if backend is argos_backend:
            from argostranslate import package
            models = [(p.from_code, p.to_code, str(p.package_version))
                      for p in package.get_installed_packages()
                      if (p.from_code,p.to_code) in [('en','es'),('es','en')]]
            conn.send(('models', models))
        while True:
            args = conn.recv()
            try:
                conn.send(('ok', backend(*args)))
            except Exception as exc:
                conn.send(('error', type(exc).__name__))
    except (EOFError, BrokenPipeError):
        pass
    except Exception as exc:
        conn.send(('error',type(exc).__name__))
    finally:
        conn.close()

class LocalMotor:
    def __init__(self, backend=argos_backend, timeout=60):
        self.backend, self.timeout = backend, timeout
        self.process = self.conn = None

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None
        if self.process is not None:
            if self.process.is_alive():
                self.process.terminate()
            self.process.join(1)
            if self.process.is_alive():
                self.process.kill()
                self.process.join(1)
            self.process = None

    def _call(self, text, src, dst):
        if self.process is None:
            ctx = mp.get_context('spawn')
            self.conn, child = ctx.Pipe()
            process = ctx.Process(target=_serve,args=(child,self.backend),daemon=True)
            try:
                process.start()
                self.process = process
            finally:
                child.close()
        self.conn.send((text,src,dst))
        deadline = time.monotonic()+self.timeout
        while self.conn.poll(max(0,deadline-time.monotonic())):
            kind, value = self.conn.recv()
            if kind == 'models':
                LOGGER.info('Modelos Argos | %s', value)
            elif kind == 'ok':
                return value
            else:
                raise RuntimeError('Fallo de Argos ('+value+'). Comprueba los modelos instalados.')
        raise TimeoutError('El motor tardó demasiado. Prueba con un texto más corto.')

    def for_job(self, job):
        measured = measured_backend(self._call,job)
        retried = False
        def run(*args):
            nonlocal retried
            try:
                return measured(*args)
            except (TranslationAnomaly, EOFError, BrokenPipeError):
                self.close()
                if retried:
                    raise
                retried = True
                LOGGER.warning('T%d | Reinicio de Argos y único reintento',job)
                try:
                    return measured(*args)
                except Exception:
                    self.close()
                    raise
            except Exception:
                self.close()
                raise
        return run
