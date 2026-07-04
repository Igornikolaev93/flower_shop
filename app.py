from flask import Flask, render_template, request, jsonify, url_for
from flask_cors import CORS
from datetime import datetime
import json
import os
import qrcode
import uuid
import requests
import base64

from config import Config
from database import db, init_db
from models import Bouquet, Order

app = Flask(__name__, template_folder='templates', static_folder='static')
app.config.from_object(Config)
CORS(app)
init_db(app)

# ===== Функции для работы с YooKassa =====
def create_yookassa_payment(order_id, amount, description):
    """Создание платежа через ЮKassa"""
    if not Config.YOOKASSA_SHOP_ID or not Config.YOOKASSA_SECRET_KEY:
        print("⚠️ YooKassa не настроен. Используем тестовый режим.")
        return {
            'id': f'test_{order_id}',
            'confirmation': {
                'confirmation_url': f"{Config.SITE_URL}/payment/success/{order_id}"
            }
        }
    
    auth = base64.b64encode(f"{Config.YOOKASSA_SHOP_ID}:{Config.YOOKASSA_SECRET_KEY}".encode()).decode()
    
    payload = {
        "amount": {
            "value": str(amount),
            "currency": "RUB"
        },
        "confirmation": {
            "type": "redirect",
            "return_url": f"{Config.SITE_URL}/payment/success/{order_id}"
        },
        "capture": True,
        "description": description,
        "metadata": {
            "order_id": order_id
        }
    }
    
    headers = {
        "Authorization": f"Basic {auth}",
        "Content-Type": "application/json"
    }
    
    try:
        response = requests.post(
            "https://api.yookassa.ru/v3/payments",
            json=payload,
            headers=headers
        )
        return response.json()
    except Exception as e:
        print(f"Payment error: {e}")
        return None

# ===== Страницы сайта =====
@app.route('/')
def index():
    """Главная страница"""
    bouquets = Bouquet.query.filter_by(is_active=True).all()
    return render_template('index.html', bouquets=bouquets)

@app.route('/api/bouquets')
def get_bouquets():
    """API: получить все букеты"""
    category = request.args.get('category')
    query = Bouquet.query.filter_by(is_active=True)
    if category:
        query = query.filter_by(category=category)
    return jsonify([b.to_dict() for b in query.all()])

@app.route('/api/order', methods=['POST'])
def create_order():
    """API: создать заказ"""
    data = request.json
    
    if not data:
        return jsonify({'success': False, 'error': 'No data provided'}), 400
    
    order_number = f"FL-{datetime.now().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
    
    try:
        order = Order(
            order_number=order_number,
            customer_name=data.get('full_name'),
            customer_phone=data.get('phone'),
            customer_email=data.get('email'),
            customer_telegram_id=data.get('telegram_id'),
            bouquet_id=data.get('bouquet_id'),
            bouquet_shape=data.get('bouquet_shape', 'round'),
            selected_flowers=json.dumps(data.get('selected_flowers', {})),
            total_price=data.get('total_price', 0),
            delivery_address=data.get('address'),
            receiver_name=data.get('receiver_name'),
            notes=data.get('notes', ''),
            video_message=data.get('video_message', '')
        )
        
        db.session.add(order)
        db.session.commit()
        
        # Генерируем QR-код
        qr_data = f"{Config.SITE_URL}/track/{order_number}"
        qr = qrcode.make(qr_data)
        qr_path = f"static/qr/{order_number}.png"
        os.makedirs("static/qr", exist_ok=True)
        qr.save(qr_path)
        order.qr_code = qr_path
        db.session.commit()
        
        # Создаём платеж
        payment = create_yookassa_payment(
            order.id,
            order.total_price,
            f"Заказ {order_number}"
        )
        
        if payment and payment.get('confirmation'):
            order.payment_id = payment.get('id')
            order.payment_status = 'pending'
            db.session.commit()
            
            return jsonify({
                'success': True,
                'order_id': order.id,
                'order_number': order_number,
                'payment_url': payment['confirmation']['confirmation_url'],
                'qr_code': url_for('static', filename=f'qr/{order_number}.png')
            })
        
        return jsonify({
            'success': True,
            'order_id': order.id,
            'order_number': order_number,
            'payment_url': f'{Config.SITE_URL}/payment/success/{order.id}',
            'qr_code': url_for('static', filename=f'qr/{order_number}.png')
        })
        
    except Exception as e:
        db.session.rollback()
        print(f"Error creating order: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/order/<int:order_id>/status', methods=['GET'])
def get_order_status(order_id):
    """API: получить статус заказа"""
    order = Order.query.get(order_id)
    if not order:
        return jsonify({'error': 'Order not found'}), 404
    return jsonify(order.to_dict())

@app.route('/payment/success/<int:order_id>')
def payment_success(order_id):
    """Страница успешной оплаты"""
    order = Order.query.get(order_id)
    if order:
        order.payment_status = 'paid'
        order.status = 'processing'
        db.session.commit()
    return render_template('payment_success.html', order=order)

@app.route('/track/<order_number>')
def track_order(order_number):
    """Страница отслеживания заказа"""
    order = Order.query.filter_by(order_number=order_number).first()
    if order:
        return render_template('track.html', order=order)
    return render_template('404.html'), 404

# ===== CRM API (для админа) =====
@app.route('/api/admin/orders')
def admin_orders():
    """CRM: список заказов"""
    orders = Order.query.order_by(Order.created_at.desc()).all()
    return jsonify([o.to_dict() for o in orders])

@app.route('/api/admin/order/<int:order_id>', methods=['PUT'])
def admin_update_order(order_id):
    """CRM: обновить заказ"""
    order = Order.query.get(order_id)
    if not order:
        return jsonify({'error': 'Order not found'}), 404
    
    data = request.json
    if 'status' in data:
        order.status = data['status']
    if 'tracking_number' in data:
        order.tracking_number = data['tracking_number']
    if 'video_status' in data:
        order.video_status = data['video_status']
    
    db.session.commit()
    return jsonify(order.to_dict())

@app.route('/api/admin/analytics')
def admin_analytics():
    """CRM: аналитика"""
    from sqlalchemy import func
    
    total_orders = Order.query.count()
    total_revenue = db.session.query(func.sum(Order.total_price)).filter_by(payment_status='paid').scalar() or 0
    avg_check = db.session.query(func.avg(Order.total_price)).filter_by(payment_status='paid').scalar() or 0
    
    popular = db.session.query(
        Order.bouquet_id, func.count(Order.bouquet_id)
    ).group_by(Order.bouquet_id).order_by(func.count(Order.bouquet_id).desc()).limit(5).all()
    
    popular_bouquets = []
    for bouquet_id, count in popular:
        bouquet = Bouquet.query.get(bouquet_id)
        if bouquet:
            popular_bouquets.append({'name': bouquet.name, 'count': count})
    
    status_stats = db.session.query(Order.status, func.count(Order.status)).group_by(Order.status).all()
    
    return jsonify({
        'total_orders': total_orders,
        'total_revenue': total_revenue,
        'avg_check': avg_check,
        'popular_bouquets': popular_bouquets,
        'status_stats': dict(status_stats)
    })

# ===== Инициализация данных =====
def init_data():
    """Заполнение базы данных тестовыми букетами"""
    if Bouquet.query.count() == 0:
        bouquets = [
            {
                'name': 'Белые цветы',
                'description': 'Нежный букет для любого случая',
                'price': 5550,
                'image': 'gr1.png',
                'category': 'birthday',
                'flowers': json.dumps(['роза белая', 'лилия', 'гипсофила'])
            },
            {
                'name': 'Пурпурные розы',
                'description': 'Элегантный букет из пурпурных роз',
                'price': 8550,
                'image': 'rose.png',
                'category': 'wedding',
                'flowers': json.dumps(['роза пурпурная', 'эустома'])
            },
            {
                'name': 'Красный букет',
                'description': 'Страстный букет для любимых',
                'price': 15550,
                'image': 'white.png',
                'category': 'apology',
                'flowers': json.dumps(['роза красная', 'тюльпан', 'гвоздика'])
            },
            {
                'name': 'Весенний микс',
                'description': 'Яркий весенний букет',
                'price': 2800,
                'image': 'gr1.png',
                'category': 'nogift',
                'flowers': json.dumps(['тюльпан', 'нарцисс', 'гиацинт'])
            },
            {
                'name': 'Свадебный букет',
                'description': 'Идеальный букет для невесты',
                'price': 12550,
                'image': 'rose.png',
                'category': 'wedding',
                'flowers': json.dumps(['пион', 'роза', 'эустома'])
            },
            {
                'name': 'Букет извинения',
                'description': 'Красивый жест для примирения',
                'price': 9550,
                'image': 'white.png',
                'category': 'apology',
                'flowers': json.dumps(['роза', 'тюльпан', 'лаванда'])
            }
        ]
        
        for b in bouquets:
            bouquet = Bouquet(**b)
            db.session.add(bouquet)
        db.session.commit()
        print("📦 Букеты добавлены в базу данных")

# ===== Создание шаблонов =====
def create_templates():
    """Создание недостающих шаблонов"""
    templates = {
        'payment_success.html': '''
<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <title>Оплата прошла успешно</title>
    <style>
        body { font-family: Arial, sans-serif; text-align: center; padding: 50px; background: #f7f6f4; }
        .success { color: #4CAF50; font-size: 48px; }
        h1 { color: #4e1807; }
        .btn { background: #4e1807; color: white; padding: 15px 30px; border-radius: 30px; text-decoration: none; display: inline-block; margin-top: 20px; }
    </style>
</head>
<body>
    <div class="success">✅</div>
    <h1>Оплата прошла успешно!</h1>
    <p>Ваш заказ #{{ order.order_number }} принят в работу.</p>
    <p>Мы отправим уведомление, когда букет будет готов.</p>
    <a href="/" class="btn">На главную</a>
</body>
</html>
''',
        'track.html': '''
<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <title>Отслеживание заказа</title>
    <style>
        body { font-family: Arial, sans-serif; padding: 50px; background: #f7f6f4; }
        .container { max-width: 600px; margin: 0 auto; background: white; padding: 30px; border-radius: 20px; }
        h1 { color: #4e1807; }
        .status { font-size: 24px; margin: 20px 0; }
        .info { color: #666; }
        .btn { background: #4e1807; color: white; padding: 10px 20px; border-radius: 20px; text-decoration: none; }
    </style>
</head>
<body>
    <div class="container">
        <h1>📦 Заказ #{{ order.order_number }}</h1>
        <div class="status">Статус: {{ order.status }}</div>
        <div class="info">
            <p>Получатель: {{ order.receiver_name }}</p>
            <p>Адрес: {{ order.delivery_address }}</p>
            <p>Трек-номер: {{ order.tracking_number or 'Скоро будет доступен' }}</p>
        </div>
        <a href="/" class="btn">На главную</a>
    </div>
</body>
</html>
''',
        '404.html': '''
<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <title>Страница не найдена</title>
    <style>
        body { font-family: Arial, sans-serif; text-align: center; padding: 50px; background: #f7f6f4; }
        h1 { font-size: 72px; color: #4e1807; }
        .btn { background: #4e1807; color: white; padding: 15px 30px; border-radius: 30px; text-decoration: none; display: inline-block; margin-top: 20px; }
    </style>
</head>
<body>
    <h1>404</h1>
    <p>Страница не найдена</p>
    <a href="/" class="btn">На главную</a>
</body>
</html>
'''
    }
    
    for name, content in templates.items():
        path = os.path.join('templates', name)
        if not os.path.exists(path):
            with open(path, 'w', encoding='utf-8') as f:
                f.write(content)
            print(f"📄 Создан шаблон: {name}")

# ===== Запуск =====
if __name__ == '__main__':
    with app.app_context():
        create_templates()
        init_data()
    app.run(debug=True, host='0.0.0.0', port=5000)