import sys
import os

# Добавляем путь к проекту
path = '/home/ваш_логин/mysite'
if path not in sys.path:
    sys.path.append(path)

# Импортируем приложение
from app import app as application

# Для базы данных
os.environ['DATABASE_URL'] = 'sqlite:///flowers.db'