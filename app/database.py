import logging
import threading
from psycopg2.extras import RealDictCursor
from psycopg2.pool import ThreadedConnectionPool
from app.config import settings

logger = logging.getLogger(__name__)

# Pool de conexiones perezoso: se crea en la primera llamada, no al importar
# (asi los tests pueden sustituir get_db sin tocar una base real).
_pool = None
_pool_lock = threading.Lock()

def _get_pool():
    global _pool
    # Doble check con lock: dos requests simultáneos podrían crear el pool
    # a la vez en la primera llamada.
    if _pool is None:
        with _pool_lock:
            if _pool is None:
                # maxconn holgado: FastAPI corre los endpoints sync en un
                # threadpool y getconn lanza PoolError al agotarse, no espera.
                _pool = ThreadedConnectionPool(
                    minconn=1, maxconn=20,
                    host=settings.DB_ENDPOINT, port=settings.DB_PORT,
                    database=settings.DB_NAME, user=settings.DB_USER,
                    password=settings.DB_PASSWORD,
                    cursor_factory=RealDictCursor, connect_timeout=10,
                )
    return _pool

def get_connection():
    return _get_pool().getconn()

def release_connection(conn):
    # Rollback limpia cualquier transacción abierta antes de devolver al pool
    try:
        conn.rollback()
    except Exception:
        logger.warning("No se pudo hacer rollback antes de devolver la conexión", exc_info=True)
        # Si el rollback falla la conexión puede estar rota: se descarta
        # en vez de reciclarla al pool.
        _get_pool().putconn(conn, close=True)
        return
    _get_pool().putconn(conn)

#conexión a la base de datos con yield
def get_db():
    conn = get_connection()
    try:
        yield conn
    except Exception:
        conn.rollback()
        raise
    finally:
        release_connection(conn)
