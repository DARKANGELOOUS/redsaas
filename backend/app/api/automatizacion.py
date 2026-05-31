import os
import requests
from flask import Blueprint, request, jsonify

automatizacion_bp = Blueprint('automatizacion', __name__, url_prefix='/api/auto')

# 1. VALIDACIÓN DEL WEBHOOK (Requisito obligatorio de Meta)
@automatizacion_bp.route('/webhook', methods=['GET'])
def verificar_webhook():
    mode = request.args.get('hub.mode')
    token = request.args.get('hub.verify_token')
    challenge = request.args.get('hub.challenge')
    
    # Comparamos con el token que guardamos en nuestro .env
    if mode == 'subscribe' and token == os.getenv('META_VERIFY_TOKEN'):
        print("¡Webhook de Meta verificado con éxito! 🎉")
        return challenge, 200
    return "Fallo de verificación de token", 403

# 2. RECEPCIÓN Y RESPUESTA AUTOMÁTICA (WhatsApp, Messenger, Instagram)
@automatizacion_bp.route('/webhook', methods=['POST'])
def recibir_mensaje():
    body = request.get_json() or {}
    
    # --- FLUJO A: DETECTAR SI EL MENSAJE VIENE DE WHATSAPP ---
    if body.get('object') == 'whatsapp_business_account':
        try:
            entry = body['entry'][0]
            changes = entry['changes'][0]
            value = changes['value']
            message = value['messages'][0]
            
            telefono_cliente = message['from']
            texto_recibido = message['text']['body']
            
            print(f"[WhatsApp] Mensaje de {telefono_cliente}: {texto_recibido}")
            
            # LÓGICA DE RESPUESTA AUTOMÁTICA (Simulación de catálogo express)
            respuesta = "¡Hola! Soy el asistente automático de Sheló Nabel. 🌿 Si quieres ver nuestro catálogo express o completar tu pedido, ingresa aquí: http://localhost:5050/tienda/1"
            
            enviar_whatsapp(telefono_cliente, respuesta)
        except Exception:
            pass # Ignorar estados de entrega o lecturas temporales
            
    # --- FLUJO B: DETECTAR SI VIENE DE MESSENGER O INSTAGRAM ---
    elif body.get('object') == 'page' or body.get('object') == 'instagram':
        try:
            entry = body['entry'][0]
            messaging = entry['messaging'][0]
            remitente_id = messaging['sender']['id']
            texto_recibido = messaging['message']['text']
            
            print(f"[Meta] Mensaje en Red Social de {remitente_id}: {texto_recibido}")
            
            respuesta = "¡Hola! Gracias por escribirnos. Te comparto la tienda express de nuestra líder para que veas precios y stock al momento: http://localhost:5050/tienda/1"
            
            enviar_messenger_instagram(remitente_id, respuesta)
        except Exception:
            pass

    return "EVENT_RECEIVED", 200

# =========================================================================
# FUNCIONES AUXILIARES DE ENVÍO (PETICIONES HTTP A META)
# =========================================================================

def enviar_whatsapp(to_number, text):
    url = f"https://graph.facebook.com/v18.0/{os.getenv('PHONE_NUMBER_ID')}/messages"
    headers = {
        "Authorization": f"Bearer {os.getenv('WHATSAPP_TOKEN')}",
        "Content-Type": "application/json"
    }
    payload = {
        "messaging_product": "whatsapp",
        "to": to_number,
        "type": "text",
        "text": {"body": text}
    }
    try:
        res = requests.post(url, json=payload, headers=headers)
        print(f"Respuesta de envío WhatsApp: {res.status_code}")
    except Exception as e:
        print(f"Error al enviar WhatsApp: {e}")

def enviar_messenger_instagram(recipient_id, text):
    # La API de Meta unifica Messenger e Instagram usando el token de la página vinculada
    url = "https://graph.facebook.com/v18.0/me/messages"
    params = {"access_token": os.getenv('META_ACCESS_TOKEN')}
    payload = {
        "recipient": {"id": recipient_id},
        "message": {"text": text}
    }
    try:
        res = requests.post(url, json=payload, params=params)
        print(f"Respuesta de envío RRSS: {res.status_code}")
    except Exception as e:
        print(f"Error al enviar RRSS: {e}")