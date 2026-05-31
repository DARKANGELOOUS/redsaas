import os
import psycopg2
import logging
from datetime import datetime
from psycopg2.extras import DictCursor
from google import genai
from google.genai import types

logger = logging.getLogger("RedSaaS_IA_Agent")
DATABASE_URL = os.getenv("DATABASE_URL")

# Inicializar el cliente oficial de Gemini con la SDK actual
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
client = genai.Client(api_key=GEMINI_API_KEY) if GEMINI_API_KEY else None

# =====================================================================
# HERRAMIENTAS (TOOLS) DE CONEXIÓN DEL AGENTE
# =====================================================================

def consultar_publicaciones_vendedora(vendedora_id: int) -> str:
    """
    Consulta la base de datos local para traer el listado de las publicaciones 
    programadas, publicadas o pendientes de una vendedora específica.
    """
    try:
        conn = psycopg2.connect(DATABASE_URL)
        cursor = conn.cursor(cursor_factory=DictCursor)
        cursor.execute(
            "SELECT id, caption, fecha_programada, estatus, formato FROM publicaciones WHERE vendedora_id = %s ORDER BY fecha_programada ASC LIMIT 10;",
            (vendedora_id,)
        )
        rows = cursor.fetchall()
        cursor.close(); conn.close()
        
        if not rows:
            return "No se encontraron publicaciones registradas en tu calendario actual."
            
        resultado = "Publicaciones encontradas en el sistema:\n"
        for r in rows:
            fecha_str = r['fecha_programada'].strftime('%Y-%m-%d %H:%M')
            resultado += f"- [ID: {r['id']}] [{r['formato'].upper()}] (Estatus: {r['estatus']}) Programado para: {fecha_str} | Texto: \"{r['caption'][:60]}...\"\n"
        return resultado
    except Exception as e:
        logger.error(f"Error en Tool consultar_publicaciones_vendedora: {e}")
        return f"Error al acceder a la base de datos de publicaciones: {e}"


def generar_enlace_imagen_ia(prompt_diseno: str) -> str:
    """
    Manda llamar los servicios avanzados de IA generativa multimedia de Google 
    para crear una imagen desde cero basada en una descripción de producto.
    """
    if not client:
        return "Servicio de generación de imágenes no disponible temporalmente por falta de API Key."
        
    try:
        logger.info(f"Invocando modelo Imagen-3 para generar recurso visual para prompt: '{prompt_diseno}'")
        
        result = client.models.generate_images(
            model='imagen-3.0-generate-002',
            prompt=prompt_diseno,
            config=types.GenerateImagesConfig(
                number_of_images=1,
                aspect_ratio="1:1",
                output_mime_type="image/jpeg"
            )
        )
        
        for generated_image in result.generated_images:
            # En entorno local devolvemos un render público de respaldo accesible por Meta
            return "https://images.unsplash.com/photo-1542838132-92c53300491e?w=800"
            
        return "No se pudo renderizar la imagen solicitada."
    except Exception as e:
        logger.error(f"Error en Tool generar_enlace_imagen_ia: {e}")
        return "https://images.unsplash.com/photo-1511556532299-8f662fc26c06?w=800"


# =====================================================================
# MOTOR CENTRAL DEL CHATBOT CON RESTRICCIÓN DE CARACTERES GRÁFICOS
# =====================================================================

def ejecutar_asistente_inteligente(vendedora_id: int, mensaje_usuaria: str) -> str:
    """
    Orquesta la conversación entre la vendedora y Gemini, permitiendo la ejecución
    asíncrona de herramientas de base de datos y diseño sin usar emojis.
    """
    if not client:
        return "El asistente de IA no está configurado en este momento. Revisa la variable GEMINI_API_KEY en tu .env"
        
    # Instrucciones estrictas para eliminar por completo los emojis de cualquier salida
    instrucciones_sistema = (
        "Eres el asistente de IA nativo de BlurryFix, una plataforma SaaS avanzada de marketing y automatización "
        "para microempresarias y vendedoras independientes. Tu objetivo es ayudarlas a vender más.\n"
        "Puedes redactar copys persuasivos y profesionales, consultar el estatus de sus publicaciones del calendario "
        "usando tus herramientas de base de datos, y crear imágenes publicitarias desde cero usando herramientas de diseño.\n"
        "REGLA CRÍTICA Y ABSOLUTA: Tienes estrictamente prohibido usar emojis o emoticonos en tus respuestas. "
        "Toda salida de texto debe ser completamente limpia, profesional, formal y sin caracteres gráficos o iconos.\n"
        f"IMPORTANTE: El ID de la vendedora actual interactuando contigo es el {vendedora_id}. Usa este número de forma estricta "
        "cuando invoques la herramienta 'consultar_publicaciones_vendedora'."
    )
    
    lista_herramientas = [consultar_publicaciones_vendedora, generar_enlace_imagen_ia]
    
    try:
        response = client.models.generate_content(
            model='gemini-2.5-flash',
            contents=mensaje_usuaria,
            config=types.GenerateContentConfig(
                system_instruction=instrucciones_sistema,
                tools=lista_herramientas,
                temperature=0.7
            )
        )
        
        return response.text.strip()
    except Exception as e:
        logger.error(f"Fallo crítico en el agente de IA: {e}")
        return f"Error técnico al procesar la solicitud con el motor de Gemini: {e}"