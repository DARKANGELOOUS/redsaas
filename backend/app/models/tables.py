from app import db
from datetime import datetime

class Red(db.Model):
    __tablename__ = 'redes'
    
    id = db.Column(db.Integer, primary_key=True)
    nombre_red = db.Column(db.String(100), nullable=False)
    subdominio = db.Column(db.String(50), unique=True, nullable=False)
    fecha_creacion = db.Column(db.DateTime, default=datetime.utcnow)
    
    usuarios = db.relationship('Usuario', backref='red', lazy=True)
    productos = db.relationship('Producto', backref='red', lazy=True)
    clientes = db.relationship('Cliente', backref='red', lazy=True)
    pedidos = db.relationship('Pedido', backref='red', lazy=True)

class Usuario(db.Model):
    __tablename__ = 'usuarios'
    
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    rol = db.Column(db.String(20), default='vendedora')
    red_id = db.Column(db.Integer, db.ForeignKey('redes.id'), nullable=False)
    fecha_registro = db.Column(db.DateTime, default=datetime.utcnow)

class Producto(db.Model):
    __tablename__ = 'productos'
    
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(150), nullable=False)
    descripcion = db.Column(db.Text)
    precio = db.Column(db.Float, nullable=False)
    sku = db.Column(db.String(50))
    imagen_url = db.Column(db.String(255))
    disponible = db.Column(db.Boolean, default=True)
    red_id = db.Column(db.Integer, db.ForeignKey('redes.id'), nullable=False)
    fecha_creacion = db.Column(db.DateTime, default=datetime.utcnow)
    
    detalles = db.relationship('DetallePedido', backref='producto', lazy=True)

# 👤 NUEVA TABLA: CLIENTES (COMPRADORES)
class Cliente(db.Model):
    __tablename__ = 'clientes'
    
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(100), nullable=False)
    telefono = db.Column(db.String(20), nullable=False) # Vital para WhatsApp Cloud API
    email = db.Column(db.String(120))
    red_id = db.Column(db.Integer, db.ForeignKey('redes.id'), nullable=False)
    fecha_registro = db.Column(db.DateTime, default=datetime.utcnow)
    
    pedidos = db.relationship('Pedido', backref='cliente', lazy=True)

# 📦 NUEVA TABLA: PEDIDOS Y CARRITOS ABANDONADOS
class Pedido(db.Model):
    __tablename__ = 'pedidos'
    
    id = db.Column(db.Integer, primary_key=True)
    cliente_id = db.Column(db.Integer, db.ForeignKey('clientes.id'), nullable=False)
    red_id = db.Column(db.Integer, db.ForeignKey('redes.id'), nullable=False)
    total = db.Column(db.Float, default=0.0)
    
    # Estatus: 'carrito_abandonado', 'pendiente_pago', 'pagado', 'enviado'
    estatus = db.Column(db.String(30), default='carrito_abandonado') 
    
    guia_paqueteria = db.Column(db.String(100)) # Para el panel de logística
    fecha_creacion = db.Column(db.DateTime, default=datetime.utcnow)
    fecha_actualizacion = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    detalles = db.relationship('DetallePedido', backref='pedido', cascade="all, delete-orphan", lazy=True)

# 📑 NUEVA TABLA: DETALLE DE LOS PRODUCTOS COMPRADOS
class DetallePedido(db.Model):
    __tablename__ = 'detalles_pedido'
    
    id = db.Column(db.Integer, primary_key=True)
    pedido_id = db.Column(db.Integer, db.ForeignKey('pedidos.id'), nullable=False)
    producto_id = db.Column(db.Integer, db.ForeignKey('productos.id'), nullable=False)
    cantidad = db.Column(db.Integer, nullable=False, default=1)
    precio_unitario = db.Column(db.Float, nullable=False) # Guardamos el precio del momento de compra