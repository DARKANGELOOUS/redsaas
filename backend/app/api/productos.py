from flask import Blueprint, request, jsonify
from app import db
from app.models.tables import Producto, Usuario
from flask_jwt_extended import jwt_required, get_jwt_identity, get_jwt
from app.tasks import simular_generacion_multimedia

productos_bp = Blueprint('productos', __name__, url_prefix='/api/productos')

# 1. Crear un producto (Solo accesible para el rol 'lider')
@productos_bp.route('/crear', methods=['POST'])
@jwt_required()
def crear_producto():
    claims = get_jwt()
    if claims.get("rol") != "lider":
        return jsonify({"error": "No tienes permisos de administrador para añadir productos"}), 403
        
    usuario_id = get_jwt_identity()
    usuario = Usuario.query.get(usuario_id)
    data = request.get_json()
    
    if not data or 'nombre' not in data or 'precio' not in data:
        return jsonify({"error": "Faltan datos obligatorios (nombre, precio)"}), 400
        
    nuevo_producto = Producto(
        nombre=data['nombre'],
        descripcion=data.get('descripcion', ''),
        precio=float(data['precio']),
        sku=data.get('sku', ''),
        imagen_url=data.get('imagen_url', ''),
        red_id=usuario.red_id
    )
    
    db.session.add(nuevo_producto)
    db.session.commit()
    
    return jsonify({"mensaje": "Producto agregado al catálogo", "id": nuevo_producto.id}), 201
    
# 2. Obtener el catálogo completo de una red (Público para la tienda web/bot)
@productos_bp.route('/catalogo/<subdominio>', methods=['GET'])
def obtener_catalogo(subdominio):
    from app.models.tables import Red
    red = Red.query.filter_by(subdominio=subdominio).first()
    if not red:
        return jsonify({"error": "Red no encontrada"}), 404
        
    productos = Producto.query.filter_by(red_id=red.id, disponible=True).all()
    lista_productos = [{
        "id": p.id,
        "nombre": p.nombre,
        "descripcion": p.descripcion,
        "precio": p.precio,
        "sku": p.sku,
        "imagen_url": p.imagen_url
    } for p in productos]
    
    return jsonify({"red": red.nombre_red, "productos": lista_productos}), 200

# 3. Disparar generación automática de contenido con IA en segundo plano
@productos_bp.route('/<int:producto_id>/generar-marketing', methods=['POST'])
@jwt_required()
def disparar_generacion_video(producto_id):
    producto = Producto.query.get_or_404(producto_id)
    
    # Delegamos el trabajo pesado a Celery de inmediato
    tarea = simular_generacion_multimedia.delay(producto.nombre)
    
    return jsonify({
        "mensaje": "El motor de IA está procesando el material de marketing de forma asíncrona.",
        "task_id": tarea.id,
        "estatus": "Procesando"
    }), 202