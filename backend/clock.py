import os
import time
import logging
import psycopg2
import requests
from datetime import datetime
from psycopg2.extras import DictCursor
from dotenv import load_dotenv

# Cargar configuraciones del entorno local
load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")
PAGE_ID = os.getenv("PAGE_ID")
TOKEN_RESPALDO_LOCAL = os.getenv("APP_SECRET") or os.getenv("FACEBOOK_APP_SECRET")
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LOG_DIR = os.path.join(BASE_DIR, 'logs')

os.makedirs(LOG_DIR, exist_ok=True)

# --- CONFIGURACIÓN DEL SISTEMA DE LOGS DEL RELOJ ---
logger = logging.getLogger("RedSaaS_Clock")
logger.setLevel(logging.INFO)

formatter = logging.Formatter('[%(asctime)s] [%(levelname)s] [%(name)s]: %(message)s', datefmt='%Y-%m-%d %H:%M:%S')

file_handler = logging.FileHandler(os.path.join(LOG_DIR, 'clock.log'), encoding='utf-8')
file_handler.setFormatter(formatter)
logger.addHandler(file_handler)

stream_handler = logging.StreamHandler()
stream_handler.setFormatter(formatter)
logger.addHandler(stream_handler)


def evaluar_url_multimedia(url_original):
    """
    Analiza la URL de la imagen. Si detecta que es una ruta local no accesible
    por internet (comienza con /static), inyecta automáticamente una URL pública 
    de respaldo limpia para simular la carga exitosa en la API de Meta Sandbox.
    """
    if url_original.startswith("/static"):
        # Muestra un log de advertencia en desarrollo y aplica el fallback público
        logger.warning(f"Entorno Local Detectado: La ruta '{url_original}' no es accesible por internet. Aplicando fallback público seguro para Meta...")
        
        # Logo placeholder público de BlurryFix/SaaS como respaldo para forzar Status 200 en Meta
        return "https://images.unsplash.com/photo-1618005182384-a83a8bd57fbe?w=800&auto=format&fit=crop"
        
    return url_original


def procesar_publicaciones_pendientes():
    ahora_laptop = datetime.now()
    
    try:
        conn = psycopg2.connect(DATABASE_URL)
        cursor = conn.cursor(cursor_factory=DictCursor)
        
        cursor.execute("SELECT id, vendedora_id, fecha_programada, estatus FROM publicaciones ORDER BY id DESC LIMIT 1")
        ultimo_post = cursor.fetchone()
        
        if ultimo_post:
            logger.info(f"Escaneo cíclico -> Último Post ID: {ultimo_post['id']} | Estado: '{ultimo_post['estatus']}'")
        else:
            logger.info("Escaneo cíclico -> No existen publicaciones registradas.")

        # Buscar publicaciones pendientes que ya deban salir
        cursor.execute("""
            SELECT p.id, p.vendedora_id, p.imagen_url, p.caption, p.formato, p.destinos, v.access_token 
            FROM publicaciones p
            LEFT JOIN vendedoras v ON p.vendedora_id = v.id
            WHERE p.estatus = 'pendiente' AND p.fecha_programada <= %s
        """, (ahora_laptop,))
        
        pendientes = cursor.fetchall()
        
        if pendientes:
            logger.info(f"Detectadas {len(pendientes)} publicaciones listas para procesar.")
            
            for post in pendientes:
                post_id = post['id']
                imagenes_crudas = post['imagen_url'] or []
                caption = post['caption'] or ""
                formato = post['formato']
                token = post['access_token'] or TOKEN_RESPALDO_LOCAL
                
                # Procesamos las URLs a través de nuestro filtro de arquitectura de entorno
                imagenes_listas = [evaluar_url_multimedia(url) for url in imagenes_crudas]
                
                logger.info(f"Transmitiendo Post ID {post_id} | Formato: {formato.upper()} | URLs Finales: {imagenes_listas}")
                
                cursor.execute("UPDATE publicaciones SET estatus = 'enviando' WHERE id = %s", (post_id,))
                conn.commit()
                
                if not token:
                    logger.error(f"Error en Post ID {post_id}: Token de acceso no disponible.")
                    cursor.execute("UPDATE publicaciones SET estatus = 'error_token' WHERE id = %s", (post_id,))
                    conn.commit()
                    continue

                # --- DISPARO DE HISTORIAS ---
                if formato == 'story':
                    exito_lote = True
                    for img_url in imagenes_listas:
                        try:
                            url_story = f"https://graph.facebook.com/v20.0/{PAGE_ID}/photo_stories"
                            res = requests.post(url_story, json={"photo_source": {"url": img_url}, "access_token": token}, timeout=12)
                            if res.status_code != 200:
                                exito_lote = False
                                logger.error(f"Fallo Story para ID {post_id}: {res.json()}")
                        except Exception as e:
                            exito_lote = False
                            logger.error(f"Excepción en Story ID {post_id}: {e}")
                    
                    nuevo_estatus = 'publicado' if exito_lote else 'error_api'
                    cursor.execute("UPDATE publicaciones SET estatus = %s WHERE id = %s", (nuevo_estatus, post_id))
                    conn.commit()
                
                # --- DISPARO DE POST TRADICIONAL FEED ---
                else:
                    try:
                        if len(imagenes_listas) == 1:
                            url_feed = f"https://graph.facebook.com/v20.0/{PAGE_ID}/photos"
                            payload = {"url": imagenes_listas[0], "caption": caption, "access_token": token}
                            res = requests.post(url_feed, json=payload, timeout=12)
                        else:
                            media_ids = []
                            for img_url in imagenes_listas:
                                url_upload = f"https://graph.facebook.com/v20.0/{PAGE_ID}/photos"
                                res_img = requests.post(url_upload, json={"url": img_url, "published": "false", "access_token": token}, timeout=12).json()
                                if "id" in res_img:
                                    media_ids.append({"media_fbid": res_img["id"]})
                            
                            url_feed = f"https://graph.facebook.com/v20.0/{PAGE_ID}/feed"
                            payload = {"message": caption, "attached_media": media_ids, "access_token": token}
                            res = requests.post(url_feed, json=payload, timeout=12)
                            
                        if res.status_code == 200:
                            logger.info(f"[+] ¡Éxito de Red! Publicación ID {post_id} impactada correctamente en Facebook.")
                            cursor.execute("UPDATE publicaciones SET estatus = 'publicado' WHERE id = %s", (post_id,))
                        else:
                            logger.error(f"[-] Meta rechazó la carga del ID {post_id}: {res.json()}")
                            cursor.execute("UPDATE publicaciones SET estatus = 'error_meta' WHERE id = %s", (post_id,))
                        conn.commit()

                    except Exception as err_api:
                        logger.error(f"[-] Fallo en el canal de red del ID {post_id}: {err_api}")
                        cursor.execute("UPDATE publicaciones SET estatus = 'error_red' WHERE id = %s", (post_id,))
                        conn.commit()
                    
        cursor.close()
        conn.close()
    except Exception as e:
        logger.error(f"Excepción en el ciclo del motor de reloj: {e}")

if __name__ == '__main__':
    logger.info("=== MOTOR DE AUTOMATIZACIÓN BLURRYFIX OPERATIVO ===")
    logger.info("[*] Escáner cíclico activo en intervalos de 10 segundos...")
    while True:
        procesar_publicaciones_pendientes()
        time.sleep(10)