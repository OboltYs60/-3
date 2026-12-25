import io
import os
import re
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import date, datetime, time, timedelta
from decimal import Decimal


TEST_DB = os.path.join(tempfile.gettempdir(), 'dogcake_v2_test.db')
for _suffix in ('', '-journal', '-wal', '-shm'):
    try:
        os.remove(TEST_DB + _suffix)
    except FileNotFoundError:
        pass
os.environ['DATABASE_URL'] = 'sqlite:///' + TEST_DB.replace('\\', '/')
os.environ['SECRET_KEY'] = 'test-secret-key-for-unit-tests'

from app import (  # noqa: E402
    app, build_admin_grooming_slots, build_grooming_slots, slot_in_schedule,
)
from init_db import init_database  # noqa: E402
from models import (  # noqa: E402
    db, User, Pet, Product, ProductReview, Order, OrderItem,
    GroomingRequest, Review, CustomCakeRequest, Notification,
    PromoCode, PartnerAd, GalleryItem, FaqItem, ProductImage,
)


def csrf_from(client, path):
    html = client.get(path).get_data(as_text=True)
    match = re.search(r'name="csrf_token" value="([^"]+)"', html)
    if not match:
        raise AssertionError(f'CSRF token not found on {path}')
    return match.group(1)


def login(client, email, password):
    token = csrf_from(client, '/login')
    response = client.post('/login', data={
        'csrf_token': token, 'email': email, 'password': password,
    }, follow_redirects=True)
    return response


def register_user(client, email='new@example.com', phone='+7 900 111-22-33', name='Новый Покупатель'):
    token = csrf_from(client, '/register')
    return client.post('/register', data={
        'csrf_token': token, 'full_name': name, 'email': email,
        'phone': phone, 'password': 'secret1',
    }, follow_redirects=True)


class DogCakeFlowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app.config['TESTING'] = True
        app.config['WTF_CSRF_ENABLED'] = False

    def setUp(self):
        with redirect_stdout(io.StringIO()):
            init_database()

    def test_public_catalog_uses_real_vk_data(self):
        client = app.test_client()
        page = client.get('/').get_data(as_text=True)
        self.assertIn('Мясо много не бывает', page)
        self.assertIn('5 минут счастья', page)
        self.assertIn('И мне, и тебе', page)
        self.assertIn('печень и лёгкое', page)
        self.assertIn('за кг', page)
        self.assertNotIn('Мясное многообразие', page)
        self.assertNotIn('Мясное ассорти', page)
        self.assertIn('Наши работы', page)
        self.assertIn('Частые вопросы', page)

        filtered = client.get('/?cat=muffins').get_data(as_text=True)
        self.assertIn('Маффин', filtered)
        self.assertIn('Найдено: 1', filtered)
        self.assertNotIn('href="/product/1"', filtered)

        searched = client.get('/?q=печень').get_data(as_text=True)
        self.assertIn('Печенье «И мне, и тебе»', searched)

        detail_3 = client.get('/product/3').get_data(as_text=True)
        self.assertIn('Палочки из куриной печени', detail_3)
        self.assertIn('Посмотрели', detail_3)
        self.assertIn('Покупатель', detail_3)

    def test_product_views_increment_once_per_session(self):
        client = app.test_client()
        with app.app_context():
            before = db.session.get(Product, 1).views
        client.get('/product/1')
        client.get('/product/1')
        with app.app_context():
            after = db.session.get(Product, 1).views
        self.assertEqual(after, before + 1)

    def test_csrf_is_required(self):
        client = app.test_client()
        response = client.post('/login', data={'email': 'user@dogcake.ru', 'password': 'user123'})
        self.assertEqual(response.status_code, 400)
        response = client.post('/cart/add/1', data={})
        self.assertEqual(response.status_code, 400)

    def test_registration_login_logout_and_notifications(self):
        client = app.test_client()
        response = register_user(client, email='alice@example.com', phone='+7 912 345-67-89', name='Алиса')
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn('Регистрация прошла успешно', html)
        with app.app_context():
            user = User.query.filter_by(email='alice@example.com').first()
            self.assertIsNotNone(user)
            self.assertNotEqual(user.password_hash, 'secret1')
            self.assertEqual(user.phone, '+7 912 345-67-89')
            self.assertEqual(Notification.query.filter_by(user_id=user.id).count(), 1)

        response = login(client, 'alice@example.com', 'secret1')
        self.assertEqual(response.status_code, 200)
        self.assertIn('Вы успешно вошли', response.get_data(as_text=True))
        self.assertEqual(client.get('/profile').status_code, 200)

        response = client.get('/notifications')
        self.assertEqual(response.status_code, 200)
        self.assertIn('Добро пожаловать', response.get_data(as_text=True))
        with app.app_context():
            user = User.query.filter_by(email='alice@example.com').first()
            self.assertEqual(Notification.query.filter_by(user_id=user.id, is_read=False).count(), 0)

        token = csrf_from(client, '/')
        response = client.post('/logout', data={'csrf_token': token}, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn('Вы вышли из системы', response.get_data(as_text=True))
        response = client.get('/profile')
        self.assertEqual(response.status_code, 302)
        self.assertIn('/login', response.headers['Location'])

    def test_login_accepts_phone_and_rejects_bad_password(self):
        client = app.test_client()
        bad = login(client, 'user@dogcake.ru', 'wrong')
        self.assertIn('Неверный логин или пароль', bad.get_data(as_text=True))
        good = login(client, '+7 900 000-00-00', 'user123')
        self.assertIn('Вы успешно вошли', good.get_data(as_text=True))

    def test_cart_promo_checkout_and_product_review(self):
        client = app.test_client()
        register_user(client, email='buyer@example.com', phone='+7 900 222-33-44', name='Покупатель')
        login(client, 'buyer@example.com', 'secret1')
        token = csrf_from(client, '/')

        r = client.post('/cart/add/1', data={'csrf_token': token, 'next': '/'}, follow_redirects=True)
        self.assertEqual(r.status_code, 200)
        self.assertIn('добавлен в корзину', r.get_data(as_text=True))
        client.post('/cart/add/2', data={'csrf_token': token, 'next': '/'})
        client.post('/cart/add/2', data={'csrf_token': token})
        page = client.get('/cart').get_data(as_text=True)
        self.assertIn('Торт «Мясо много не бывает»', page)
        self.assertIn('Маффин «5 минут счастья»', page)
        self.assertIn('600', page)
        token = csrf_from(client, '/cart')
        r = client.post('/cart/apply-promo', data={'csrf_token': token, 'promo_code': 'dogcake10'}, follow_redirects=True)
        self.assertIn('Промокод применён', r.get_data(as_text=True))
        page = r.get_data(as_text=True)
        self.assertIn('DOGCAKE10', page)
        self.assertIn('540', page)

        # Дата в прошлом не принимается.
        token = csrf_from(client, '/cart')
        r = client.post('/checkout', data={
            'csrf_token': token, 'address': 'г. Ижевск, ул. Тестовая, 1',
            'phone': '+7 900 222-33-44', 'preferred_date': date.today().isoformat(),
        }, follow_redirects=True)
        self.assertIn('Выберите дату', r.get_data(as_text=True))
        with app.app_context():
            self.assertEqual(Order.query.count(), 1)  # только сид-заказ

        token = csrf_from(client, '/cart')
        tomorrow = (date.today() + timedelta(days=1)).isoformat()
        r = client.post('/checkout', data={
            'csrf_token': token, 'address': 'г. Ижевск, ул. Тестовая, 1',
            'phone': '+7 900 222-33-44', 'preferred_date': tomorrow,
            'comment': 'Позвоните за час',
        }, follow_redirects=True)
        self.assertEqual(r.status_code, 200)
        html = r.get_data(as_text=True)
        self.assertIn('оформлен', html)
        self.assertIn('Заказ №2', html)
        with app.app_context():
            order = Order.query.order_by(Order.id.desc()).first()
            self.assertEqual(order.total, Decimal('540.00'))
            self.assertEqual(order.promo_code, 'DOGCAKE10')
            self.assertEqual(order.promo_discount, Decimal('60.00'))
            self.assertEqual(len(order.items), 2)
            self.assertEqual(order.status, 'Новый')
            promo = PromoCode.query.filter_by(code='DOGCAKE10').first()
            self.assertTrue(promo.is_used)
            self.assertEqual(db.session.get(Product, 1).stock, 9)
            self.assertEqual(db.session.get(Product, 2).stock, 48)
            buyer = User.query.filter_by(email='buyer@example.com').first()
            self.assertTrue(Notification.query.filter(Notification.user_id == buyer.id, Notification.title.ilike('%Заказ%')).first() is not None)
        page = client.get('/cart').get_data(as_text=True)
        self.assertIn('Пока пусто', page)

        # Повторное применение того же промокода и промокод при наличии заказа.
        token = csrf_from(client, '/')
        client.post('/cart/add/3', data={'csrf_token': token})
        token = csrf_from(client, '/cart')
        r = client.post('/cart/apply-promo', data={'csrf_token': token, 'promo_code': 'DOGCAKE10'}, follow_redirects=True)
        html = r.get_data(as_text=True)
        self.assertTrue('не найден' in html or 'только для первой покупки' in html)

        # Отзыв на купленный товар.
        token = csrf_from(client, '/product/1')
        r = client.post('/product/1/review', data={'csrf_token': token, 'rating': '5', 'text': 'Очень вкусный торт, пёс в восторге!'}, follow_redirects=True)
        self.assertEqual(r.status_code, 200)
        self.assertIn('Очень вкусный торт', r.get_data(as_text=True))
        with app.app_context():
            buyer = User.query.filter_by(email='buyer@example.com').first()
            self.assertEqual(ProductReview.query.filter_by(user_id=buyer.id, product_id=1).count(), 1)
        token = csrf_from(client, '/product/1')
        client.post('/product/1/review', data={'csrf_token': token, 'rating': '1', 'text': 'Дубль'}, follow_redirects=True)
        with app.app_context():
            buyer = User.query.filter_by(email='buyer@example.com').first()
            self.assertEqual(ProductReview.query.filter_by(user_id=buyer.id, product_id=1).count(), 1)

        # Нельзя оставить отзыв на непокупленный товар.
        token = csrf_from(client, '/product/3')
        r = client.post('/product/3/review', data={'csrf_token': token, 'rating': '5', 'text': 'Покупки не было'}, follow_redirects=True)
        self.assertIn('только после покупки', r.get_data(as_text=True))
        with app.app_context():
            buyer = User.query.filter_by(email='buyer@example.com').first()
            self.assertEqual(ProductReview.query.filter_by(user_id=buyer.id, product_id=3).count(), 0)

    def test_checkout_rejects_short_address_and_keeps_cart(self):
        client = app.test_client()
        login(client, 'user@dogcake.ru', 'user123')
        token = csrf_from(client, '/')
        client.post('/cart/add/2', data={'csrf_token': token})
        token = csrf_from(client, '/cart')
        r = client.post('/checkout', data={
            'csrf_token': token, 'address': 'а', 'phone': '+7 900 000-00-00',
        }, follow_redirects=True)
        self.assertIn('Адрес доставки', r.get_data(as_text=True))
        self.assertIn('Маффин', client.get('/cart').get_data(as_text=True))

    def test_grooming_booking_admin_approval_review(self):
        user_client = app.test_client()
        login(user_client, 'user@dogcake.ru', 'user123')
        page = user_client.get('/grooming').get_data(as_text=True)
        self.assertIn('Груминг-салон «Фауна»', page)
        self.assertIn('+7 922 681-88-75', page)

        with app.app_context():
            slots = [s for s in build_grooming_slots() if not s['taken']]
            self.assertGreaterEqual(len(slots), 2)
            first_slot = slots[0]['slot'].strftime('%Y-%m-%d %H:%M')
            second_slot = slots[1]['slot'].strftime('%Y-%m-%d %H:%M')
            before_count = GroomingRequest.query.count()

        token = csrf_from(user_client, '/grooming')
        r = user_client.post('/grooming', data={
            'csrf_token': token, 'pet_id': '1', 'service': 'Стрижка',
            'slot': first_slot, 'phone': '+7 900 000-00-00', 'comment': 'Сделать красиво',
            'breed': 'Корги', 'age_months': '18',
        }, follow_redirects=True)
        self.assertEqual(r.status_code, 200)
        self.assertIn('Заявка на груминг отправлена', r.get_data(as_text=True))
        with app.app_context():
            self.assertEqual(GroomingRequest.query.count(), before_count + 1)
            req = GroomingRequest.query.order_by(GroomingRequest.id.desc()).first()
            req_id = req.id
            self.assertEqual(req.status, 'Ожидает')

        # Занятый слот не принимается.
        token = csrf_from(user_client, '/grooming')
        r = user_client.post('/grooming', data={
            'csrf_token': token, 'pet_id': '1', 'service': 'Стрижка',
            'slot': first_slot, 'phone': '+7 900 000-00-00',
        }, follow_redirects=True)
        self.assertIn('уже занят', r.get_data(as_text=True))
        with app.app_context():
            self.assertEqual(GroomingRequest.query.count(), before_count + 1)

        # Вне расписания.
        token = csrf_from(user_client, '/grooming')
        r = user_client.post('/grooming', data={
            'csrf_token': token, 'pet_id': '1', 'service': 'Стрижка',
            'slot': '2026-01-01 03:00', 'phone': '+7 900 000-00-00',
        }, follow_redirects=True)
        self.assertIn('не входит в график', r.get_data(as_text=True))

        # Админ подтверждает.
        admin = app.test_client()
        login(admin, 'admin@dogcake.ru', 'admin123')
        token = csrf_from(admin, '/admin/grooming')
        r = admin.post(f'/admin/grooming/{req_id}/approve', data={'csrf_token': token, 'admin_comment': 'Ждём вас!'}, follow_redirects=True)
        self.assertEqual(r.status_code, 200)
        self.assertIn('Заявка подтверждена', r.get_data(as_text=True))
        with app.app_context():
            req = db.session.get(GroomingRequest, req_id)
            self.assertEqual(req.status, 'Подтверждена')
            self.assertEqual(Notification.query.filter_by(user_id=2, title='Груминг подтверждён').count(), 1)

        # Пользователь видит уведомление.
        notes = user_client.get('/notifications').get_data(as_text=True)
        self.assertIn('Груминг подтверждён', notes)

        # Админ завершает.
        token = csrf_from(admin, '/admin/grooming')
        r = admin.post(f'/admin/grooming/{req_id}/complete', data={'csrf_token': token}, follow_redirects=True)
        self.assertEqual(r.status_code, 200)
        with app.app_context():
            req = db.session.get(GroomingRequest, req_id)
            self.assertEqual(req.status, 'Завершена')

        # Пользователь оставляет отзыв.
        token = csrf_from(user_client, '/profile')
        r = user_client.post(f'/review/{req_id}', data={
            'csrf_token': token, 'rating': '5', 'text': 'Отличная стрижка, спасибо!',
        }, follow_redirects=True)
        self.assertEqual(r.status_code, 200)
        self.assertIn('Отличная стрижка', r.get_data(as_text=True))
        with app.app_context():
            self.assertEqual(Review.query.filter_by(grooming_id=req_id).count(), 1)
        token = csrf_from(user_client, '/profile')
        user_client.post(f'/review/{req_id}', data={'csrf_token': token, 'rating': '5', 'text': 'Ещё раз'})
        with app.app_context():
            self.assertEqual(Review.query.filter_by(grooming_id=req_id).count(), 1)
        self.assertIn('Отличная стрижка', user_client.get('/grooming').get_data(as_text=True))

        # Вторая заявка отклоняется админом.
        token = csrf_from(user_client, '/grooming')
        user_client.post('/grooming', data={
            'csrf_token': token, 'pet_id': '1', 'service': 'Купание и сушка',
            'slot': second_slot, 'phone': '+7 900 000-00-00',
        })
        with app.app_context():
            req2 = GroomingRequest.query.order_by(GroomingRequest.id.desc()).first()
            req2_id = req2.id
        token = csrf_from(admin, '/admin/grooming')
        admin.post(f'/admin/grooming/{req2_id}/reject', data={'csrf_token': token, 'admin_comment': 'К сожалению, мастер занят'})
        with app.app_context():
            self.assertEqual(db.session.get(GroomingRequest, req2_id).status, 'Отклонена')

    def _book_grooming(self, client, slot, service='Стрижка'):
        token = csrf_from(client, '/grooming')
        return client.post('/grooming', data={
            'csrf_token': token, 'pet_id': '1', 'service': service,
            'slot': slot.strftime('%Y-%m-%d %H:%M'),
            'phone': '+7 900 000-00-00', 'comment': 'Нужно много времени',
            'breed': 'Корги', 'age_months': '18',
        }, follow_redirects=True)

    def test_admin_can_extend_grooming_and_user_sees_notification(self):
        user_client = app.test_client()
        login(user_client, 'user@dogcake.ru', 'user123')
        admin = app.test_client()
        login(admin, 'admin@dogcake.ru', 'admin123')

        with app.app_context():
            target = build_admin_grooming_slots(8)[0]['slot']
            target_raw = target.strftime('%Y-%m-%d %H:%M')

        r = self._book_grooming(user_client, target)
        self.assertIn('Заявка на груминг отправлена', r.get_data(as_text=True))
        with app.app_context():
            req = GroomingRequest.query.order_by(GroomingRequest.id.desc()).first()
            req_id = req.id
            self.assertEqual(req.duration_hours, 2)
            self.assertEqual(req.ends_at, target + timedelta(hours=2))

        # Обычный пользователь не может открыть админскую форму.
        self.assertEqual(user_client.get(f'/admin/grooming/{req_id}/edit').status_code, 403)

        admin_list = admin.get('/admin/grooming').get_data(as_text=True)
        self.assertIn('Продлить или перенести', admin_list)
        self.assertIn(f'/admin/grooming/{req_id}/edit', admin_list)

        edit_html = admin.get(f'/admin/grooming/{req_id}/edit?duration=8').get_data(as_text=True)
        self.assertIn('8 часов', edit_html)
        self.assertIn(f'value="{target_raw}" selected', edit_html)

        token = csrf_from(admin, '/admin/grooming')
        r = admin.post(f'/admin/grooming/{req_id}/edit', data={
            'csrf_token': token, 'duration_hours': '8', 'slot': target_raw,
            'notice_comment': 'Длинная шерсть — нужно больше времени.',
        }, follow_redirects=True)
        self.assertIn('Время и длительность обновлены', r.get_data(as_text=True))

        with app.app_context():
            req = db.session.get(GroomingRequest, req_id)
            self.assertEqual(req.slot, target)
            self.assertEqual(req.duration_hours, 8)
            self.assertEqual(req.status, 'Ожидает')
            self.assertEqual(req.admin_comment, 'Длинная шерсть — нужно больше времени.')
            self.assertEqual(req.ends_at, target + timedelta(hours=8))
            notes = Notification.query.filter_by(user_id=2, title='Груминг продлён').all()
            self.assertEqual(len(notes), 1)
            self.assertIn('было', notes[0].text)
            self.assertIn('стало', notes[0].text)
            self.assertIn('2 ч', notes[0].text)
            self.assertIn('8 ч', notes[0].text)
            self.assertIn('Длинная шерсть', notes[0].text)

        profile = user_client.get('/profile').get_data(as_text=True)
        self.assertIn(
            f'{target.strftime("%d.%m.%Y")}, {target.strftime("%H:%M")}–'
            f'{(target + timedelta(hours=8)).strftime("%H:%M")}',
            profile,
        )
        self.assertIn('8 часов', profile)
        self.assertIn('продлено', profile)

        notes_html = user_client.get('/notifications').get_data(as_text=True)
        self.assertIn('Груминг продлён', notes_html)
        self.assertIn('Длинная шерсть', notes_html)

        # Увеличенная запись занимает все пересекающиеся с ней слоты.
        with app.app_context():
            same_day = [s for s in build_grooming_slots() if s['date'] == target.date()]
            self.assertTrue(same_day)
            for item in same_day:
                self.assertEqual(item['taken'], item['slot'] < target + timedelta(hours=8))

        r = self._book_grooming(user_client, target + timedelta(hours=2))
        self.assertIn('уже занят', r.get_data(as_text=True))

    def test_admin_cannot_extend_into_conflict_and_can_reschedule(self):
        user_client = app.test_client()
        login(user_client, 'user@dogcake.ru', 'user123')
        admin = app.test_client()
        login(admin, 'admin@dogcake.ru', 'admin123')

        with app.app_context():
            by_day = {}
            for item in build_grooming_slots():
                if not item['taken']:
                    by_day.setdefault(item['date'], []).append(item['slot'])
            chosen = None
            for day, starts in by_day.items():
                starts = sorted(starts)
                if len(starts) < 2:
                    continue
                first, second = starts[0], starts[1]
                gap = int((second - first).total_seconds() // 3600)
                conflict_duration = gap + 1
                if gap <= 6 and slot_in_schedule(first, conflict_duration):
                    chosen = (first, second, conflict_duration)
                    break
            self.assertIsNotNone(chosen, 'Не найдено два свободных слота для проверки конфликта')
            first_slot, second_slot, conflict_duration = chosen

        self.assertIn('Заявка на груминг отправлена', self._book_grooming(user_client, first_slot).get_data(as_text=True))
        self.assertIn('Заявка на груминг отправлена', self._book_grooming(user_client, second_slot).get_data(as_text=True))
        with app.app_context():
            active = GroomingRequest.query.filter_by(status='Ожидает').order_by(GroomingRequest.id).all()
            first_id = active[-2].id
            self.assertEqual(active[-2].slot, first_slot)
            self.assertEqual(active[-1].slot, second_slot)

        first_raw = first_slot.strftime('%Y-%m-%d %H:%M')
        conflict_html = admin.get(
            f'/admin/grooming/{first_id}/edit?duration={conflict_duration}'
        ).get_data(as_text=True)
        self.assertNotIn(f'value="{first_raw}"', conflict_html)

        # Продление до пересечения со второй заявкой запрещено.
        token = csrf_from(admin, '/admin/grooming')
        r = admin.post(f'/admin/grooming/{first_id}/edit', data={
            'csrf_token': token, 'duration_hours': str(conflict_duration),
            'slot': first_raw,
        }, follow_redirects=True)
        self.assertIn('уже занято другой записью', r.get_data(as_text=True))
        with app.app_context():
            req = db.session.get(GroomingRequest, first_id)
            self.assertEqual(req.slot, first_slot)
            self.assertEqual(req.duration_hours, 2)
            self.assertEqual(
                Notification.query.filter_by(user_id=2, title='Груминг продлён').count(), 0,
            )

            free_eight = build_admin_grooming_slots(8, exclude_id=first_id)
            self.assertTrue(free_eight)
            new_slot = free_eight[0]['slot']

        # На свободное время перенести можно — с уведомлением клиента.
        token = csrf_from(admin, '/admin/grooming')
        r = admin.post(f'/admin/grooming/{first_id}/edit', data={
            'csrf_token': token, 'duration_hours': '8',
            'slot': new_slot.strftime('%Y-%m-%d %H:%M'),
            'notice_comment': 'Перенесли на свободное время.',
        }, follow_redirects=True)
        self.assertIn('Время и длительность обновлены', r.get_data(as_text=True))
        with app.app_context():
            req = db.session.get(GroomingRequest, first_id)
            self.assertEqual(req.slot, new_slot)
            self.assertEqual(req.duration_hours, 8)
            self.assertEqual(req.admin_comment, 'Перенесли на свободное время.')
            note = Notification.query.filter_by(
                user_id=2, title='Запись на груминг перенесена и изменена',
            ).first()
            self.assertIsNotNone(note)
            self.assertIn('было', note.text)
            self.assertIn('стало', note.text)
            self.assertIn('8 ч', note.text)
            old_slot_info = next(
                item for item in build_grooming_slots() if item['slot'] == first_slot
            )
            self.assertFalse(old_slot_info['taken'])

    def test_grooming_edit_validation_boundaries_and_permissions(self):
        user_client = app.test_client()
        login(user_client, 'user@dogcake.ru', 'user123')
        admin = app.test_client()
        login(admin, 'admin@dogcake.ru', 'admin123')
        anonymous = app.test_client()

        with app.app_context():
            target = build_admin_grooming_slots(8)[0]['slot']
            finished = GroomingRequest.query.filter_by(status='Завершена').first()
            finished_id = finished.id
        self._book_grooming(user_client, target)
        with app.app_context():
            req_id = GroomingRequest.query.order_by(GroomingRequest.id.desc()).first().id
        target_raw = target.strftime('%Y-%m-%d %H:%M')

        anon_response = anonymous.get(f'/admin/grooming/{req_id}/edit')
        self.assertEqual(anon_response.status_code, 302)
        self.assertIn('/login', anon_response.headers['Location'])
        r = admin.get(f'/admin/grooming/{finished_id}/edit', follow_redirects=True)
        self.assertIn('только у будущих заявок', r.get_data(as_text=True))
        self.assertEqual(admin.post(
            f'/admin/grooming/{req_id}/edit',
            data={'duration_hours': '3', 'slot': target_raw},
        ).status_code, 400)

        token = csrf_from(admin, '/admin/grooming')
        r = admin.post(f'/admin/grooming/{req_id}/edit', data={
            'csrf_token': token, 'duration_hours': '9', 'slot': target_raw,
        }, follow_redirects=True)
        self.assertIn('от 2 до 8 часов', r.get_data(as_text=True))

        late_slot = datetime.combine(target.date(), time(hour=14))
        r = admin.post(f'/admin/grooming/{req_id}/edit', data={
            'csrf_token': token, 'duration_hours': '8',
            'slot': late_slot.strftime('%Y-%m-%d %H:%M'),
        }, follow_redirects=True)
        self.assertIn('не позже 20:00', r.get_data(as_text=True))
        with app.app_context():
            req = db.session.get(GroomingRequest, req_id)
            self.assertEqual(req.slot, target)
            self.assertEqual(req.duration_hours, 2)

        # Можно и неувеличенную, нечётную длительность.
        r = admin.post(f'/admin/grooming/{req_id}/edit', data={
            'csrf_token': token, 'duration_hours': '3', 'slot': target_raw,
        }, follow_redirects=True)
        self.assertIn('Время и длительность обновлены', r.get_data(as_text=True))
        with app.app_context():
            self.assertEqual(db.session.get(GroomingRequest, req_id).duration_hours, 3)

    def test_product_review_with_photo_and_admin_moderation(self):
        client = app.test_client()
        login(client, 'user@dogcake.ru', 'user123')
        with app.app_context():
            order = Order(
                user_id=2, status='Доставлен', total=500,
                address='г. Ижевск, ул. Тестовая, 1', phone='+7 900 000-00-00',
            )
            db.session.add(order)
            db.session.flush()
            db.session.add(OrderItem(order_id=order.id, product_id=1, qty=1, price=500))
            db.session.commit()

        page = client.get('/product/1').get_data(as_text=True)
        self.assertIn('enctype="multipart/form-data"', page)
        self.assertIn('name="photo"', page)
        self.assertIn('Фото к отзыву', page)

        with open(os.path.join(app.root_path, 'static', 'img', 'cookie.jpg'), 'rb') as fh:
            photo_bytes = fh.read()
        token = csrf_from(client, '/product/1')
        r = client.post('/product/1/review', data={
            'csrf_token': token, 'rating': '5',
            'text': 'Очень вкусный торт, пёс в восторге!',
            'photo': (io.BytesIO(photo_bytes), 'review.jpg'),
        }, content_type='multipart/form-data', follow_redirects=True)
        self.assertEqual(r.status_code, 200)
        self.assertIn('Фото опубликовано', r.get_data(as_text=True))

        with app.app_context():
            review = ProductReview.query.filter_by(user_id=2, product_id=1).first()
            self.assertIsNotNone(review)
            self.assertTrue(review.image_url.startswith('uploads/reviews/'))
            review_id = review.id
            filename = os.path.basename(review.image_url)
            photo_path = os.path.join(app.config['REVIEW_UPLOAD_FOLDER'], filename)
            self.assertTrue(os.path.isfile(photo_path))

        photo_url = f'/static/uploads/reviews/{filename}'
        page = client.get('/product/1').get_data(as_text=True)
        self.assertIn('class="review-photo"', page)
        self.assertIn(f'src="{photo_url}"', page)
        photo_response = client.get(photo_url)
        self.assertEqual(photo_response.status_code, 200)
        photo_response.close()

        admin = app.test_client()
        login(admin, 'admin@dogcake.ru', 'admin123')
        admin_html = admin.get('/admin/reviews').get_data(as_text=True)
        self.assertIn(photo_url, admin_html)
        self.assertIn('admin-review-photo', admin_html)

        token = csrf_from(admin, '/admin/reviews')
        r = admin.post(f'/admin/reviews/product/{review_id}/toggle', data={'csrf_token': token}, follow_redirects=True)
        self.assertIn('Статус отзыва изменён', r.get_data(as_text=True))
        self.assertNotIn(photo_url, client.get('/product/1').get_data(as_text=True))

        token = csrf_from(admin, '/admin/reviews')
        admin.post(f'/admin/reviews/product/{review_id}/toggle', data={'csrf_token': token}, follow_redirects=True)
        self.assertIn(photo_url, client.get('/product/1').get_data(as_text=True))

        token = csrf_from(admin, '/admin/reviews')
        r = admin.post(f'/admin/reviews/product/{review_id}/delete', data={'csrf_token': token}, follow_redirects=True)
        self.assertIn('Отзыв удалён', r.get_data(as_text=True))
        with app.app_context():
            self.assertIsNone(db.session.get(ProductReview, review_id))
        self.assertFalse(os.path.isfile(photo_path))

    def test_product_review_rejects_invalid_photo(self):
        client = app.test_client()
        login(client, 'user@dogcake.ru', 'user123')
        with app.app_context():
            order = Order(
                user_id=2, status='Доставлен', total=500,
                address='г. Ижевск, ул. Тестовая, 1', phone='+7 900 000-00-00',
            )
            db.session.add(order)
            db.session.flush()
            db.session.add(OrderItem(order_id=order.id, product_id=1, qty=1, price=500))
            db.session.commit()
            before_files = set(os.listdir(app.config['REVIEW_UPLOAD_FOLDER']))

        token = csrf_from(client, '/product/1')
        r = client.post('/product/1/review', data={
            'csrf_token': token, 'rating': '5', 'text': 'Попытка с плохим файлом',
            'photo': (io.BytesIO(b'not an image'), 'evil.jpg'),
        }, content_type='multipart/form-data', follow_redirects=True)
        self.assertIn('только фото в формате', r.get_data(as_text=True))
        with app.app_context():
            self.assertIsNone(ProductReview.query.filter_by(user_id=2, product_id=1).first())
            after_files = set(os.listdir(app.config['REVIEW_UPLOAD_FOLDER']))
        self.assertEqual(before_files, after_files)

    def test_custom_cake_order_and_admin_approval(self):
        client = app.test_client()
        login(client, 'user@dogcake.ru', 'user123')
        page = client.get('/custom-cake').get_data(as_text=True)
        self.assertIn('500 ₽ за кг', page)
        token = csrf_from(client, '/custom-cake')
        tomorrow = (date.today() + timedelta(days=2)).isoformat()
        r = client.post('/custom-cake', data={
            'csrf_token': token, 'pet_name': 'Бублик', 'shape': 'Сердце',
            'filling': 'Печень и лёгкое курицы', 'weight_grams': '800',
            'preferred_date': tomorrow, 'phone': '+7 900 000-00-00',
            'inscription': 'С днём рождения, Бублик', 'decoration': 'Лапки и сердечки',
        }, follow_redirects=True)
        self.assertEqual(r.status_code, 200)
        self.assertIn('Заявка на торт отправлена', r.get_data(as_text=True))
        with app.app_context():
            req = CustomCakeRequest.query.order_by(CustomCakeRequest.id.desc()).first()
            self.assertIsNotNone(req)
            self.assertEqual(req.status, 'Ожидает')
            self.assertEqual(req.estimated_price, Decimal('400.00'))
            req_id = req.id
        # Слишком маленький вес.
        token = csrf_from(client, '/custom-cake')
        r = client.post('/custom-cake', data={
            'csrf_token': token, 'pet_name': 'Бублик', 'shape': 'Сердце',
            'filling': 'Печень и лёгкое курицы', 'weight_grams': '100',
            'preferred_date': tomorrow, 'phone': '+7 900 000-00-00',
        }, follow_redirects=True)
        self.assertIn('Укажите вес', r.get_data(as_text=True))

        admin = app.test_client()
        login(admin, 'admin@dogcake.ru', 'admin123')
        token = csrf_from(admin, '/admin/custom-cakes')
        r = admin.post(f'/admin/custom-cakes/{req_id}/approve', data={'csrf_token': token, 'admin_comment': 'Подтверждаем'}, follow_redirects=True)
        self.assertEqual(r.status_code, 200)
        with app.app_context():
            req = db.session.get(CustomCakeRequest, req_id)
            self.assertEqual(req.status, 'Подтверждена')
            self.assertEqual(Notification.query.filter_by(user_id=2, title='Торт на заказ подтверждён').count(), 1)

    def test_admin_access_and_product_management(self):
        anon = app.test_client()
        r = anon.get('/admin')
        self.assertEqual(r.status_code, 302)
        self.assertIn('/login', r.headers['Location'])

        user_client = app.test_client()
        login(user_client, 'user@dogcake.ru', 'user123')
        self.assertEqual(user_client.get('/admin').status_code, 403)

        admin = app.test_client()
        login(admin, 'admin@dogcake.ru', 'admin123')
        self.assertEqual(admin.get('/admin').status_code, 200)
        self.assertEqual(admin.get('/admin/products').status_code, 200)

        token = csrf_from(admin, '/admin/products/new')
        r = admin.post('/admin/products/new', data={
            'csrf_token': token, 'name': 'Новое лакомство', 'category_id': '3',
            'price': '120', 'discount': '0', 'stock': '7', 'unit': 'за шт',
            'weight_info': '80 г', 'brand': 'Dog Cake', 'description': 'Тестовое описание',
            'composition': 'куриная печень', 'is_featured': 'on', 'is_active': 'on',
        }, follow_redirects=True)
        self.assertEqual(r.status_code, 200)
        self.assertIn('Товар добавлен', r.get_data(as_text=True))
        with app.app_context():
            new_product = Product.query.filter_by(name='Новое лакомство').first()
            self.assertIsNotNone(new_product)
            new_id = new_product.id
            self.assertEqual(new_product.price, Decimal('120.00'))
            self.assertTrue(new_product.is_active)

        token = csrf_from(admin, f'/admin/products/{new_id}/edit')
        r = admin.post(f'/admin/products/{new_id}/edit', data={
            'csrf_token': token, 'name': 'Новое лакомство 2', 'category_id': '3',
            'price': '130', 'discount': '5', 'stock': '6', 'unit': 'за шт',
            'weight_info': '80 г', 'brand': 'Dog Cake', 'description': 'Тестовое описание 2',
            'composition': 'куриная печень', 'is_active': 'on',
        }, follow_redirects=True)
        self.assertEqual(r.status_code, 200)
        self.assertIn('Товар обновлён', r.get_data(as_text=True))
        with app.app_context():
            new_product = db.session.get(Product, new_id)
            self.assertEqual(new_product.name, 'Новое лакомство 2')
            self.assertEqual(new_product.discount, 5)
            self.assertFalse(new_product.is_featured)

        # Невалидная цена.
        token = csrf_from(admin, '/admin/products/new')
        r = admin.post('/admin/products/new', data={
            'csrf_token': token, 'name': 'Плохой товар', 'category_id': '1', 'price': '-5',
        }, follow_redirects=True)
        self.assertEqual(r.status_code, 200)
        self.assertIn('Укажите корректную цену', r.get_data(as_text=True))

        # Товар из заказа удалить нельзя, а новый — можно.
        token = csrf_from(admin, '/admin/products')
        r = admin.post('/admin/products/3/delete', data={'csrf_token': token}, follow_redirects=True)
        self.assertIn('уже есть в заказах', r.get_data(as_text=True))
        token = csrf_from(admin, '/admin/products')
        r = admin.post(f'/admin/products/{new_id}/delete', data={'csrf_token': token}, follow_redirects=True)
        self.assertIn('Товар удалён', r.get_data(as_text=True))
        with app.app_context():
            self.assertIsNone(db.session.get(Product, new_id))

    def test_admin_promo_faq_gallery_and_partner(self):
        admin = app.test_client()
        login(admin, 'admin@dogcake.ru', 'admin123')
        page = admin.get('/admin').get_data(as_text=True)
        self.assertIn('Выручка', page)
        self.assertIn('Топ товаров', page)
        self.assertIn('Выручка за 7 дней', page)

        token = csrf_from(admin, '/admin/promos')
        r = admin.post('/admin/promos/new', data={'csrf_token': token, 'code': 'TEST20', 'discount_percent': '20'}, follow_redirects=True)
        self.assertIn('Промокод создан', r.get_data(as_text=True))
        with app.app_context():
            self.assertIsNotNone(PromoCode.query.filter_by(code='TEST20').first())
        token = csrf_from(admin, '/admin/promos')
        r = admin.post('/admin/promos/new', data={'csrf_token': token, 'code': 'TEST20', 'discount_percent': '20'}, follow_redirects=True)
        self.assertIn('уже существует', r.get_data(as_text=True))

        token = csrf_from(admin, '/admin/faq')
        r = admin.post('/admin/faq/new', data={'csrf_token': token, 'question': 'Тестовый вопрос?', 'answer': 'Тестовый ответ.', 'position': '99'}, follow_redirects=True)
        self.assertIn('Вопрос добавлен', r.get_data(as_text=True))

        png = (b'\x89PNG\r\n\x1a\n' + b'0' * 32)
        token = csrf_from(admin, '/admin/gallery')
        r = admin.post('/admin/gallery/new', data={
            'csrf_token': token, 'title': 'Тестовая работа', 'description': 'Описание',
            'image': (io.BytesIO(png), 'test.png'),
        }, content_type='multipart/form-data', follow_redirects=True)
        self.assertIn('Работа добавлена в галерею', r.get_data(as_text=True))
        with app.app_context():
            item = GalleryItem.query.filter_by(title='Тестовая работа').first()
            self.assertIsNotNone(item)
            # Подчистим загруженный тестовый файл.
            test_file = os.path.join(app.config['GALLERY_UPLOAD_FOLDER'], os.path.basename(item.image_url))
            try:
                os.remove(test_file)
            except FileNotFoundError:
                pass

        token = csrf_from(admin, '/admin/gallery')
        r = admin.post('/admin/gallery/new', data={
            'csrf_token': token, 'title': 'Не картинка', 'description': '',
            'image': (io.BytesIO(b'not an image'), 'evil.jpg'),
        }, content_type='multipart/form-data', follow_redirects=True)
        self.assertIn('Добавьте изображение', r.get_data(as_text=True))

        token = csrf_from(admin, '/admin/partners')
        r = admin.post('/admin/partners/new', data={
            'csrf_token': token, 'title': 'Тестовый партнёр', 'description': 'Описание',
            'phone': '+7 900 000-00-02', 'address': 'Ижевск', 'link': 'https://example.com',
        }, follow_redirects=True)
        self.assertIn('Партнёр добавлен', r.get_data(as_text=True))

    def test_pet_add_and_invalid_image_rejected(self):
        client = app.test_client()
        login(client, 'user@dogcake.ru', 'user123')
        token = csrf_from(client, '/profile')
        r = client.post('/pets/add', data={
            'csrf_token': token, 'name': 'Рыжик', 'species': 'Кошка',
            'breed': 'Британская короткошёрстная', 'age_months': '8',
            'weight_kg': '4.2', 'phone': '+7 900 000-00-00',
        }, follow_redirects=True)
        self.assertIn('Питомец добавлен', r.get_data(as_text=True))
        with app.app_context():
            self.assertIsNotNone(Pet.query.filter_by(name='Рыжик').first())

        token = csrf_from(client, '/profile')
        r = client.post('/pets/add', data={
            'csrf_token': token, 'name': 'Вредный файл', 'species': 'Кошка',
            'phone': '+7 900 000-00-00',
            'photo': (io.BytesIO(b'not-image'), 'evil.php'),
        }, content_type='multipart/form-data', follow_redirects=True)
        self.assertIn('Не удалось загрузить фото', r.get_data(as_text=True))
        with app.app_context():
            self.assertIsNone(Pet.query.filter_by(name='Вредный файл').first())

    def test_error_pages(self):
        client = app.test_client()
        self.assertEqual(client.get('/no-such-page').status_code, 404)
        html = client.get('/no-such-page').get_data(as_text=True)
        self.assertIn('Страница не найдена', html)

    def test_init_db_without_reset_keeps_registered_accounts(self):
        with app.app_context():
            db.session.add(User(
                email='keep-me@example.com', phone='+7 900 777-88-99',
                password_hash='kept-hash', full_name='Постоянный Клиент',
            ))
            db.session.commit()
            seeded = init_database(reset=False)
            self.assertFalse(seeded)
            self.assertIsNotNone(User.query.filter_by(email='keep-me@example.com').first())

    def test_password_fields_have_visibility_toggle(self):
        client = app.test_client()
        login_html = client.get('/login').get_data(as_text=True)
        self.assertIn('password-toggle', login_html)
        self.assertIn('data-password-toggle="login-password"', login_html)
        register_html = client.get('/register').get_data(as_text=True)
        self.assertIn('password-toggle', register_html)
        self.assertIn('data-password-toggle="reg-password"', register_html)


if __name__ == '__main__':
    unittest.main(verbosity=2)
