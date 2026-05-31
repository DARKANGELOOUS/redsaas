import os
from flask import Blueprint, request, jsonify, session
from google.oauth2 import id_token
from google.auth.transport import requests
from app.models.tables import Usuario
from app import db

# Definición del Blueprint para autenticación (usualmente mapeado con url_prefix='/api/auth')
auth_bp = Blueprint('auth', __name__, url_prefix='/api/auth')

@auth_bp.route('/google-login', methods=['POST'])
def google_login():
    data = request.get_json()
    token = data.get('id_token')
    
    if not token:
        return jsonify({"success": False, "error": "Token de Google ausente"}), 400
        
    try:
        # 1. Validar el token de forma segura contra los servidores de Google
        id_info = id_token.verify_oauth2_token(
            token, 
            requests.Request(), 
            os.getenv('GOOGLE_CLIENT_ID')
        )
        
        # 2. Extraer la información verificada por Google
        email_usuario = id_info['email']
        nombre_usuario = id_info.get('name', 'Usuario RedSaaS')
        
        # 3. Buscar correspondencia de la líder en PostgreSQL
        usuario = Usuario.query.filter_by(email=email_usuario).first()
        
        if not usuario:
            return jsonify({
                "success": False, 
                "error": f"El correo {email_usuario} no está registrado como líder en el sistema."
            }), 401
            
        # 4. Establecer la sesión en el servidor
        session['usuario_id'] = usuario.id
        session['red_id'] = usuario.red_id
        session['nombre'] = nombre_usuario
        
        return jsonify({"success": True, "mensaje": "Sesión iniciada con Google"}), 200
        
    except ValueError:
        # Si el token fue manipulado o expiró, rechazar la petición
        return jsonify({"success": False, "error": "Token de Google inválido o expirado"}), 400