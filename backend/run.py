import os
import uuid
import psycopg2
import requests
from datetime import datetime
from psycopg2.extras import DictCursor
from flask import Flask, request, jsonify, render_template, redirect, session, url_for
from dotenv import load_dotenv
from flask_apscheduler import APScheduler

# Cargar configuraciones
load_dotenv()

# Configuración de rutas empresariales
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TEMPLATE_DIR = os.path.join(BASE_DIR, 'app', 'templates')
STATIC_DIR = os.path.join(BASE_DIR, 'app', 'static')
UPLOAD_FOLDER = os.path.join(STATIC_DIR, 'uploads')

# Asegurar directorios de producción
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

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

# --- Scheduler para Publicaciones ---
scheduler = APScheduler()
scheduler.init_app(app)
scheduler.start()

@scheduler.task('interval', id='job_publicar', minutes=1)
def job_publicar():
    try:
        conn = psycopg2.connect(DATABASE_URL)
        cursor = conn.cursor(cursor_factory=DictCursor)
        cursor.execute("SELECT * FROM publicaciones WHERE estatus = 'pendiente' AND fecha_programada <= %s", (datetime.now(),))
        tareas = cursor.fetchall()
        for tarea in tareas:
            # Aquí irá la lógica de llamada a la API de Meta
            print(f"DEBUG: Ejecutando publicación ID {tarea['id']} - Archivo: {tarea['imagen_url']}")
            cursor.execute("UPDATE publicaciones SET estatus = 'publicado' WHERE id = %s", (tarea['id'],))
        conn.commit()
        cursor.close()
        conn.close()
    except Exception as e:
        print(f"Error en scheduler: {e}")

# --- Base de Datos ---
def init_db():
    conn = psycopg2.connect(DATABASE_URL)
    cursor = conn.cursor()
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
            imagen_url TEXT,
            caption TEXT,
            fecha_programada TIMESTAMP,
            estatus VARCHAR(20) DEFAULT 'pendiente'
        );
    ''')
    conn.commit()
    cursor.close()
    conn.close()

init_db()

# --- Rutas de Interfaz ---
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
    tiene_facebook = bool(res['access_token'])
    
    cursor.execute("SELECT nombre, psid FROM clientes ORDER BY id DESC")
    clientes = cursor.fetchall()
    cursor.close(); conn.close()
    
    return render_template('dashboard.html', clientes=clientes, tiene_acceso=tiene_acceso, tiene_facebook=tiene_facebook)

@app.route('/subir-y-programar', methods=['POST'])
def subir_y_programar():
    if 'archivo' not in request.files: return "No hay archivo", 400
    file = request.files['archivo']
    filename = f"{uuid.uuid4().hex}.{file.filename.rsplit('.', 1)[1].lower()}"
    file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
    
    conn = psycopg2.connect(DATABASE_URL)
    cursor = conn.cursor()
    cursor.execute("INSERT INTO publicaciones (vendedora_id, imagen_url, caption, fecha_programada) VALUES (%s, %s, %s, %s)", 
                   (session['user_id'], f"/static/uploads/{filename}", request.form.get('caption'), request.form.get('fecha')))
    conn.commit(); cursor.close(); conn.close()
    return redirect(url_for('dashboard'))

@app.route('/vincular-facebook')
def vincular_facebook(): return redirect(f"https://www.facebook.com/v20.0/dialog/oauth?client_id={APP_ID}&redirect_uri={REDIRECT_URI}&scope=pages_messaging,pages_show_list,public_profile,pages_manage_posts&response_type=code")

@app.route('/login/google')
def login_google(): return redirect(f"https://accounts.google.com/o/oauth2/v2/auth?client_id={GOOGLE_CLIENT_ID}&redirect_uri={GOOGLE_REDIRECT_URI}&response_type=code&scope=openid%20email%20profile")

@app.route('/callback-facebook')
def callback_facebook():
    code = request.args.get('code')
    token_url = f"https://graph.facebook.com/v20.0/oauth/access_token?client_id={APP_ID}&redirect_uri={REDIRECT_URI}&client_secret={APP_SECRET}&code={code}"
    short_token = requests.get(token_url).json().get("access_token")
    long_token = requests.get(f"https://graph.facebook.com/v20.0/oauth/access_token?grant_type=fb_exchange_token&client_id={APP_ID}&client_secret={APP_SECRET}&fb_exchange_token={short_token}").json().get("access_token")
    accounts = requests.get(f"https://graph.facebook.com/v20.0/me/accounts?access_token={long_token}").json()
    page_token = next((p.get("access_token") for p in accounts.get("data", []) if p.get("id") == PAGE_ID), None)
    fb_id = requests.get(f"https://graph.facebook.com/debug_token?input_token={page_token}&access_token={APP_ID}|{APP_SECRET}").json().get("data", {}).get("user_id")

    conn = psycopg2.connect(DATABASE_URL)
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM vendedoras WHERE facebook_user_id = %s", (fb_id,))
    ex = cursor.fetchone()
    if ex:
        cursor.execute("UPDATE vendedoras SET access_token = %s WHERE id = %s", (page_token, ex[0]))
        session['user_id'] = ex[0]
    elif 'user_id' in session:
        cursor.execute("UPDATE vendedoras SET facebook_user_id = %s, access_token = %s WHERE id = %s", (fb_id, page_token, session['user_id']))
    else:
        cursor.execute("INSERT INTO vendedoras (facebook_user_id, access_token, suscripcion) VALUES (%s, %s, 'inactiva') RETURNING id", (fb_id, page_token))
        session['user_id'] = cursor.fetchone()[0]
    conn.commit(); cursor.close(); conn.close()
    return redirect(url_for('dashboard'))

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

if __name__ == '__main__': app.run(debug=True, port=5050)