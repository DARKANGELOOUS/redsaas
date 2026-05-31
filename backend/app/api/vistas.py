from flask import Blueprint, render_template, redirect, url_for, session, request
from app.models.tables import Pedido, Cliente, Usuario, Producto
from app import db
from sqlalchemy import func

vistas_bp = Blueprint('vistas', __name__)

# 1. Ruta de la raíz (Login)
@vistas_bp.route('/')
def login_page():
    if 'usuario_id' in session:
        return redirect(url_for('vistas.dashboard_page'))
    return render_template('login.html')

# 2. Ruta del Dashboard (¡Protegida con sesión real!)
@vistas_bp.route('/dashboard')
def dashboard_page():
    # Validamos si la líder realmente inició sesión con su Gmail
    usuario_id = session.get('usuario_id')
    if not usuario_id:
        return redirect(url_for('vistas.login_page'))

    usuario = Usuario.query.get(usuario_id)
    if not usuario:
        return "Usuario no encontrado", 404
        
    # Agregaciones financieras basadas en la red de la líder conectada
    carritos_abandonados = db.session.query(func.sum(Pedido.total)).filter(
        Pedido.red_id == usuario.red_id, Pedido.estatus == 'carrito_abandonado'
    ).scalar() or 0.0

    ventas_totales = db.session.query(func.sum(Pedido.total)).filter(
        Pedido.red_id == usuario.red_id, Pedido.estatus.in_(['pagado', 'enviado'])
    ).scalar() or 0.0

    total_pedidos = Pedido.query.filter_by(red_id=usuario.red_id).count()

    carritos_detallados = Pedido.query.filter_by(
        red_id=usuario.red_id, estatus='carrito_abandonado'
    ).order_by(Pedido.fecha_creacion.desc()).all()

    return render_template(
        'dashboard.html',
        dinero_abandonado=carritos_abandonados,
        ventas_totales=ventas_totales,
        total_pedidos=total_pedidos,
        carritos=carritos_detallados
    )

# 3. Ruta de la Tienda Express Pública (El catálogo del cliente)
@vistas_bp.route('/tienda/<int:red_id>')
def tienda_page(red_id):
    # Buscamos si la red existe a través de su líder
    lider = Usuario.query.filter_by(red_id=red_id).first()
    if not lider:
        return "Esta tienda no existe en nuestra red de distribución.", 404
        
    # Traemos los productos de Sheló Nabel dados de alta en la BD
    productos = Producto.query.all()
    
    return render_template('tienda.html', lider=lider, productos=productos, red_id=red_id)