import os
from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_jwt_extended import JWTManager
from flask_cors import CORS
from dotenv import load_dotenv

# Cargar variables de entorno desde el archivo .env
load_dotenv()

# Inicializar las extensiones de Flask globales
db = SQLAlchemy()
jwt = JWTManager()

def create_app():
    app = Flask(__name__)

    # =========================================================================
    # CONFIGURACIÓN DEL ENTORNO Y BASE DE DATOS (PostgreSQL)
    # =========================================================================
    app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'desarrollo_secret_key_123')
    
    # Configuración de la base de datos relacional
    app.config['SQLALCHEMY_DATABASE_URI'] = os.getenv(
        'DATABASE_URL', 
        'postgresql://postgres:postgres@localhost:5432/plataforma_redes'
    )
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

    # Configuración de JWT para proteger endpoints de la API
    app.config['JWT_SECRET_KEY'] = os.getenv('JWT_SECRET_KEY', 'jwt_secret_key_456')

    # =========================================================================
    # VINCULAR EXTENSIONES A LA INSTANCIA DE LA APP
    # =========================================================================
    db.init_app(app)
    jwt.init_app(app)
    CORS(app)  # Permite conexiones externas de forma segura

    # Modo depuración activo para recarga automática en desarrollo
    app.config['DEBUG'] = True

    # =========================================================================
    # REGISTRO DE CONTROLADORES Y BLUEPRINTS
    # =========================================================================
    with app.app_context():
        # 1. Importar los componentes internos de la aplicación
        from app.api.auth import auth_bp
        from app.api.productos import productos_bp
        from app.api.pedidos import pedidos_bp
        from app.api.vistas import vistas_bp  # Controlador de renderizado HTML
        from app.api.automatizacion import automatizacion_bp
        from app.api.publicidad import publicidad_bp

        # 2. Registrar Blueprints de la API de datos (Lógica JSON)
        app.register_blueprint(auth_bp)
        app.register_blueprint(productos_bp)
        app.register_blueprint(pedidos_bp)
        app.register_blueprint(automatizacion_bp)
        app.register_blueprint(publicidad_bp)

        # 3. Registrar Blueprint del Entorno Gráfico (Monolito Web)
        # CRÍTICO: NO debe llevar 'url_prefix' para que responda en la raíz "/"
        app.register_blueprint(vistas_bp)

    return app