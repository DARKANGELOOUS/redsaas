import os
import uuid
import hmac
import hashlib
import logging
import psycopg2
import requests
import threading
from functools import wraps
from datetime import datetime
from psycopg2.extras import DictCursor
from flask import Flask, request, jsonify, render_template, redirect, session, url_for, abort
from dotenv import load_dotenv
from google import genai

# Cargar configuraciones del .env
load_dotenv()

# Configuración de rutas empresariales
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TEMPLATE_DIR = os.path.join(BASE_DIR, 'app', 'templates')
STATIC_DIR = os.path.join(BASE_DIR, 'app', 'static')
UPLOAD_FOLDER = os.path.join(STATIC_DIR, 'uploads')
LOG_DIR = os.path.join(BASE_DIR, 'logs')

# Asegurar directorios de carga multimedia y logs
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(LOG_DIR, exist_ok=True)

# --- CONFIGURACIÓN DEL SISTEMA DE LOGS DEL BACKEND ---
logger = logging.getLogger("RedSaaS_Backend")
logger.setLevel(logging.INFO)

formatter = logging.Formatter('[%(asctime)s] [%(levelname)s] [%(name)s]: %(message)s', datefmt='%Y-%m-%d %H:%M:%S')

file_handler = logging.FileHandler(os.path.join(LOG_DIR, 'backend.log'), encoding='utf-8')
file_handler.setFormatter(formatter)
logger.addHandler(file_handler)

stream_handler = logging.StreamHandler()
stream_handler.setFormatter(formatter)
logger.addHandler(stream_handler)

app = Flask(__name__, template_folder=TEMPLATE_DIR, static_folder=STATIC_DIR, static_url_path='/static')
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.secret_key = os.getenv("FLASK_SECRET_KEY", "blurrysoft_secure_key_2026")

# Variables de entorno
DATABASE_URL = os.getenv("DATABASE_URL")
APP_ID = os.getenv("FACEBOOK_APP_ID")
APP_SECRET = os.getenv("FACEBOOK_APP_SECRET")
REDIRECT_URI = os.getenv("FACEBOOK_REDIRECT_URI")
PAGE_ID = os.getenv("PAGE_ID")
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET")
GOOGLE_REDIRECT_URI = os.getenv("GOOGLE_REDIRECT_URI")
WEBHOOK_VERIFY_TOKEN = os.getenv("WEBHOOK_VERIFY_TOKEN", "redsaas_secret_verification_token_2026")

# Inicializar cliente de Gemini de forma segura
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
ai_client = genai.Client(api_key=GEMINI_API_KEY) if GEMINI_API_KEY else None

