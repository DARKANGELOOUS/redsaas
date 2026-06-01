import os
import uuid
import psycopg2
from dotenv import load_dotenv
from google import genai
from google.genai import types

# Cargar variables de entorno
load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

def init_historial_db():
    """Crea las tablas de control en Postgres."""
    conn = psycopg2.connect(DATABASE_URL)
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS historial_ia (
            id SERIAL PRIMARY KEY,
            vendedora_id INT,
            rol VARCHAR(10),
            contenido TEXT,
            fecha TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    ''')
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS creditos_ia (
            vendedora_id INT PRIMARY KEY,
            creditos_restantes INT DEFAULT 30,
            fecha_renovacion TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    ''')
    conn.commit()
    cursor.close()
    conn.close()

def obtener_historial(vendedora_id, limite=10):
    conn = psycopg2.connect(DATABASE_URL)
    cursor = conn.cursor()
    cursor.execute('''
        SELECT rol, contenido FROM (
            SELECT rol, contenido, fecha FROM historial_ia 
            WHERE vendedora_id = %s 
            ORDER BY fecha DESC LIMIT %s
        ) sub ORDER BY fecha ASC;
    ''', (vendedora_id, limite))
    filas = cursor.fetchall()
    cursor.close()
    conn.close()
    
    history_api = []
    for fila in filas:
        history_api.append(types.Content(role=fila[0], parts=[types.Part.from_text(text=fila[1])]))
    return history_api

def guardar_mensaje(vendedora_id, rol, contenido):
    conn = psycopg2.connect(DATABASE_URL)
    cursor = conn.cursor()
    cursor.execute("INSERT INTO historial_ia (vendedora_id, rol, contenido) VALUES (%s, %s, %s)", (vendedora_id, rol, contenido))
    conn.commit()
    cursor.close()
    conn.close()

def verificar_y_descontar_credito(vendedora_id):
    conn = psycopg2.connect(DATABASE_URL)
    cursor = conn.cursor()
    cursor.execute("INSERT INTO creditos_ia (vendedora_id) VALUES (%s) ON CONFLICT (vendedora_id) DO NOTHING", (vendedora_id,))
    cursor.execute("SELECT creditos_restantes FROM creditos_ia WHERE vendedora_id = %s", (vendedora_id,))
    saldo = cursor.fetchone()[0]
    if saldo > 0:
        cursor.execute("UPDATE creditos_ia SET creditos_restantes = creditos_restantes - 1 WHERE vendedora_id = %s", (vendedora_id,))
        conn.commit()
        cursor.close()
        conn.close()
        return True, saldo - 1
    cursor.close()
    conn.close()
    return False, 0

def generar_imagen_premium(prompt):
    """Generación de imagen usando la API de AI Studio."""
    client = genai.Client(api_key=GEMINI_API_KEY)
    prompt_maestro = f"{prompt}. Professional product advertisement infographic, marketing style, clean design."
    
    # Usamos el nombre del modelo sin el prefijo 'models/' para evitar el 404
    result = client.models.generate_images(
        model='imagen-3.0-generate-002',
        prompt=prompt_maestro,
        config=types.GenerateImagesConfig(number_of_images=1, output_mime_type="image/jpeg")
    )
    
    for generated_image in result.generated_images:
        nombre_archivo = f"ia_img_{uuid.uuid4().hex}.jpg"
        ruta_guardado = os.path.join(os.getcwd(), "app", "static", "uploads", nombre_archivo)
        with open(ruta_guardado, "wb") as f:
            f.write(generated_image.image.image_bytes)
        return f"/static/uploads/{nombre_archivo}"
    return None

def ejecutar_asistente_inteligente(vendedora_id, mensaje_usuario):
    init_historial_db()
    
    # 1. ¿Quiere imagen?
    palabras_clave_imagen = ['genera una imagen', 'crea una imagen', 'dibuja', 'fotografía', 'ilustra', 'generame']
    if any(p in mensaje_usuario.lower() for p in palabras_clave_imagen):
        tiene_creditos, saldo_restante = verificar_y_descontar_credito(vendedora_id)
        if not tiene_creditos:
            return "⚠️ Has agotado tus créditos de imágenes. Contacta a soporte."
        
        try:
            ruta_img = generar_imagen_premium(mensaje_usuario)
            if ruta_img:
                resp = f"¡Diseño listo! *(Te quedan {saldo_restante} créditos)*\n\n![Imagen]({ruta_img})"
                guardar_mensaje(vendedora_id, "model", resp)
                return resp
        except Exception as e:
            return f"Error en Google Cloud: {str(e)}"

    # 2. Chat normal con memoria
    client = genai.Client(api_key=GEMINI_API_KEY)
    chat = client.chats.create(
        model="gemini-2.0-flash", 
        history=obtener_historial(vendedora_id),
        config=types.GenerateContentConfig(system_instruction="Eres un experto en marketing para BlurryFix.")
    )
    
    response = chat.send_message(mensaje_usuario)
    guardar_mensaje(vendedora_id, "user", mensaje_usuario)
    guardar_mensaje(vendedora_id, "model", response.text)
    return response.text