import os
import requests
from flask import Blueprint, request, jsonify

publicidad_bp = Blueprint('publicidad', __name__, url_prefix='/api/publicidad')

@publicidad_bp.route('/enviar-chat', methods=['POST'])
def enviar_publicidad_chat():
    data = request.get_json(silent=True) or {}
    
    usuario_psid = data.get('usuario_id') # El ID del chat del cliente (PSID)
    mensaje = data.get('mensaje')
    url_imagen = data.get('url_imagen')
    
    token_pagina = os.getenv('META_ACCESS_TOKEN')
    
    if not usuario_psid or not mensaje:
        return jsonify({"success": False, "error": "El usuario_id y el mensaje son obligatorios"}), 400

    try:
        url_meta = "https://graph.facebook.com/v18.0/me/messages"
        
        # Estructuramos la publicidad como un mensaje multimedia enriquecido
        if url_imagen:
            payload = {
                "recipient": {"id": usuario_psid},
                "message": {
                    "attachment": {
                        "type": "template",
                        "payload": {
                            "template_type": "generic",
                            "elements": [{
                                "title": "¡Promoción Exclusiva! ✨",
                                "subtitle": mensaje,
                                "image_url": url_imagen,
                                "buttons": [
                                    {
                                        "type": "web_url",
                                        "url": "https://tolerance-florence-stamp-usage.trycloudflare.com", # Tu catálogo express
                                        "title": "Ver Catálogo Express"
                                    }
                                ]
                            }]
                        }
                    }
                },
                "access_token": token_pagina
            }
        else:
            # Si es solo texto regular
            payload = {
                "recipient": {"id": usuario_psid},
                "message": {"text": mensaje},
                "access_token": token_pagina
            }

        # Enviamos directo al chat del cliente usando el token de página que extrajimos
        respuesta = requests.post(url_meta, json=payload).json()
        
        print("\n================== DIAGNÓSTICO ENVIAR PUBLICIDAD ==================")
        print(respuesta)
        print("===================================================================\n")
        
        if "message_id" in respuesta:
            return jsonify({
                "success": True, 
                "mensaje": "Publicidad enviada al chat del cliente con éxito", 
                "message_id": respuesta['message_id']
            }), 200
        else:
            error_msg = respuesta.get("error", {}).get("message", "Error desconocido de Meta")
            return jsonify({"success": False, "error_meta": error_msg}), 400

    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500