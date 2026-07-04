from database import db
from datetime import datetime
import json

class Bouquet(db.Model):
    __tablename__ = 'bouquets'
    
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.String(500))
    price = db.Column(db.Float, nullable=False)
    image = db.Column(db.String(200))
    category = db.Column(db.String(50))  # birthday, wedding, apology, nogift
    flowers = db.Column(db.Text)  # JSON with flowers list
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'description': self.description,
            'price': self.price,
            'image': self.image,
            'category': self.category,
            'flowers': json.loads(self.flowers) if self.flowers else [],
            'is_active': self.is_active
        }

class Order(db.Model):
    __tablename__ = 'orders'
    
    id = db.Column(db.Integer, primary_key=True)
    order_number = db.Column(db.String(20), unique=True, nullable=False)
    
    # Customer info
    customer_name = db.Column(db.String(100))
    customer_phone = db.Column(db.String(20))
    customer_email = db.Column(db.String(100))
    customer_telegram_id = db.Column(db.String(50))
    
    # Order details
    bouquet_id = db.Column(db.Integer, db.ForeignKey('bouquets.id'))
    bouquet_shape = db.Column(db.String(50))
    selected_flowers = db.Column(db.Text)  # JSON
    total_price = db.Column(db.Float)
    
    # Delivery
    delivery_address = db.Column(db.String(200))
    receiver_name = db.Column(db.String(100))
    notes = db.Column(db.Text)
    
    # Video message
    video_message = db.Column(db.String(200))  # path or URL
    video_status = db.Column(db.String(20), default='pending')  # pending, approved, rejected
    
    # Payment
    payment_id = db.Column(db.String(100))
    payment_status = db.Column(db.String(20), default='pending')  # pending, paid, failed
    
    # QR code
    qr_code = db.Column(db.String(200))  # path
    tracking_number = db.Column(db.String(50))
    
    # Status
    status = db.Column(db.String(20), default='new')  # new, processing, delivery, completed, cancelled
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    def to_dict(self):
        return {
            'id': self.id,
            'order_number': self.order_number,
            'customer_name': self.customer_name,
            'customer_phone': self.customer_phone,
            'customer_email': self.customer_email,
            'bouquet': Bouquet.query.get(self.bouquet_id).to_dict() if self.bouquet_id else None,
            'bouquet_shape': self.bouquet_shape,
            'selected_flowers': json.loads(self.selected_flowers) if self.selected_flowers else {},
            'total_price': self.total_price,
            'delivery_address': self.delivery_address,
            'receiver_name': self.receiver_name,
            'notes': self.notes,
            'video_message': self.video_message,
            'video_status': self.video_status,
            'payment_status': self.payment_status,
            'qr_code': self.qr_code,
            'tracking_number': self.tracking_number,
            'status': self.status,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }