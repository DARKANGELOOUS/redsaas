import time
import os
from celery import Celery
from dotenv import load_dotenv

load_dotenv()

# Instancia independiente de Celery para el worker
celery_worker = Celery(
    'tasks',
    broker=os.getenv('CELERY_BROKER_URL', 'redis://localhost:6379/0'),
    backend=os.getenv('CELERY_RESULT_BACKEND', 'redis://localhost:6379/0')
)

@celery_worker.task
def simular_generacion_multimedia(producto_nombre):
    print(f"[Celery] Iniciando generación de video promocional para: {producto_nombre}...")
    # Simulamos el tiempo que tarda Gemini en renderizar (10 segundos)
    time.sleep(10)
    print(f"[Celery] ¡Video para {producto_nombre} generado con éxito!")
    return f"URL_DE_PRUEBA_DEL_VIDEO_{producto_nombre.replace(' ', '_')}.mp4"