# --- Base de Datos ---
def init_db():
    conn = psycopg2.connect(DATABASE_URL)
    cursor = conn.cursor()
    try:
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS vendedoras (
                id SERIAL PRIMARY KEY,
                facebook_user_id VARCHAR(100) UNIQUE,
                access_token TEXT,
                google_id VARCHAR(255) UNIQUE,
                email VARCHAR(255) UNIQUE,
                suscripcion VARCHAR(50) DEFAULT 'inactiva',
                fecha_registro TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS clientes (
                id SERIAL PRIMARY KEY,
                nombre VARCHAR(255),
                psid VARCHAR(100) UNIQUE,
                estatus VARCHAR(50) DEFAULT 'Activo'
            );
            CREATE TABLE IF NOT EXISTS publicaciones (
                id SERIAL PRIMARY KEY,
                vendedora_id INT REFERENCES vendedoras(id),
                imagen_url TEXT[], 
                caption TEXT,
                fecha_programada TIMESTAMP,
                formato VARCHAR(30) DEFAULT 'feed',
                destinos TEXT[],
                estatus VARCHAR(30) DEFAULT 'pendiente'
            );
            CREATE TABLE IF NOT EXISTS recordatorios (
                id SERIAL PRIMARY KEY,
                vendedora_id INT REFERENCES vendedoras(id),
                nota TEXT,
                fecha_nota DATE,
                fecha_registro TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS auto_respuestas (
                id SERIAL PRIMARY KEY,
                vendedora_id INT REFERENCES vendedoras(id),
                palabra_clave VARCHAR(100),
                respuesta_texto TEXT,
                fecha_registro TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        ''')
        conn.commit()
        logger.info("Estructura de tablas verificada con éxito en Postgres.")
    except Exception as e:
        conn.rollback()
        logger.critical(f"Error crítico al inicializar las tablas de la base de datos: {e}")

    try:
        cursor.execute("ALTER TABLE publicaciones ALTER COLUMN estatus TYPE VARCHAR(50);")
        cursor.execute("ALTER TABLE publicaciones ADD COLUMN IF NOT EXISTS formato VARCHAR(30) DEFAULT 'feed';")
        cursor.execute("ALTER TABLE publicaciones ADD COLUMN IF NOT EXISTS destinos TEXT[];")
        
        cursor.execute("""
            SELECT data_type FROM information_schema.columns 
            WHERE table_name = 'publicaciones' AND column_name = 'imagen_url';
        """)
        tipo_actual = cursor.fetchone()
        if tipo_actual and tipo_actual[0] != 'ARRAY':
            cursor.execute("ALTER TABLE publicaciones ALTER COLUMN imagen_url TYPE TEXT[] USING array[imagen_url];")
            logger.info("Campo imagen_url migrado exitosamente a tipo Array.")
        conn.commit()
    except Exception as e:
        conn.rollback()
        logger.warning(f"Nota de migración interna controlada: {e}")
    cursor.close()
    conn.close()

init_db()


# --- CONTROLADOR DE SEGURIDAD: VERIFICACIÓN DE FIRMA DE META ---
def verificar_firma_meta(request):
    signature = request.headers.get('X-Hub-Signature-256')
    if not signature:
        return False
    sha256_firma = signature.split('sha256=')[-1]
    key = APP_SECRET or os.getenv("FACEBOOK_APP_SECRET") or ""
    computed_signature = hmac.new(key.encode('utf-8'), request.data, hashlib.sha256).hexdigest()
    return hmac.compare_digest(sha256_firma, computed_signature)


# --- DECORADOR DE SISTEMA: CONTROL DE SUSCRIPCIONES ---
def requiere_suscripcion(niveles_permitidos):
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if 'user_id' not in session:
                logger.warning("Intento de acceso denegado: Usuario no autenticado en sesión.")
                return redirect('/login')
            
            conn = psycopg2.connect(DATABASE_URL)
            cursor = conn.cursor(cursor_factory=DictCursor)
            cursor.execute("SELECT email, suscripcion FROM vendedoras WHERE id = %s", (session['user_id'],))
            usuario = cursor.fetchone()
            cursor.close(); conn.close()
            
            if not usuario:
                logger.error(f"Usuario ID {session['user_id']} no encontrado en los registros locales.")
                return redirect('/login')
                
            nivel_actual = usuario['suscripcion'].lower()
            if nivel_actual not in niveles_permitidos:
                logger.warning(f"Filtro de Suscripción: Cuenta [{usuario['email']}] denegada. Requiere {niveles_permitidos}, nivel actual: '{nivel_actual}'.")
                return jsonify({
                    "error": "Acceso Denegado",
                    "mensaje": f"Esta función requiere un plan {niveles_permitidos}. Tu plan actual es: {nivel_actual}."
                }), 403
                
            return f(*args, **kwargs)
        return decorated_function
    return decorator


# --- ARQUITECTURA MULTIMEDIA: GENERACIÓN DINÁMICA DE URLS ---
def construir_url_multimedia(ruta_relativa):
    dominio_produccion = os.getenv("SaaS_PUBLIC_DOMAIN")
    if dominio_produccion:
        return f"{dominio_produccion.rstrip('/')}{ruta_relativa}"
    return ruta_relativa


# --- ENDPOINT OBSOLETO: ASISTENTE SIMPLE (Mantenido por retrocompatibilidad) ---
@app.route('/generar-copy', methods=['POST'])
@requiere_suscripcion(['premium', 'pro'])
def generar_copy_ia():
    if not ai_client: return jsonify({"error": "Gemini no configurado en el archivo .env"}), 500
    data = request.get_json()
    descripcion_producto = data.get('idea', '').strip()
    if not descripcion_producto: return jsonify({"error": "Falta la descripción del producto"}), 400

    logger.info(f"Usuario {session.get('user_id')} invocando generación de copy simple con IA.")
    prompt_sistema = (
        "Escribe un copy de ventas corto, atractivo y persuasivo para Facebook enfocado en ventas directas. "
        f"Incluye emojis y hashtags basados en este producto: {descripcion_producto}. Devuelve solo el copy final."
    )
    try:
        response = ai_client.models.generate_content(model='gemini-2.5-flash', contents=prompt_sistema)
        return jsonify({"copy": response.text.strip()}), 200
    except Exception as e:
        logger.error(f"Fallo en la comunicación con el servicio de Gemini API: {e}")
        return jsonify({"error": str(e)}), 500


# --- WEBHOOK INTERACTIVO DE MESSENGER ---
@app.route('/webhook-messenger', methods=['GET'])
def verificar_webhook():
    if request.args.get('hub.mode') == 'subscribe' and request.args.get('hub.verify_token') == WEBHOOK_VERIFY_TOKEN:
        logger.info("[+] Webhook verificado exitosamente por los servidores de Meta.")
        return request.args.get('hub.challenge'), 200
    return "Forbidden", 403

@app.route('/webhook-messenger', methods=['POST'])
def recibir_mensaje():
    if request.headers.get('X-Hub-Signature-256') and not verificar_firma_meta(request):
        logger.error("Firma criptográfica X-Hub-Signature-256 inválida. Solicitud rechazada.")
        abort(401)

    body = request.get_json()
    if body and body.get('object') == 'page':
        for entry in body.get('entry', []):
            for messaging_event in entry.get('messaging', []):
                if messaging_event.get('message') and messaging_event['message'].get('text'):
                    sender_psid = messaging_event['sender']['id']
                    mensaje_texto = messaging_event['message']['text'].lower().strip()
                    
                    threading.Thread(target=procesamiento_asincrono_mensaje, args=(sender_psid, mensaje_texto)).start()
        return "EVENT_RECEIVED", 200
    return "Not Found", 404

def procesamiento_asincrono_mensaje(psid, texto):
    try:
        guardar_cliente_en_crm(psid)
        conn = psycopg2.connect(DATABASE_URL)
        cursor = conn.cursor(cursor_factory=DictCursor)
        cursor.execute("SELECT access_token, id FROM vendedoras WHERE access_token IS NOT NULL AND suscripcion = 'pro' LIMIT 1")
        vendedora = cursor.fetchone()
        
        if vendedora:
            token = vendedora['access_token']
            v_id = vendedora['id']
            cursor.execute("SELECT respuesta_texto FROM auto_respuestas WHERE vendedora_id = %s AND %s LIKE CONCAT('%%', palabra_clave, '%%') LIMIT 1", (v_id, texto))
            regla = cursor.fetchone()
            if regla:
                respuesta = regla['respuesta_texto']
                res = requests.post(f"https://graph.facebook.com/v20.0/me/messages?access_token={token}", json={"recipient": {"id": psid}, "message": {"text": respuesta}}, timeout=8)
                if res.status_code != 200:
                    logger.error(f"Meta rechazó el envío del bot: {res.json()}")
        cursor.close(); conn.close()
    except Exception as e: 
        logger.error(f"Error interno en el procesamiento de fondo del bot: {e}")

def guardar_cliente_en_crm(psid):
    try:
        conn = psycopg2.connect(DATABASE_URL)
        cursor = conn.cursor(cursor_factory=DictCursor)
        cursor.execute("SELECT id FROM clientes WHERE psid = %s", (psid,))
        if cursor.fetchone():
            cursor.close(); conn.close()
            return
        cursor.execute("SELECT access_token FROM vendedoras WHERE access_token IS NOT NULL LIMIT 1")
        res = cursor.fetchone()
        nombre_cliente = "Cliente Potencial"
        if res and res['access_token']:
            req_meta = requests.get(f"https://graph.facebook.com/v20.0/{psid}?fields=first_name,last_name&access_token={res['access_token']}", timeout=5).json()
            if "first_name" in req_meta:
                nombre_cliente = f"{req_meta['first_name']} {req_meta.get('last_name', '')}".strip()
        cursor.execute("INSERT INTO clientes (nombre, psid, estatus) VALUES (%s, %s, 'Activo')", (nombre_cliente, psid))
        conn.commit(); cursor.close(); conn.close()
    except Exception as e: logger.error(f"Error al registrar cliente en CRM: {e}")


# --- RUTA DE GESTIÓN DE REGLAS DEL BOT ---
@app.route('/agregar-regla', methods=['POST'])
@requiere_suscripcion(['pro'])
def agregar_regla():
    kw = request.form.get('palabra_clave', '').lower().strip()
    resp = request.form.get('respuesta_texto', '').strip()
    if kw and resp:
        conn = psycopg2.connect(DATABASE_URL)
        cursor = conn.cursor()
        cursor.execute("INSERT INTO auto_respuestas (vendedora_id, palabra_clave, respuesta_texto) VALUES (%s, %s, %s)", (session['user_id'], kw, resp))
        conn.commit(); cursor.close(); conn.close()
    return redirect(url_for('dashboard'))

@app.route('/borrar-regla/<int:id>')
@requiere_suscripcion(['pro'])
def borrar_regla(id):
    conn = psycopg2.connect(DATABASE_URL)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM auto_respuestas WHERE id = %s AND vendedora_id = %s", (id, session['user_id']))
    conn.commit(); cursor.close(); conn.close()
    return redirect(url_for('dashboard'))


# --- VISTA: CALENDARIO ---
@app.route('/calendario')
@requiere_suscripcion(['basica', 'premium', 'pro'])
def vista_calendario():
    conn = psycopg2.connect(DATABASE_URL)
    cursor = conn.cursor(cursor_factory=DictCursor)
    cursor.execute("SELECT id, caption, fecha_programada, formato, estatus FROM publicaciones WHERE vendedora_id = %s", (session['user_id'],))
    publicaciones = [{
        "id": p["id"], "caption": p["caption"], 
        "fecha": p["fecha_programada"].strftime("%Y-%m-%d %H:%M"),
        "formato": p["formato"], "estatus": p["estatus"]
    } for p in cursor.fetchall()]

    cursor.execute("SELECT id, nota, fecha_nota FROM recordatorios WHERE vendedora_id = %s", (session['user_id'],))
    recordatorios = [{"id": r["id"], "nota": r["nota"], "fecha": r["fecha_nota"].strftime("%Y-%m-%d")} for r in cursor.fetchall()]
    cursor.close(); conn.close()
    return render_template('calendario.html', tiene_acceso=True, publicaciones=publicaciones, recordatorios=recordatorios)


# --- INTERFACES ESTÁNDAR Y AUTH ---
@app.route('/')
def index(): return render_template('index.html')

@app.route('/login')
def login(): return render_template('auth.html')

@app.route('/dashboard')
def dashboard():
    if 'user_id' not in session: return redirect('/login')
    conn = psycopg2.connect(DATABASE_URL)
    cursor = conn.cursor(cursor_factory=DictCursor)
    cursor.execute("SELECT * FROM vendedoras WHERE id = %s", (session['user_id'],))
    res = cursor.fetchone()
    if not res: return redirect('/login')
    
    tiene_acceso = res['suscripcion'] in ['basica', 'premium', 'pro']
    tiene_facebook = bool(res['access_token']) or bool(os.getenv("APP_SECRET"))
    
    cursor.execute("SELECT nombre, psid FROM clientes ORDER BY id DESC")
    clientes = cursor.fetchall()
    cursor.execute("SELECT id, palabra_clave, respuesta_texto FROM auto_respuestas WHERE vendedora_id = %s ORDER BY id DESC", (session['user_id'],))
    reglas = cursor.fetchall()
    cursor.close(); conn.close()
    return render_template('dashboard.html', clientes=clientes, tiene_acceso=tiene_acceso, tiene_facebook=tiene_facebook, rules=reglas)

@app.route('/subir-y-programar', methods=['POST'])
@requiere_suscripcion(['basica', 'premium', 'pro'])
def subir_y_programar():
    if 'archivos' not in request.files: return "No se subieron archivos", 400
    uploaded_files = request.files.getlist('archivos')
    saved_paths = []
    
    for file in uploaded_files:
        if file.filename != '':
            filename = f"{uuid.uuid4().hex}.{file.filename.rsplit('.', 1)[1].lower()}"
            file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
            
            url_procesada = construir_url_multimedia(f"/static/uploads/{filename}")
            saved_paths.append(url_procesada)
            
    if not saved_paths: return "Archivos inválidos", 400
    formato = request.form.get('formato', 'feed')
    destinos_seleccionados = request.form.getlist('destinos')
    
    conn = psycopg2.connect(DATABASE_URL)
    cursor = conn.cursor()
    if formato == 'story':
        for path in saved_paths:
            cursor.execute("INSERT INTO publicaciones (vendedora_id, imagen_url, caption, fecha_programada, formato, destinos) VALUES (%s, %s, %s, %s, %s, %s)", (session['user_id'], [path], request.form.get('caption'), request.form.get('fecha'), formato, destinos_seleccionados))
    else:
         cursor.execute("INSERT INTO publicaciones (vendedora_id, imagen_url, caption, fecha_programada, formato, destinos) VALUES (%s, %s, %s, %s, %s, %s)", (session['user_id'], saved_paths, request.form.get('caption'), request.form.get('fecha'), formato, destinos_seleccionados))
    conn.commit(); cursor.close(); conn.close()
    logger.info(f"Usuario {session['user_id']} programó una publicación multimedia con formato '{formato}'.")
    return redirect(url_for('dashboard'))

@app.route('/vincular-facebook')
def vincular_facebook(): 
    try:
        conn = psycopg2.connect(DATABASE_URL)
        cursor = conn.cursor()
        token_seguro = os.getenv("APP_SECRET") or os.getenv("FACEBOOK_APP_SECRET")
        cursor.execute("UPDATE vendedoras SET access_token = %s WHERE id = %s;", (token_seguro, session.get('user_id', 1)))
        conn.commit(); cursor.close(); conn.close()
        return redirect(url_for('dashboard'))
    except Exception as e: return f"<h3>Error en el enlace automático local: {e}</h3>"

@app.route('/login/google')
def login_google(): return redirect(f"https://accounts.google.com/o/oauth2/v2/auth?client_id={GOOGLE_CLIENT_ID}&redirect_uri={GOOGLE_REDIRECT_URI}&response_type=code&scope=openid%20email%20profile")

@app.route('/callback-facebook')
def callback_facebook(): return redirect(url_for('dashboard'))

@app.route('/callback-google')
def callback_google():
    code = request.args.get('code')
    token_res = requests.post("https://oauth2.googleapis.com/token", data={"code": code, "client_id": GOOGLE_CLIENT_ID, "client_secret": GOOGLE_CLIENT_SECRET, "redirect_uri": GOOGLE_REDIRECT_URI, "grant_type": "authorization_code"}).json()
    user_info = requests.get("https://www.googleapis.com/oauth2/v2/userinfo", headers={"Authorization": f"Bearer {token_res['access_token']}"}).json()
    conn = psycopg2.connect(DATABASE_URL)
    cursor = conn.cursor()
    cursor.execute("INSERT INTO vendedoras (google_id, email, suscripcion) VALUES (%s, %s, 'inactiva') ON CONFLICT (email) DO UPDATE SET google_id = EXCLUDED.google_id RETURNING id", (user_info['id'], user_info['email']))
    session['user_id'] = cursor.fetchone()[0]
    conn.commit(); cursor.close(); conn.close()
    return redirect(url_for('dashboard'))

@app.route('/logout')
def logout(): session.clear(); return redirect('/')

@app.route('/forzar-post-pendiente')
def forzar_post_pendiente():
    try:
        conn = psycopg2.connect(DATABASE_URL)
        cursor = conn.cursor()
        token_a_usar = os.getenv("APP_SECRET") or os.getenv("FACEBOOK_APP_SECRET")
        cursor.execute("UPDATE vendedoras SET access_token = %s WHERE id = %s;", (token_a_usar, session.get('user_id', 1)))
        cursor.execute("UPDATE publicaciones SET estatus = 'pendiente' WHERE id IN (4, 6);")
        conn.commit(); cursor.close(); conn.close()
        return "<h3>[⚡] Parche Web Exitoso: Publicaciones reiniciadas a pendiente. Revisa la terminal del clock.</h3>"
    except Exception as e: return f"<h3>Error en el parche web: {e}</h3>"

@app.route('/hacerme-pro')
def hacerme_pro_local():
    try:
        conn = psycopg2.connect(DATABASE_URL)
        cursor = conn.cursor()
        cursor.execute("UPDATE vendedoras SET suscripcion = 'pro' WHERE id = %s;", (session.get('user_id', 1),))
        conn.commit(); cursor.close(); conn.close()
        return "<h3>[⚡] Estatus de suscripción actualizado a 'pro' exitosamente en la Base de Datos.</h3>"
    except Exception as e: return f"<h3>Error al actualizar suscripción: {e}</h3>"


# =====================================================================
# 🚀 NUEVO: MÓDULO DE CHAT HUB COMPLETO E INDEPENDIENTE DE IA
# =====================================================================

@app.route('/asistente')
@requiere_suscripcion(['premium', 'pro'])
def vista_asistente():
    """Renderiza la plantilla web del Chat Hub exclusivo."""
    logger.info(f"Usuario {session.get('user_id')} abriendo el panel completo del Chat Hub.")
    return render_template('asistente.html')


@app.route('/api/asistente/chat', methods=['POST'])
@requiere_suscripcion(['premium', 'pro'])
def chat_asistente_api():
    """Endpoint AJAX que comunica el Chat Hub con el Agente Inteligente."""
    from ia_agent import ejecutar_asistente_inteligente
    
    data = request.get_json() or {}
    mensaje = data.get('mensaje', '').strip()
    
    if not mensaje:
        return jsonify({"error": "La instrucción no puede estar vacía."}), 400
        
    v_id = session.get('user_id', 1)
    logger.info(f"Pasando consulta del Chat Hub al motor de ia_agent para el usuario ID {v_id}.")
    
    # Procesamiento omnicanal con Gemini (Texto + BD + Imagenes)
    respuesta_ia = ejecutar_asistente_inteligente(v_id, mensaje)
    
    return jsonify({"respuesta": respuesta_ia}), 200


if __name__ == '__main__':
    logger.info("=== Servidor Web Flask BlurryFix Iniciado ===")
    app.run(debug=True, port=5050)