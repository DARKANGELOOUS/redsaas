from flask import Blueprint, request, jsonify
from app.models.tables import Pedido, Cliente
from app import db
from datetime import datetime

pedidos_bp = Blueprint('pedidos', __name__, url_prefix='/api/pedidos')

@pedidos_bp.route('/capturar-carrito', methods=['POST'])
def capturar_carrito():
    data = request.get_json() or {}
    
    nombre = data.get('nombre')
    telefono = data.get('telefono')
    red_id = data.get('red_id')
    total = data.get('total', 0.0)
    
    if not nombre or not telefono or not red_id:
        return jsonify({"success": False, "error": "Datos incompletos para la captura temprana"}), 400
        
    try:
        # 1. Buscar o registrar al cliente en la base de datos
        cliente = Cliente.query.filter_by(telefono=telefono).first()
        if not cliente:
            cliente = Cliente(nombre=nombre, telefono=telefono)
            db.session.add(cliente)
            db.session.flush() # Para obtener el ID del cliente de inmediato
            
        # 2. Crear el intento de compra como un carrito abandonado preventivo
        nuevo_pedido = Pedido(
            red_id=red_id,
            cliente_id=cliente.id,
            total=total,
            estatus='carrito_abandonado',
            fecha_creacion=datetime.utcnow()
        )
        
        db.session.add(nuevo_pedido)
        db.session.commit()
        
        return jsonify({"success": True, "mensaje": "Carrito capturado con éxito", "pedido_id": nuevo_pedido.id}), 201
        
    except Exception as e:
        db.session.rollback()
        return jsonify({"success": False, "error": str(e)}), 500