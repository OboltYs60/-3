import hmac
import os
import re
import secrets
import uuid
from datetime import date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation
from functools import wraps

from flask import Flask, abort, flash, redirect, render_template, request, session, url_for
from sqlalchemy import func, inspect, or_, text
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.security import check_password_hash, generate_password_hash

from models import (
    db, User, Pet, Category, Product, ProductImage,
    Order, OrderItem, GroomingRequest, Review, ProductReview,
    CustomCakeRequest, Notification, PartnerAd, PromoCode,
    GalleryItem, FaqItem
)


BASE_DIR = os.path.abspath(os.path.dirname(__file__))
INSTANCE_DIR = os.path.join(BASE_DIR, 'instance')
os.makedirs(INSTANCE_DIR, exist_ok=True)


def _load_secret_key():
    key = os.environ.get('SECRET_KEY')
    if key:
        return key
    path = os.path.join(INSTANCE_DIR, 'secret.key')
    if os.path.exists(path):
        with open(path, 'r', encoding='utf-8') as fh:
            saved = fh.read().strip()
        if saved:
            return saved
    generated = secrets.token_hex(32)
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write(generated)
    return generated


app = Flask(__name__, instance_path=INSTANCE_DIR)
app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get(
    'DATABASE_URL',
    'sqlite:///' + os.path.join(INSTANCE_DIR, 'zooshop.db').replace('\\', '/')
)
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['SECRET_KEY'] = _load_secret_key()
app.config['MAX_CONTENT_LENGTH'] = 8 * 1024 * 1024
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
app.config['UPLOAD_FOLDER'] = os.path.join(BASE_DIR, 'static', 'uploads')
app.config['REVIEW_UPLOAD_FOLDER'] = os.path.join(BASE_DIR, 'static', 'uploads', 'reviews')
app.config['PRODUCT_UPLOAD_FOLDER'] = os.path.join(BASE_DIR, 'static', 'img')
app.config['PARTNER_UPLOAD_FOLDER'] = os.path.join(BASE_DIR, 'static', 'partners')
app.config['GALLERY_UPLOAD_FOLDER'] = os.path.join(BASE_DIR, 'static', 'gallery')

for _folder in (
    app.config['UPLOAD_FOLDER'], app.config['PRODUCT_UPLOAD_FOLDER'],
    app.config['PARTNER_UPLOAD_FOLDER'], app.config['GALLERY_UPLOAD_FOLDER'],
    app.config['REVIEW_UPLOAD_FOLDER'],
):
    os.makedirs(_folder, exist_ok=True)

db.init_app(app)

ORDER_STATUSES = ['Новый', 'В работе', 'Доставлен', 'Отменён']
GROOMING_STATUSES = ['Ожидает', 'Подтверждена', 'Отклонена', 'Завершена']
GROOMING_SERVICES = ['Купание и сушка', 'Стрижка', 'Стрижка когтей', 'Комплексный уход']
GROOMING_HOURS = (10, 12, 14, 16, 18)
GROOMING_DEFAULT_HOURS = 2
GROOMING_MIN_HOURS = 2
GROOMING_MAX_HOURS = 8
GROOMING_DAY_START = 10
GROOMING_DAY_END = 20
GROOMING_ACTIVE_STATUSES = ('Ожидает', 'Подтверждена')
CAKE_FILLINGS = ['Печень и лёгкое говядины', 'Печень и лёгкое курицы']
CAKE_SHAPES = ['Круглый', 'Сердце']
SPECIES_OPTIONS = ['Собака', 'Кошка', 'Другое']
PROMO_CATEGORIES = ('cakes', 'muffins', 'cookies')
WEEKDAYS = ['Понедельник', 'Вторник', 'Среда', 'Четверг', 'Пятница', 'Суббота', 'Воскресенье']

BREEDS = sorted(set([
    'Корги', 'Вельш-корги пемброк', 'Вельш-корги кардиган', 'Лабрадор-ретривер',
    'Золотистый ретривер', 'Немецкая овчарка', 'Сибирский хаски', 'Аляскинский маламут',
    'Мопс', 'Французский бульдог', 'Английский бульдог', 'Американский бульдог',
    'Йоркширский терьер', 'Мальтийский терьер', 'Пудель', 'Такса', 'Чихуахуа', 'Бигль',
    'Померанский шпиц', 'Японский шпиц', 'Немецкий шпиц', 'Доберман', 'Ротвейлер',
    'Ризеншнауцер', 'Цвергшнауцер', 'Миттельшнауцер', 'Боксёр', 'Бордер-колли',
    'Австралийская овчарка', 'Джек-рассел-терьер', 'Парсон-рассел-терьер',
    'Вест-хайленд-уайт-терьер', 'Скотч-терьер', 'Керн-терьер', 'Алабай',
    'Среднеазиатская овчарка', 'Кавказская овчарка', 'Кане-корсо', 'Аргентинский дог',
    'Сенбернар', 'Ньюфаундленд', 'Леонбергер', 'Лабрадудль', 'Английский кокер-спаниель',
    'Американский кокер-спаниель', 'Английский спрингер-спаниель', 'Веймаранер',
    'Венгерская выжла', 'Курцхаар', 'Дратхаар', 'Ирландский сеттер', 'Английский сеттер',
    'Шотландский сеттер', 'Бладхаунд', 'Бассет-хаунд', 'Болонка', 'Ши-тцу', 'Пекинес',
    'Папильон', 'Китайская хохлатая', 'Русский той', 'Брюссельский гриффон',
    'Акита-ину', 'Американская акита', 'Сиба-ину', 'Чау-чау', 'Самоедская собака',
    'Грейхаунд', 'Уиппет', 'Ирландский волкодав', 'Русская псовая борзая', 'Далматин',
    'Бультерьер', 'Миниатюрный бультерьер', 'Стаффордширский бультерьер',
    'Американский стаффордширский терьер', 'Ка-де-бо', 'Фила бразилейру',
    'Британская короткошёрстная', 'Британская длинношёрстная', 'Шотландская вислоухая',
    'Шотландская прямоухая', 'Мейн-кун', 'Сфинкс', 'Бенгальская', 'Абиссинская',
    'Персидская', 'Сибирская', 'Невская маскарадная', 'Курильский бобтейл', 'Манчкин',
    'Мэнкс', 'Рэгдолл', 'Бирманская', 'Сиамская', 'Тайская', 'Балийская', 'Ориентальная',
    'Американская короткошёрстная', 'Египетская мау', 'Сомалийская', 'Турецкая ангора',
    'Турецкий ван', 'Норвежская лесная', 'Бурманская', 'Гавана', 'Корниш-рекс',
    'Девон-рекс', 'Селкирк-рекс', 'Лаперм', 'Бомбейская'
]))

PHONE_RE = re.compile(r'^[0-9+()\-\s]{10,30}$')
EMAIL_RE = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]{2,}$')
CODE_RE = re.compile(r'^[A-Z0-9_-]{3,30}$')
_schema_ready = False


def ensure_schema():
    """Лёгкая миграция существующей базы под новые поля."""
    inspector = inspect(db.engine)
    tables = set(inspector.get_table_names())
    statements = []
    if 'grooming_requests' in tables:
        grooming_columns = {
            column['name'] for column in inspector.get_columns('grooming_requests')
        }
        if 'duration_hours' not in grooming_columns:
            statements.append(
                'ALTER TABLE grooming_requests ADD COLUMN duration_hours INTEGER NOT NULL DEFAULT 2'
            )
    if 'product_reviews' in tables:
        review_columns = {
            column['name'] for column in inspector.get_columns('product_reviews')
        }
        if 'image_url' not in review_columns:
            statements.append('ALTER TABLE product_reviews ADD COLUMN image_url VARCHAR(300)')
    for statement in statements:
        db.session.execute(text(statement))
    if statements:
        db.session.commit()


def get_csrf_token():
    token = session.get('_csrf_token')
    if not token:
        token = secrets.token_urlsafe(32)
        session['_csrf_token'] = token
    return token


@app.context_processor
def inject_globals():
    user = get_current_user()
    unread = 0
    admin_pending = {'grooming': 0, 'custom_cakes': 0, 'new_orders': 0}
    if user:
        unread = Notification.query.filter_by(user_id=user.id, is_read=False).count()
    if user and user.role == 'admin':
        admin_pending['grooming'] = GroomingRequest.query.filter_by(status='Ожидает').count()
        admin_pending['custom_cakes'] = CustomCakeRequest.query.filter_by(status='Ожидает').count()
        admin_pending['new_orders'] = Order.query.filter_by(status='Новый').count()
    return {
        'csrf_token': get_csrf_token,
        'cart_count': cart_count(),
        'current_user': user,
        'unread_notifications': unread,
        'admin_pending': admin_pending,
        'partners': PartnerAd.query.filter_by(is_active=True).all(),
        'breeds': BREEDS,
        'weekdays': WEEKDAYS,
        'year': datetime.now().year,
    }


@app.before_request
def csrf_protect():
    if request.method in ('POST', 'PUT', 'PATCH', 'DELETE'):
        expected = session.get('_csrf_token')
        sent = request.form.get('csrf_token') or request.headers.get('X-CSRF-Token')
        if not expected or not sent or not hmac.compare_digest(str(expected), str(sent)):
            abort(400)


@app.before_request
def schema_guard():
    global _schema_ready
    if not _schema_ready:
        ensure_schema()
        _schema_ready = True


@app.template_filter('money')
def money_filter(value):
    try:
        number = float(value or 0)
    except (TypeError, ValueError):
        return value
    if abs(number - round(number)) < 0.005:
        return str(int(round(number)))
    return f'{number:.2f}'.replace('.', ',')


@app.template_filter('hours')
def hours_filter(value):
    try:
        number = int(value)
    except (TypeError, ValueError):
        number = GROOMING_DEFAULT_HOURS
    if number % 10 == 1 and number % 100 != 11:
        word = 'час'
    elif number % 10 in (2, 3, 4) and number % 100 not in (12, 13, 14):
        word = 'часа'
    else:
        word = 'часов'
    return f'{number} {word}'


@app.template_filter('image_src')
def image_src_filter(value):
    if not value:
        return ''
    if str(value).startswith(('http://', 'https://')):
        return value
    return url_for('static', filename=value)


def get_current_user():
    uid = session.get('user_id')
    if not uid:
        return None
    user = db.session.get(User, uid)
    if not user:
        session.pop('user_id', None)
        session.pop('user_name', None)
        session.modified = True
    return user


def get_or_404(model, ident):
    obj = db.session.get(model, ident)
    if obj is None:
        abort(404)
    return obj


def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not get_current_user():
            flash('Пожалуйста, войдите в систему.', 'warning')
            return redirect(url_for('login'))
        return view(*args, **kwargs)
    return wrapper


def admin_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        user = get_current_user()
        if not user:
            flash('Требуется вход администратора.', 'warning')
            return redirect(url_for('login'))
        if user.role != 'admin':
            abort(403)
        return view(*args, **kwargs)
    return wrapper


def get_cart():
    raw = session.get('cart', {})
    if not isinstance(raw, dict):
        return {}
    result = {}
    for key, value in raw.items():
        try:
            product_id = int(key)
            qty = int(value)
        except (TypeError, ValueError):
            continue
        if product_id > 0 and 0 < qty <= 999:
            result[str(product_id)] = qty
    return result


def set_cart(cart):
    session['cart'] = cart
    session.modified = True


def cart_count():
    return sum(get_cart().values())


def safe_redirect(default_endpoint):
    target = request.form.get('next', '')
    if (
        target.startswith('/') and not target.startswith('//')
        and '\\' not in target and '\r' not in target and '\n' not in target
    ):
        return redirect(target)
    return redirect(url_for(default_endpoint))


def _detect_image_type(stream):
    head = stream.read(16)
    stream.seek(0)
    if head.startswith(b'\xff\xd8\xff'):
        return 'jpg'
    if head.startswith(b'\x89PNG\r\n\x1a\n'):
        return 'png'
    if head[:6] in (b'GIF87a', b'GIF89a'):
        return 'gif'
    if head[:4] == b'RIFF' and head[8:12] == b'WEBP':
        return 'webp'
    return None


def save_image(file, folder):
    if not file or not file.filename:
        return None
    ext = _detect_image_type(file.stream)
    if not ext:
        return None
    name = f'{uuid.uuid4().hex}.{ext}'
    file.save(os.path.join(folder, name))
    return name


def delete_review_image(image_url):
    """Удаляет загруженное фото отзыва; внешние/демо-картинки не трогает."""
    prefix = 'uploads/reviews/'
    if not image_url or not str(image_url).startswith(prefix):
        return
    path = os.path.join(app.config['REVIEW_UPLOAD_FOLDER'], os.path.basename(str(image_url)))
    try:
        if os.path.isfile(path):
            os.remove(path)
    except OSError:
        pass


def valid_phone(value):
    if not value or not PHONE_RE.fullmatch(value):
        return False
    return sum(1 for ch in value if ch.isdigit()) >= 10


def validate_text(value, max_len, label, errors, required=False, min_len=0):
    value = (value or '').strip()
    if required and len(value) < max(1, min_len):
        errors.append(f'Поле «{label}» обязательно для заполнения.')
        return value
    if len(value) > max_len:
        errors.append(f'Поле «{label}» слишком длинное.')
    if value and len(value) < min_len:
        errors.append(f'Поле «{label}» слишком короткое.')
    return value


def parse_int(value, default=None):
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default


def parse_decimal(value):
    try:
        number = Decimal(str(value).strip().replace(',', '.'))
    except (InvalidOperation, ValueError):
        return None
    if not number.is_finite():
        return None
    return number


def notify(user_id, title, text=None, link=None):
    db.session.add(Notification(user_id=user_id, title=title, text=text, link=link))


def has_purchased(user, product):
    if not user:
        return False
    row = (
        db.session.query(OrderItem.id)
        .join(Order, Order.id == OrderItem.order_id)
        .filter(Order.user_id == user.id, OrderItem.product_id == product.id, Order.status != 'Отменён')
        .first()
    )
    return row is not None


def cart_details(user):
    cart = get_cart()
    promo_code = session.get('promo_code')
    promo_percent = int(session.get('promo_percent', 0) or 0)
    promo_obj = None
    if promo_code:
        promo_obj = PromoCode.query.filter_by(code=promo_code, is_active=True, is_used=False).first()
        has_orders = user is not None and Order.query.filter_by(user_id=user.id).count() > 0
        if not promo_obj or user is None or has_orders:
            promo_obj = None
            promo_code = None
            promo_percent = 0
            session.pop('promo_code', None)
            session.pop('promo_percent', None)
            session.modified = True

    items = []
    subtotal = 0.0
    discount_total = 0.0
    qty_total = 0
    for pid, qty in cart.items():
        product = db.session.get(Product, int(pid))
        if not product or not product.is_active:
            continue
        line = product.final_price * qty
        subtotal += line
        paid_line = line
        if (
            promo_obj and product.category
            and product.category.slug in PROMO_CATEGORIES
        ):
            discount = round(line * promo_percent / 100, 2)
            discount_total += discount
            paid_line = line - discount
        qty_total += qty
        items.append({
            'product': product,
            'qty': qty,
            'line_total': round(paid_line, 2),
        })
    total = round(subtotal - discount_total, 2)
    return {
        'items': items,
        'subtotal': round(subtotal, 2),
        'discount_total': round(discount_total, 2),
        'total': total,
        'promo_code': promo_code,
        'promo_percent': promo_percent,
        'qty_total': qty_total,
    }


@app.route('/')
def index():
    q = request.args.get('q', '').strip()[:100]
    cat = request.args.get('cat', '').strip()
    sort = request.args.get('sort', '').strip()

    query = Product.query.filter(Product.is_active.is_(True))
    if q:
        pattern = f'%{q}%'
        query = query.filter(or_(
            Product.name.ilike(pattern),
            Product.description.ilike(pattern),
            Product.composition.ilike(pattern),
            Product.brand.ilike(pattern),
        ))
    if cat:
        query = query.join(Category).filter(Category.slug == cat)
    if sort == 'price_asc':
        query = query.order_by(Product.price.asc())
    elif sort == 'price_desc':
        query = query.order_by(Product.price.desc())
    else:
        query = query.order_by(Product.is_featured.desc(), Product.id.asc())

    products = query.all()
    categories = Category.query.order_by(Category.id).all()
    gallery = GalleryItem.query.filter_by(is_active=True).order_by(GalleryItem.id).all()
    faqs = FaqItem.query.filter_by(is_active=True).order_by(FaqItem.position, FaqItem.id).all()
    return render_template(
        'index.html', products=products, categories=categories,
        q=q, active_cat=cat, sort=sort, gallery=gallery, faqs=faqs,
    )


@app.route('/about')
def about():
    return render_template('about.html')


@app.route('/product/<int:id>')
def product_detail(id):
    product = get_or_404(Product, id)
    user = get_current_user()
    if not product.is_active and (not user or user.role != 'admin'):
        abort(404)

    view_key = f'viewed_{product.id}'
    if view_key not in session:
        product.views = (product.views or 0) + 1
        db.session.commit()
        session[view_key] = True

    related = Product.query.filter(
        Product.category_id == product.category_id,
        Product.id != product.id,
        Product.is_active.is_(True),
    ).limit(3).all()
    product_reviews = (
        ProductReview.query.filter_by(product_id=product.id, is_hidden=False)
        .order_by(ProductReview.created_at.desc(), ProductReview.id.desc()).all()
    )
    user_review = None
    if user:
        user_review = ProductReview.query.filter_by(user_id=user.id, product_id=product.id).first()
    can_leave_review = bool(user and not user_review and has_purchased(user, product))
    return render_template(
        'product.html', product=product, related=related,
        product_reviews=product_reviews, user_review=user_review,
        can_leave_review=can_leave_review,
        already_purchased=has_purchased(user, product),
    )


@app.route('/product/<int:id>/review', methods=['POST'])
@login_required
def add_product_review(id):
    product = get_or_404(Product, id)
    user = get_current_user()
    rating = parse_int(request.form.get('rating'))
    text = (request.form.get('text') or '').strip()
    if rating is None or not 1 <= rating <= 5:
        flash('Поставьте оценку от 1 до 5.', 'danger')
        return redirect(url_for('product_detail', id=id) + '#reviews')
    if len(text) < 3:
        flash('Напишите несколько слов о товаре.', 'danger')
        return redirect(url_for('product_detail', id=id) + '#reviews')
    if len(text) > 1200:
        flash('Отзыв слишком длинный.', 'danger')
        return redirect(url_for('product_detail', id=id) + '#reviews')
    if not has_purchased(user, product):
        flash('Отзыв можно оставить только после покупки этого товара.', 'warning')
        return redirect(url_for('product_detail', id=id) + '#reviews')
    if ProductReview.query.filter_by(user_id=user.id, product_id=product.id).first():
        flash('Вы уже оставляли отзыв об этом товаре.', 'info')
        return redirect(url_for('product_detail', id=id) + '#reviews')
    image_url = None
    photo = request.files.get('photo')
    if photo and photo.filename:
        saved_name = save_image(photo, app.config['REVIEW_UPLOAD_FOLDER'])
        if not saved_name:
            flash('Можно загрузить только фото в формате JPG, PNG, GIF или WEBP.', 'danger')
            return redirect(url_for('product_detail', id=id) + '#reviews')
        image_url = f'uploads/reviews/{saved_name}'
    db.session.add(ProductReview(
        user_id=user.id, product_id=product.id, rating=rating, text=text,
        image_url=image_url,
    ))
    db.session.commit()
    flash('Спасибо за отзыв! Фото опубликовано.' if image_url else 'Спасибо за отзыв!', 'success')
    return redirect(url_for('product_detail', id=id) + '#reviews')


@app.route('/cart/add/<int:id>', methods=['POST'])
def add_to_cart(id):
    product = get_or_404(Product, id)
    if not product.is_active:
        abort(404)
    if not product.stock or product.stock <= 0:
        flash('Товар закончился.', 'danger')
        return redirect(url_for('cart'))
    cart = get_cart()
    key = str(id)
    current = cart.get(key, 0)
    if current >= product.stock:
        flash(f'На складе доступно только {product.stock} шт.', 'warning')
    else:
        cart[key] = current + 1
        set_cart(cart)
        flash(f'«{product.name}» добавлен в корзину.', 'success')
    return safe_redirect('cart')


@app.route('/cart/increase/<int:id>', methods=['POST'])
def cart_increase(id):
    product = get_or_404(Product, id)
    cart = get_cart()
    key = str(id)
    if key in cart:
        if product.stock is not None and cart[key] >= product.stock:
            flash(f'На складе доступно только {product.stock} шт.', 'warning')
        else:
            cart[key] += 1
            set_cart(cart)
    return redirect(url_for('cart'))


@app.route('/cart/decrease/<int:id>', methods=['POST'])
def cart_decrease(id):
    cart = get_cart()
    key = str(id)
    if key in cart:
        cart[key] -= 1
        if cart[key] <= 0:
            del cart[key]
        set_cart(cart)
    return redirect(url_for('cart'))


@app.route('/cart/remove/<int:id>', methods=['POST'])
def cart_remove(id):
    cart = get_cart()
    cart.pop(str(id), None)
    set_cart(cart)
    return redirect(url_for('cart'))


@app.route('/cart/apply-promo', methods=['POST'])
@login_required
def apply_promo():
    user = get_current_user()
    code = (request.form.get('promo_code') or '').strip().upper()
    if not code:
        flash('Введите промокод.', 'danger')
        return redirect(url_for('cart'))
    promo = PromoCode.query.filter_by(code=code, is_active=True, is_used=False).first()
    if not promo:
        flash('Промокод не найден или уже использован.', 'danger')
        return redirect(url_for('cart'))
    if Order.query.filter_by(user_id=user.id).count() > 0:
        flash('Промокод доступен только для первой покупки.', 'warning')
        return redirect(url_for('cart'))
    cart = get_cart()
    has_eligible = False
    for pid in cart:
        product = db.session.get(Product, int(pid))
        if product and product.category and product.category.slug in PROMO_CATEGORIES:
            has_eligible = True
            break
    if not has_eligible:
        flash('Промокод действует только на лакомства.', 'warning')
        return redirect(url_for('cart'))
    session['promo_code'] = promo.code
    session['promo_percent'] = promo.discount_percent
    session.modified = True
    flash(f'Промокод применён: −{promo.discount_percent}%.', 'success')
    return redirect(url_for('cart'))


@app.route('/cart/clear-promo', methods=['POST'])
def clear_promo():
    session.pop('promo_code', None)
    session.pop('promo_percent', None)
    session.modified = True
    return redirect(url_for('cart'))


@app.route('/cart')
def cart():
    details = cart_details(get_current_user())
    return render_template(
        'cart.html',
        items=details['items'], total=details['total'], subtotal=details['subtotal'],
        discount_total=details['discount_total'], promo_code=details['promo_code'],
        promo_percent=details['promo_percent'], qty_total=details['qty_total'],
        min_date=(date.today() + timedelta(days=1)).isoformat(),
        max_date=(date.today() + timedelta(days=60)).isoformat(),
    )


@app.route('/checkout', methods=['POST'])
@login_required
def checkout():
    user = get_current_user()
    details = cart_details(user)
    if not details['items']:
        flash('Корзина пуста.', 'info')
        return redirect(url_for('cart'))

    errors = []
    address = validate_text(request.form.get('address'), 300, 'Адрес доставки', errors, required=True, min_len=5)
    phone = (request.form.get('phone') or '').strip() or user.phone
    if not valid_phone(phone):
        errors.append('Укажите корректный телефон.')
    comment = validate_text(request.form.get('comment'), 1000, 'Комментарий', errors)

    date_raw = (request.form.get('preferred_date') or '').strip()
    preferred_date = None
    min_date = date.today() + timedelta(days=1)
    max_date = date.today() + timedelta(days=60)
    if date_raw:
        try:
            preferred_date = datetime.strptime(date_raw, '%Y-%m-%d').date()
        except ValueError:
            errors.append('Некорректная дата.')
        else:
            if preferred_date < min_date or preferred_date > max_date:
                errors.append('Выберите дату в пределах ближайших двух месяцев, начиная с завтрашнего дня.')
    if errors:
        for error in errors:
            flash(error, 'danger')
        return redirect(url_for('cart'))

    for item in details['items']:
        product = item['product']
        if product.stock is not None and product.stock < item['qty']:
            flash(f'Недостаточно товара «{product.name}» на складе.', 'danger')
            return redirect(url_for('cart'))

    promo_obj = None
    promo_code = details['promo_code']
    if promo_code:
        promo_obj = PromoCode.query.filter_by(code=promo_code, is_active=True, is_used=False).first()
        if Order.query.filter_by(user_id=user.id).count() > 0:
            promo_obj = None
            promo_code = None
            details = cart_details(user)

    order = Order(
        user_id=user.id,
        status='Новый',
        total=details['total'],
        address=address,
        phone=phone,
        comment=comment,
        preferred_date=preferred_date,
        promo_code=promo_code if details['discount_total'] > 0 else None,
        promo_discount=details['discount_total'],
    )
    db.session.add(order)
    db.session.flush()
    for item in details['items']:
        product = item['product']
        db.session.add(OrderItem(
            order_id=order.id,
            product_id=product.id,
            qty=item['qty'],
            price=product.final_price,
        ))
        if product.stock is not None:
            product.stock = max(0, product.stock - item['qty'])
    if promo_obj and details['discount_total'] > 0:
        promo_obj.is_used = True
        promo_obj.used_by_user_id = user.id
        promo_obj.used_at = datetime.now()
    notify(
        user.id, f'Заказ №{order.id} оформлен',
        'Мы приняли заказ. С вами свяжется кондитер для подтверждения деталей.',
        url_for('profile'),
    )
    db.session.commit()
    set_cart({})
    session.pop('promo_code', None)
    session.pop('promo_percent', None)
    flash(f'Заказ №{order.id} оформлен! Спасибо за покупку.', 'success')
    return redirect(url_for('profile') + '#orders')


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        errors = []
        full_name = validate_text(request.form.get('full_name'), 120, 'Имя', errors, required=True, min_len=2)
        email = (request.form.get('email') or '').strip().lower()
        phone = (request.form.get('phone') or '').strip()
        password = request.form.get('password') or ''
        if not EMAIL_RE.fullmatch(email) or len(email) > 120:
            errors.append('Укажите корректный email.')
        if not valid_phone(phone):
            errors.append('Укажите корректный телефон.')
        if len(password) < 6:
            errors.append('Пароль должен быть не менее 6 символов.')
        if len(password) > 128:
            errors.append('Пароль слишком длинный.')
        if email and User.query.filter_by(email=email).first():
            errors.append('Пользователь с таким email уже существует.')
        if errors:
            for error in errors:
                flash(error, 'danger')
            return render_template('register.html', form=request.form)
        user = User(
            email=email,
            phone=phone,
            password_hash=generate_password_hash(password),
            full_name=full_name,
        )
        try:
            db.session.add(user)
            db.session.flush()
            notify(user.id, 'Добро пожаловать в Dog Cake!', 'Ваш аккаунт создан. Выберите лакомство для питомца или запишитесь на груминг.', url_for('index'))
            db.session.commit()
        except SQLAlchemyError:
            db.session.rollback()
            flash('Не удалось сохранить аккаунт. Попробуйте ещё раз чуть позже.', 'danger')
            return render_template('register.html', form=request.form)
        flash('Регистрация прошла успешно! Теперь вы можете войти.', 'success')
        return redirect(url_for('login'))
    return render_template('register.html', form={})


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        login_value = (request.form.get('email') or '').strip()
        password = request.form.get('password') or ''
        user = None
        if login_value:
            user = User.query.filter(or_(User.email == login_value.lower(), User.phone == login_value)).first()
        if user and check_password_hash(user.password_hash, password):
            cart_backup = get_cart()
            session.clear()
            session['user_id'] = user.id
            session['user_name'] = user.full_name
            if cart_backup:
                session['cart'] = cart_backup
            flash('Вы успешно вошли!', 'success')
            return redirect(url_for('index'))
        flash('Неверный логин или пароль.', 'danger')
        return render_template('login.html', form=request.form)
    return render_template('login.html', form={})


@app.route('/logout', methods=['POST'])
def logout():
    session.clear()
    flash('Вы вышли из системы.', 'info')
    return redirect(url_for('index'))


@app.route('/profile')
@login_required
def profile():
    user = get_current_user()
    pets = Pet.query.filter_by(user_id=user.id).order_by(Pet.id).all()
    orders = Order.query.filter_by(user_id=user.id).order_by(Order.created_at.desc(), Order.id.desc()).all()
    grooming = GroomingRequest.query.filter_by(user_id=user.id).order_by(GroomingRequest.slot.desc()).all()
    custom_cakes = CustomCakeRequest.query.filter_by(user_id=user.id).order_by(CustomCakeRequest.created_at.desc()).all()
    return render_template(
        'profile.html', user=user, pets=pets, orders=orders,
        grooming=grooming, custom_cakes=custom_cakes,
    )


@app.route('/pets/add', methods=['POST'])
@login_required
def pet_add():
    user = get_current_user()
    errors = []
    name = validate_text(request.form.get('name'), 60, 'Кличка', errors, required=True, min_len=1)
    species = request.form.get('species', 'Собака')
    if species not in SPECIES_OPTIONS:
        species = 'Другое'
    breed = validate_text(request.form.get('breed'), 100, 'Порода', errors)
    age_raw = (request.form.get('age_months') or '').strip()
    weight_raw = (request.form.get('weight_kg') or '').strip()
    age = None
    if age_raw:
        age = parse_int(age_raw)
        if age is None or not 0 <= age <= 400:
            errors.append('Укажите корректный возраст.')
    weight = None
    if weight_raw:
        weight_dec = parse_decimal(weight_raw)
        if weight_dec is None or not Decimal('0') <= weight_dec <= Decimal('200'):
            errors.append('Укажите корректный вес.')
        else:
            weight = float(weight_dec)
    phone = (request.form.get('phone') or '').strip() or user.phone
    if not valid_phone(phone):
        errors.append('Укажите корректный телефон.')
    if errors:
        for error in errors:
            flash(error, 'danger')
        return redirect(url_for('profile') + '#pets')

    photo_url = None
    upload = request.files.get('photo')
    if upload and upload.filename:
        saved = save_image(upload, app.config['UPLOAD_FOLDER'])
        if not saved:
            flash('Не удалось загрузить фото: допустимы JPG, PNG, WEBP и GIF.', 'danger')
            return redirect(url_for('profile') + '#pets')
        photo_url = f'uploads/{saved}'
    pet = Pet(
        user_id=user.id, name=name, species=species, breed=breed,
        age_months=age, weight_kg=weight, phone=phone, photo_url=photo_url,
    )
    db.session.add(pet)
    db.session.commit()
    flash('Питомец добавлен в профиль.', 'success')
    return redirect(url_for('profile') + '#pets')


@app.route('/pets/<int:id>/delete', methods=['POST'])
@login_required
def pet_delete(id):
    user = get_current_user()
    pet = get_or_404(Pet, id)
    if pet.user_id != user.id:
        abort(403)
    db.session.delete(pet)
    db.session.commit()
    flash('Питомец удалён.', 'info')
    return redirect(url_for('profile') + '#pets')


def _grooming_time_range(start_dt, duration_hours):
    end_dt = start_dt + timedelta(hours=duration_hours)
    return f'{start_dt:%H:%M}–{end_dt:%H:%M}'


def _grooming_datetime_range(start_dt, duration_hours):
    end_dt = start_dt + timedelta(hours=duration_hours)
    return f'{start_dt:%d.%m.%Y, %H:%M}–{end_dt:%H:%M}'


def _active_grooming_requests():
    return GroomingRequest.query.filter(
        GroomingRequest.status.in_(GROOMING_ACTIVE_STATUSES)
    ).all()


def grooming_interval_conflicts(slot_dt, duration_hours, exclude_id=None, active_requests=None):
    """Проверяет пересечение интервалов с активными заявками."""
    end_dt = slot_dt + timedelta(hours=duration_hours)
    if active_requests is None:
        active_requests = _active_grooming_requests()
    return any(
        other.id != exclude_id and other.slot < end_dt and slot_dt < other.ends_at
        for other in active_requests
    )


def build_grooming_slots():
    now = datetime.now()
    days = []
    current = now.date()
    while len(days) < 5:
        if current.weekday() < 5:
            days.append(current)
        current += timedelta(days=1)
    active_requests = _active_grooming_requests()
    result = []
    for day in days:
        for hour in GROOMING_HOURS:
            slot_dt = datetime.combine(day, time(hour=hour))
            if slot_dt <= now:
                continue
            taken = grooming_interval_conflicts(
                slot_dt, GROOMING_DEFAULT_HOURS, active_requests=active_requests,
            )
            result.append({
                'date': day,
                'slot': slot_dt,
                'time': _grooming_time_range(slot_dt, GROOMING_DEFAULT_HOURS),
                'taken': taken,
            })
    return result


def slot_in_schedule(slot_dt, duration_hours=GROOMING_DEFAULT_HOURS):
    if duration_hours not in range(GROOMING_MIN_HOURS, GROOMING_MAX_HOURS + 1):
        return False
    now = datetime.now()
    if slot_dt <= now:
        return False
    if slot_dt > now + timedelta(days=31):
        return False
    if slot_dt.weekday() >= 5:
        return False
    if slot_dt.hour not in GROOMING_HOURS or slot_dt.minute != 0 or slot_dt.second != 0:
        return False
    end_dt = slot_dt + timedelta(hours=duration_hours)
    closing = datetime.combine(slot_dt.date(), time(hour=GROOMING_DAY_END))
    return end_dt <= closing


def build_admin_grooming_slots(duration_hours, exclude_id=None):
    """Свободные интервалы для переноса заявки в пределах следующих 31 дня."""
    active_requests = _active_grooming_requests()
    current = datetime.now().date()
    last_day = current + timedelta(days=30)
    result = []
    while current <= last_day:
        if current.weekday() < 5:
            for hour in GROOMING_HOURS:
                slot_dt = datetime.combine(current, time(hour=hour))
                if not slot_in_schedule(slot_dt, duration_hours):
                    continue
                if grooming_interval_conflicts(
                    slot_dt, duration_hours, exclude_id=exclude_id,
                    active_requests=active_requests,
                ):
                    continue
                result.append({
                    'date': current,
                    'slot': slot_dt,
                    'time': _grooming_time_range(slot_dt, duration_hours),
                })
        current += timedelta(days=1)
    return result


@app.route('/grooming', methods=['GET', 'POST'])
@login_required
def grooming():
    user = get_current_user()
    pets = Pet.query.filter_by(user_id=user.id).order_by(Pet.id).all()
    if request.method == 'POST':
        errors = []
        pet_id = parse_int(request.form.get('pet_id'))
        pet = db.session.get(Pet, pet_id) if pet_id else None
        if not pet or pet.user_id != user.id:
            errors.append('Выберите своего питомца.')
        service = request.form.get('service', '').strip()
        if service not in GROOMING_SERVICES:
            errors.append('Выберите услугу.')
        slot_raw = (request.form.get('slot') or '').strip()
        slot = None
        try:
            slot = datetime.strptime(slot_raw, '%Y-%m-%d %H:%M')
        except ValueError:
            errors.append('Выберите время.')
        if slot and not slot_in_schedule(slot):
            errors.append('Это время не входит в график работы грумера.')
        if slot and slot_in_schedule(slot):
            if grooming_interval_conflicts(slot, GROOMING_DEFAULT_HOURS):
                errors.append('Этот слот уже занят. Выберите другое время.')
        breed = validate_text(request.form.get('breed'), 100, 'Порода', errors)
        age_raw = (request.form.get('age_months') or '').strip()
        age = None
        if age_raw:
            age = parse_int(age_raw)
            if age is None or not 0 <= age <= 400:
                errors.append('Укажите корректный возраст.')
        phone = (request.form.get('phone') or '').strip() or user.phone
        if not valid_phone(phone):
            errors.append('Укажите корректный телефон.')
        comment = validate_text(request.form.get('comment'), 1000, 'Комментарий', errors)
        if errors:
            for error in errors:
                flash(error, 'danger')
            return redirect(url_for('grooming'))
        req = GroomingRequest(
            user_id=user.id, pet_id=pet.id, pet_name=pet.name, species=pet.species,
            breed=breed or pet.breed, age_months=age if age is not None else pet.age_months,
            service=service, slot=slot, duration_hours=GROOMING_DEFAULT_HOURS,
            phone=phone, comment=comment, status='Ожидает',
        )
        db.session.add(req)
        db.session.flush()
        notify(
            user.id, 'Заявка на груминг принята',
            f'{service}, {slot.strftime("%d.%m.%Y %H:%M")}. Продолжительность — 2 часа. Ожидайте подтверждения.',
            url_for('profile') + '#grooming',
        )
        db.session.commit()
        flash('Заявка на груминг отправлена. Ожидайте подтверждения.', 'success')
        return redirect(url_for('profile') + '#grooming')

    slots = build_grooming_slots()
    reviews = Review.query.filter_by(is_hidden=False).order_by(Review.created_at.desc()).limit(6).all()
    avg = db.session.query(func.avg(Review.rating)).filter(Review.is_hidden == False).scalar()
    avg_rating = round(float(avg), 1) if avg else None
    review_count = Review.query.filter_by(is_hidden=False).count()
    return render_template(
        'grooming.html', pets=pets, slots=slots, reviews=reviews,
        avg_rating=avg_rating, review_count=review_count,
    )


@app.route('/review/<int:grooming_id>', methods=['POST'])
@login_required
def add_review(grooming_id):
    user = get_current_user()
    req = get_or_404(GroomingRequest, grooming_id)
    if req.user_id != user.id:
        abort(403)
    if req.status != 'Завершена':
        flash('Отзыв можно оставить только после завершения услуги.', 'warning')
        return redirect(url_for('profile') + '#grooming')
    if req.review:
        flash('Отзыв уже оставлен.', 'info')
        return redirect(url_for('profile') + '#grooming')
    rating = parse_int(request.form.get('rating'))
    text = (request.form.get('text') or '').strip()
    if rating is None or not 1 <= rating <= 5:
        flash('Поставьте оценку от 1 до 5.', 'danger')
        return redirect(url_for('profile') + '#grooming')
    if len(text) > 1000:
        flash('Отзыв слишком длинный.', 'danger')
        return redirect(url_for('profile') + '#grooming')
    db.session.add(Review(user_id=user.id, grooming_id=req.id, rating=rating, text=text))
    db.session.commit()
    flash('Спасибо за отзыв!', 'success')
    return redirect(url_for('profile') + '#grooming')


@app.route('/custom-cake', methods=['GET', 'POST'])
@login_required
def custom_cake():
    user = get_current_user()
    cake = (
        Product.query.join(Category).filter(Category.slug == 'cakes', Product.is_active.is_(True))
        .order_by(Product.id).first()
    )
    price_per_kg = cake.final_price if cake else 500.0
    tomorrow = date.today() + timedelta(days=1)
    max_date = date.today() + timedelta(days=60)

    if request.method == 'POST':
        errors = []
        pet_name = validate_text(request.form.get('pet_name'), 60, 'Кличка питомца', errors, required=True, min_len=1)
        filling = request.form.get('filling', '')
        if filling not in CAKE_FILLINGS:
            errors.append('Выберите начинку.')
        shape = request.form.get('shape', '')
        if shape not in CAKE_SHAPES:
            errors.append('Выберите форму торта.')
        weight = parse_int(request.form.get('weight_grams'))
        if weight is None or not 300 <= weight <= 5000:
            errors.append('Укажите вес от 300 до 5000 г.')
        inscription = validate_text(request.form.get('inscription'), 120, 'Надпись', errors)
        decoration = validate_text(request.form.get('decoration'), 1000, 'Пожелания к оформлению', errors)
        phone = (request.form.get('phone') or '').strip() or user.phone
        if not valid_phone(phone):
            errors.append('Укажите корректный телефон.')
        date_raw = (request.form.get('preferred_date') or '').strip()
        pref_date = None
        try:
            pref_date = datetime.strptime(date_raw, '%Y-%m-%d').date()
        except ValueError:
            errors.append('Выберите дату.')
        if pref_date and (pref_date < tomorrow or pref_date > max_date):
            errors.append('Выберите дату в пределах ближайших двух месяцев, начиная с завтрашнего дня.')

        photo_url = None
        upload = request.files.get('photo')
        if upload and upload.filename:
            saved = save_image(upload, app.config['UPLOAD_FOLDER'])
            if not saved:
                errors.append('Не удалось загрузить фото: допустимы JPG, PNG, WEBP и GIF.')
            else:
                photo_url = f'uploads/{saved}'
        if errors:
            for error in errors:
                flash(error, 'danger')
            return redirect(url_for('custom_cake'))

        estimated = round(price_per_kg * weight / 1000, 2)
        req = CustomCakeRequest(
            user_id=user.id, pet_name=pet_name, filling=filling, shape=shape,
            weight_grams=weight, inscription=inscription, decoration=decoration,
            preferred_date=pref_date, phone=phone, photo_url=photo_url,
            estimated_price=estimated, status='Ожидает',
        )
        db.session.add(req)
        db.session.flush()
        notify(
            user.id, 'Заявка на индивидуальный торт отправлена',
            f'{shape}, {weight} г, на {pref_date.strftime("%d.%m.%Y")}. Кондитер свяжется с вами.',
            url_for('profile') + '#custom-cakes',
        )
        db.session.commit()
        flash('Заявка на торт отправлена. Кондитер свяжется с вами для подтверждения.', 'success')
        return redirect(url_for('profile') + '#custom-cakes')

    return render_template(
        'custom_cake.html', price_per_kg=price_per_kg,
        min_date=tomorrow.isoformat(), max_date=max_date.isoformat(),
    )


@app.route('/notifications')
@login_required
def notifications():
    user = get_current_user()
    items = (
        Notification.query.filter_by(user_id=user.id)
        .order_by(Notification.created_at.desc(), Notification.id.desc()).all()
    )
    changed = False
    for item in items:
        if not item.is_read:
            item.is_read = True
            changed = True
    if changed:
        db.session.commit()
    return render_template('notifications.html', notifications=items)


@app.route('/admin')
@admin_required
def admin_dashboard():
    all_orders = Order.query.order_by(Order.created_at.desc(), Order.id.desc()).all()
    valid_orders = [o for o in all_orders if o.status != 'Отменён']
    revenue = round(sum(float(o.total or 0) for o in valid_orders), 2)
    avg_order = round(revenue / len(valid_orders), 2) if valid_orders else 0
    status_counts = {status: sum(1 for o in all_orders if o.status == status) for status in ORDER_STATUSES}
    today = date.today()
    daily = []
    for offset in range(6, -1, -1):
        day = today - timedelta(days=offset)
        day_total = sum(
            float(o.total or 0) for o in valid_orders
            if o.created_at and o.created_at.date() == day
        )
        daily.append({
            'label': day.strftime('%d.%m'), 'weekday': WEEKDAYS[day.weekday()][:2],
            'value': round(day_total, 2),
        })
    max_day = max((d['value'] for d in daily), default=0) or 1
    for item in daily:
        item['pct'] = round(item['value'] / max_day * 100, 1)

    top_rows = (
        db.session.query(
            Product.id, Product.name,
            func.coalesce(func.sum(OrderItem.qty), 0).label('sold'),
            func.coalesce(func.sum(OrderItem.qty * OrderItem.price), 0).label('revenue'),
        )
        .join(OrderItem, OrderItem.product_id == Product.id)
        .join(Order, Order.id == OrderItem.order_id)
        .filter(Order.status != 'Отменён')
        .group_by(Product.id, Product.name)
        .order_by(func.sum(OrderItem.qty).desc())
        .limit(5).all()
    )
    top_products = [
        {'name': row.name, 'sold': int(row.sold or 0), 'revenue': round(float(row.revenue or 0), 2)}
        for row in top_rows
    ]
    top_views = Product.query.order_by(Product.views.desc(), Product.id.asc()).limit(5).all()
    return render_template(
        'admin/dashboard.html', active='dashboard', revenue=revenue,
        avg_order=avg_order, orders_count=len(all_orders), status_counts=status_counts,
        daily=daily, top_products=top_products, top_views=top_views,
        all_orders_count=Order.query.count(),
        products_count=Product.query.count(), users_count=User.query.count(),
        pending_grooming=GroomingRequest.query.filter_by(status='Ожидает').count(),
        pending_cakes=CustomCakeRequest.query.filter_by(status='Ожидает').count(),
        recent_orders=all_orders[:5],
        recent_grooming=GroomingRequest.query.order_by(GroomingRequest.created_at.desc()).limit(5).all(),
    )


@app.route('/admin/products')
@admin_required
def admin_products():
    products = Product.query.order_by(Product.id).all()
    return render_template('admin/products.html', active='products', products=products)


def product_form_defaults(product=None):
    if product:
        return {
            'name': product.name, 'category_id': str(product.category_id or ''),
            'price': str(product.price), 'discount': str(product.discount or 0),
            'stock': str(product.stock or 0), 'unit': product.unit or '',
            'weight_info': product.weight_info or '', 'brand': product.brand or '',
            'description': product.description or '', 'composition': product.composition or '',
            'is_featured': product.is_featured, 'is_active': product.is_active,
        }
    return {
        'name': '', 'category_id': '', 'price': '', 'discount': '0', 'stock': '10',
        'unit': 'за шт', 'weight_info': '', 'brand': 'Dog Cake', 'description': '',
        'composition': '', 'is_featured': False, 'is_active': True,
    }


def read_product_form():
    errors = []
    data = {}
    data['name'] = validate_text(request.form.get('name'), 200, 'Название', errors, required=True, min_len=2)
    category_id = parse_int(request.form.get('category_id'))
    category = db.session.get(Category, category_id) if category_id else None
    if not category:
        errors.append('Выберите категорию.')
    else:
        data['category_id'] = category.id
    price = parse_decimal(request.form.get('price'))
    if price is None or price <= Decimal('0') or price > Decimal('1000000'):
        errors.append('Укажите корректную цену.')
    else:
        data['price'] = price.quantize(Decimal('0.01'))
    discount = parse_int(request.form.get('discount', '0'))
    if discount is None or not 0 <= discount <= 90:
        errors.append('Скидка должна быть от 0 до 90%.')
    else:
        data['discount'] = discount
    stock = parse_int(request.form.get('stock', '0'))
    if stock is None or not 0 <= stock <= 100000:
        errors.append('Укажите корректный остаток.')
    else:
        data['stock'] = stock
    data['unit'] = validate_text(request.form.get('unit'), 40, 'Единица измерения', errors) or 'за шт'
    data['weight_info'] = validate_text(request.form.get('weight_info'), 100, 'Вес или размер', errors)
    data['brand'] = validate_text(request.form.get('brand'), 100, 'Бренд', errors) or 'Dog Cake'
    data['description'] = validate_text(request.form.get('description'), 2000, 'Описание', errors)
    data['composition'] = validate_text(request.form.get('composition'), 500, 'Состав', errors)
    data['is_featured'] = bool(request.form.get('is_featured'))
    data['is_active'] = bool(request.form.get('is_active'))
    return data, errors


def save_product_images(product):
    invalid = []
    files = request.files.getlist('images')
    for upload in files:
        if not upload or not upload.filename:
            continue
        name = save_image(upload, app.config['PRODUCT_UPLOAD_FOLDER'])
        if name:
            db.session.add(ProductImage(product_id=product.id, image_url=f'img/{name}'))
        else:
            invalid.append(upload.filename)
    return invalid


@app.route('/admin/products/new', methods=['GET', 'POST'])
@admin_required
def admin_product_new():
    categories = Category.query.order_by(Category.id).all()
    if request.method == 'POST':
        data, errors = read_product_form()
        if not errors:
            product = Product(**data)
            db.session.add(product)
            db.session.flush()
            invalid = save_product_images(product)
            db.session.commit()
            if invalid:
                flash('Некоторые файлы не являются изображениями и были пропущены.', 'warning')
            flash('Товар добавлен.', 'success')
            return redirect(url_for('admin_products'))
        return render_template(
            'admin/product_form.html', active='products', product=None,
            categories=categories, form=request.form, errors=errors,
        )
    return render_template(
        'admin/product_form.html', active='products', product=None,
        categories=categories, form=product_form_defaults(), errors=[],
    )


@app.route('/admin/products/<int:id>/edit', methods=['GET', 'POST'])
@admin_required
def admin_product_edit(id):
    product = get_or_404(Product, id)
    categories = Category.query.order_by(Category.id).all()
    if request.method == 'POST':
        data, errors = read_product_form()
        if not errors:
            for key, value in data.items():
                setattr(product, key, value)
            invalid = save_product_images(product)
            db.session.commit()
            if invalid:
                flash('Некоторые файлы не являются изображениями и были пропущены.', 'warning')
            flash('Товар обновлён.', 'success')
            return redirect(url_for('admin_product_edit', id=id))
        return render_template(
            'admin/product_form.html', active='products', product=product,
            categories=categories, form=request.form, errors=errors,
        )
    return render_template(
        'admin/product_form.html', active='products', product=product,
        categories=categories, form=product_form_defaults(product), errors=[],
    )


@app.route('/admin/product-images/<int:id>/delete', methods=['POST'])
@admin_required
def admin_product_image_delete(id):
    image = get_or_404(ProductImage, id)
    product_id = image.product_id
    db.session.delete(image)
    db.session.commit()
    flash('Фотография удалена.', 'info')
    return redirect(url_for('admin_product_edit', id=product_id))


@app.route('/admin/products/<int:id>/delete', methods=['POST'])
@admin_required
def admin_product_delete(id):
    product = get_or_404(Product, id)
    if product.order_items:
        flash('Товар уже есть в заказах. Снимите галочку «Показывать на сайте», чтобы скрыть его.', 'warning')
        return redirect(url_for('admin_products'))
    for review in product.reviews:
        delete_review_image(review.image_url)
    db.session.delete(product)
    db.session.commit()
    flash('Товар удалён.', 'info')
    return redirect(url_for('admin_products'))


@app.route('/admin/orders')
@admin_required
def admin_orders():
    orders = Order.query.order_by(Order.created_at.desc(), Order.id.desc()).all()
    return render_template('admin/orders.html', active='orders', orders=orders, statuses=ORDER_STATUSES)


@app.route('/admin/orders/<int:id>/status', methods=['POST'])
@admin_required
def admin_order_status(id):
    order = get_or_404(Order, id)
    status = request.form.get('status', '')
    if status not in ORDER_STATUSES:
        flash('Некорректный статус заказа.', 'danger')
        return redirect(url_for('admin_orders'))
    if order.status != status:
        order.status = status
        notify(
            order.user_id, f'Статус заказа №{order.id}: {status}',
            'Откройте личный кабинет, чтобы посмотреть детали.', url_for('profile') + '#orders',
        )
        db.session.commit()
        flash('Статус заказа обновлён.', 'success')
    return redirect(url_for('admin_orders'))


@app.route('/admin/grooming')
@admin_required
def admin_grooming():
    requests_list = GroomingRequest.query.order_by(GroomingRequest.slot.desc()).all()
    now = datetime.now()
    editable_ids = {
        req.id for req in requests_list
        if req.status in GROOMING_ACTIVE_STATUSES and req.slot > now
    }
    return render_template(
        'admin/grooming.html', active='grooming', grooming=requests_list,
        editable_ids=editable_ids,
    )


@app.route('/admin/grooming/<int:id>/edit', methods=['GET', 'POST'])
@admin_required
def admin_grooming_edit(id):
    req = get_or_404(GroomingRequest, id)
    current_duration = req.duration_hours or GROOMING_DEFAULT_HOURS
    if req.status not in GROOMING_ACTIVE_STATUSES or req.slot <= datetime.now():
        flash('Изменять время и длительность можно только у будущих заявок в статусах «Ожидает» или «Подтверждена».', 'warning')
        return redirect(url_for('admin_grooming'))

    if request.method == 'POST':
        errors = []
        duration_hours = parse_int(request.form.get('duration_hours'))
        duration_valid = (
            duration_hours is not None
            and GROOMING_MIN_HOURS <= duration_hours <= GROOMING_MAX_HOURS
        )
        if not duration_valid:
            errors.append(
                f'Длительность должна быть целым числом от {GROOMING_MIN_HOURS} до {GROOMING_MAX_HOURS} часов.'
            )
        slot_raw = (request.form.get('slot') or '').strip()
        new_slot = None
        try:
            new_slot = datetime.strptime(slot_raw, '%Y-%m-%d %H:%M')
        except ValueError:
            errors.append('Выберите время начала.')
        notice_comment = (request.form.get('notice_comment') or '').strip()
        if len(notice_comment) > 300:
            errors.append('Комментарий слишком длинный.')

        if new_slot is not None and duration_valid:
            if not slot_in_schedule(new_slot, duration_hours):
                errors.append('Это время не подходит: выберите рабочий день, а окончание услуги должно быть не позже 20:00.')
            elif grooming_interval_conflicts(new_slot, duration_hours, exclude_id=req.id):
                errors.append('Это время уже занято другой записью. Выберите свободное время.')

        if errors:
            for error in errors:
                flash(error, 'danger')
            safe_duration = duration_hours if duration_valid else current_duration
            return redirect(url_for('admin_grooming_edit', id=req.id, duration=safe_duration))

        old_slot = req.slot
        old_duration = current_duration
        schedule_changed = new_slot != old_slot or duration_hours != old_duration

        if not schedule_changed:
            if notice_comment and notice_comment != req.admin_comment:
                req.admin_comment = notice_comment
                db.session.commit()
                flash('Комментарий сохранён. Время и длительность не изменились.', 'success')
            else:
                flash('Время и длительность не изменились.', 'info')
            return redirect(url_for('admin_grooming_edit', id=req.id, duration=duration_hours))

        old_label = _grooming_datetime_range(old_slot, old_duration)
        new_label = _grooming_datetime_range(new_slot, duration_hours)
        req.slot = new_slot
        req.duration_hours = duration_hours
        if notice_comment:
            req.admin_comment = notice_comment

        if old_slot != new_slot and old_duration != duration_hours:
            title = 'Запись на груминг перенесена и изменена'
        elif old_slot != new_slot:
            title = 'Запись на груминг перенесена'
        elif duration_hours > old_duration:
            title = 'Груминг продлён'
        else:
            title = 'Длительность груминга изменена'
        pet_label = req.pet_name or 'питомец'
        notice_text = (
            f'{req.service} для {pet_label}: было {old_label} ({old_duration} ч) → '
            f'стало {new_label} ({duration_hours} ч).'
        )
        if notice_comment:
            notice_text += f' Комментарий: {notice_comment}'
        notify(req.user_id, title, notice_text[:500], url_for('profile') + '#grooming')
        db.session.commit()
        flash('Время и длительность обновлены. Клиент получил уведомление.', 'success')
        return redirect(url_for('admin_grooming'))

    duration_hours = parse_int(request.args.get('duration'), current_duration)
    if duration_hours is None or not GROOMING_MIN_HOURS <= duration_hours <= GROOMING_MAX_HOURS:
        duration_hours = current_duration
    available_slots = build_admin_grooming_slots(duration_hours, exclude_id=req.id)
    current_slot_available = any(item['slot'] == req.slot for item in available_slots)
    return render_template(
        'admin/grooming_edit.html', active='grooming', req=req,
        duration_hours=duration_hours, slots=available_slots,
        current_duration=current_duration, current_slot_available=current_slot_available,
    )


def _change_grooming_status(req, new_status, admin_comment=None):
    changed = req.status != new_status
    req.status = new_status
    if admin_comment is not None:
        req.admin_comment = admin_comment
    if changed:
        when = f'{req.slot:%d.%m.%Y} {req.time_range}'
        if new_status == 'Подтверждена':
            notify(req.user_id, 'Груминг подтверждён',
                   f'{req.service}, {when} ({hours_filter(req.duration_hours)}). Ждём вас и {req.pet_name}.',
                   url_for('profile') + '#grooming')
        elif new_status == 'Отклонена':
            text = f'Заявка на {when} отклонена.'
            if req.admin_comment:
                text += f' Причина: {req.admin_comment}'
            notify(req.user_id, 'Заявка на груминг отклонена', text, url_for('profile') + '#grooming')
        elif new_status == 'Завершена':
            notify(req.user_id, 'Груминг завершён',
                   'Спасибо, что пришли! Теперь можно оставить отзыв в личном кабинете.',
                   url_for('profile') + '#grooming')
    db.session.commit()


@app.route('/admin/grooming/<int:id>/approve', methods=['POST'])
@admin_required
def admin_grooming_approve(id):
    req = get_or_404(GroomingRequest, id)
    _change_grooming_status(req, 'Подтверждена', (request.form.get('admin_comment') or '').strip()[:300])
    flash('Заявка подтверждена.', 'success')
    return redirect(url_for('admin_grooming'))


@app.route('/admin/grooming/<int:id>/reject', methods=['POST'])
@admin_required
def admin_grooming_reject(id):
    req = get_or_404(GroomingRequest, id)
    _change_grooming_status(req, 'Отклонена', (request.form.get('admin_comment') or '').strip()[:300])
    flash('Заявка отклонена.', 'info')
    return redirect(url_for('admin_grooming'))


@app.route('/admin/grooming/<int:id>/complete', methods=['POST'])
@admin_required
def admin_grooming_complete(id):
    req = get_or_404(GroomingRequest, id)
    _change_grooming_status(req, 'Завершена')
    flash('Заявка завершена. Клиент может оставить отзыв.', 'success')
    return redirect(url_for('admin_grooming'))


@app.route('/admin/custom-cakes')
@admin_required
def admin_custom_cakes():
    cakes = CustomCakeRequest.query.order_by(CustomCakeRequest.created_at.desc()).all()
    return render_template('admin/custom_cakes.html', active='custom_cakes', cakes=cakes)


def _change_custom_cake_status(req, new_status, admin_comment=None):
    changed = req.status != new_status
    req.status = new_status
    if admin_comment is not None:
        req.admin_comment = admin_comment
    if changed:
        if new_status == 'Подтверждена':
            notify(req.user_id, 'Торт на заказ подтверждён',
                   f'{req.shape}, {req.weight_grams} г. {req.admin_comment}', url_for('profile') + '#custom-cakes')
        elif new_status == 'Отклонена':
            text = 'К сожалению, заявка на индивидуальный торт отклонена.'
            if req.admin_comment:
                text += f' Причина: {req.admin_comment}'
            notify(req.user_id, 'Заявка на торт отклонена', text, url_for('profile') + '#custom-cakes')
    db.session.commit()


@app.route('/admin/custom-cakes/<int:id>/approve', methods=['POST'])
@admin_required
def admin_custom_cake_approve(id):
    req = get_or_404(CustomCakeRequest, id)
    _change_custom_cake_status(req, 'Подтверждена', (request.form.get('admin_comment') or '').strip()[:300])
    flash('Заявка на торт подтверждена.', 'success')
    return redirect(url_for('admin_custom_cakes'))


@app.route('/admin/custom-cakes/<int:id>/reject', methods=['POST'])
@admin_required
def admin_custom_cake_reject(id):
    req = get_or_404(CustomCakeRequest, id)
    _change_custom_cake_status(req, 'Отклонена', (request.form.get('admin_comment') or '').strip()[:300])
    flash('Заявка на торт отклонена.', 'info')
    return redirect(url_for('admin_custom_cakes'))


@app.route('/admin/reviews')
@admin_required
def admin_reviews():
    grooming_reviews = Review.query.order_by(Review.created_at.desc()).all()
    product_reviews = ProductReview.query.order_by(ProductReview.created_at.desc()).all()
    return render_template(
        'admin/reviews.html', active='reviews',
        grooming_reviews=grooming_reviews, product_reviews=product_reviews,
    )


@app.route('/admin/reviews/<kind>/<int:id>/toggle', methods=['POST'])
@admin_required
def admin_review_toggle(kind, id):
    model = Review if kind == 'grooming' else ProductReview if kind == 'product' else None
    if model is None:
        abort(404)
    review = get_or_404(model, id)
    review.is_hidden = not review.is_hidden
    db.session.commit()
    flash('Статус отзыва изменён.', 'success')
    return redirect(url_for('admin_reviews'))


@app.route('/admin/reviews/<kind>/<int:id>/delete', methods=['POST'])
@admin_required
def admin_review_delete(kind, id):
    model = Review if kind == 'grooming' else ProductReview if kind == 'product' else None
    if model is None:
        abort(404)
    review = get_or_404(model, id)
    if kind == 'product':
        delete_review_image(review.image_url)
    db.session.delete(review)
    db.session.commit()
    flash('Отзыв удалён.', 'info')
    return redirect(url_for('admin_reviews'))


@app.route('/admin/promos')
@admin_required
def admin_promos():
    promos = PromoCode.query.order_by(PromoCode.id.desc()).all()
    return render_template('admin/promos.html', active='promos', promos=promos)


@app.route('/admin/promos/new', methods=['POST'])
@admin_required
def admin_promo_add():
    code = (request.form.get('code') or '').strip().upper()
    percent = parse_int(request.form.get('discount_percent'))
    errors = []
    if not CODE_RE.fullmatch(code):
        errors.append('Код: от 3 до 30 латинских букв, цифр, дефиса или подчёркивания.')
    if percent is None or not 1 <= percent <= 90:
        errors.append('Скидка должна быть от 1 до 90%.')
    if code and PromoCode.query.filter_by(code=code).first():
        errors.append('Такой промокод уже существует.')
    if errors:
        for error in errors:
            flash(error, 'danger')
        return redirect(url_for('admin_promos'))
    db.session.add(PromoCode(code=code, discount_percent=percent, is_active=True, is_used=False))
    db.session.commit()
    flash('Промокод создан.', 'success')
    return redirect(url_for('admin_promos'))


@app.route('/admin/promos/<int:id>/toggle', methods=['POST'])
@admin_required
def admin_promo_toggle(id):
    promo = get_or_404(PromoCode, id)
    promo.is_active = not promo.is_active
    db.session.commit()
    flash('Статус промокода изменён.', 'success')
    return redirect(url_for('admin_promos'))


@app.route('/admin/promos/<int:id>/delete', methods=['POST'])
@admin_required
def admin_promo_delete(id):
    promo = get_or_404(PromoCode, id)
    db.session.delete(promo)
    db.session.commit()
    flash('Промокод удалён.', 'info')
    return redirect(url_for('admin_promos'))


@app.route('/admin/partners')
@admin_required
def admin_partners():
    partners = PartnerAd.query.order_by(PartnerAd.id.desc()).all()
    return render_template('admin/partners.html', active='partners', partners=partners)


@app.route('/admin/partners/new', methods=['POST'])
@admin_required
def admin_partner_add():
    errors = []
    title = validate_text(request.form.get('title'), 120, 'Название', errors, required=True, min_len=2)
    description = validate_text(request.form.get('description'), 500, 'Описание', errors)
    phone = validate_text(request.form.get('phone'), 40, 'Телефон', errors)
    address = validate_text(request.form.get('address'), 200, 'Адрес', errors)
    link = validate_text(request.form.get('link'), 400, 'Ссылка', errors)
    if link and not link.startswith(('http://', 'https://')):
        errors.append('Ссылка должна начинаться с http:// или https://')
    image_url = None
    upload = request.files.get('image')
    if upload and upload.filename:
        name = save_image(upload, app.config['PARTNER_UPLOAD_FOLDER'])
        if not name:
            errors.append('Файл изображения не подходит. Допустимы JPG, PNG, WEBP и GIF.')
        else:
            image_url = f'partners/{name}'
    if errors:
        for error in errors:
            flash(error, 'danger')
        return redirect(url_for('admin_partners'))
    db.session.add(PartnerAd(
        title=title, description=description, phone=phone, address=address,
        link=link, image_url=image_url, is_active=True,
    ))
    db.session.commit()
    flash('Партнёр добавлен.', 'success')
    return redirect(url_for('admin_partners'))


@app.route('/admin/partners/<int:id>/toggle', methods=['POST'])
@admin_required
def admin_partner_toggle(id):
    partner = get_or_404(PartnerAd, id)
    partner.is_active = not partner.is_active
    db.session.commit()
    flash('Статус партнёра изменён.', 'success')
    return redirect(url_for('admin_partners'))


@app.route('/admin/partners/<int:id>/delete', methods=['POST'])
@admin_required
def admin_partner_delete(id):
    partner = get_or_404(PartnerAd, id)
    db.session.delete(partner)
    db.session.commit()
    flash('Партнёр удалён.', 'info')
    return redirect(url_for('admin_partners'))


@app.route('/admin/gallery')
@admin_required
def admin_gallery():
    gallery = GalleryItem.query.order_by(GalleryItem.id.desc()).all()
    return render_template('admin/gallery.html', active='gallery', gallery=gallery)


@app.route('/admin/gallery/new', methods=['POST'])
@admin_required
def admin_gallery_add():
    errors = []
    title = validate_text(request.form.get('title'), 160, 'Название', errors, required=True, min_len=2)
    description = validate_text(request.form.get('description'), 400, 'Описание', errors)
    upload = request.files.get('image')
    name = save_image(upload, app.config['GALLERY_UPLOAD_FOLDER']) if upload and upload.filename else None
    if not name:
        errors.append('Добавьте изображение: JPG, PNG, WEBP или GIF.')
    if errors:
        for error in errors:
            flash(error, 'danger')
        return redirect(url_for('admin_gallery'))
    db.session.add(GalleryItem(title=title, description=description, image_url=f'gallery/{name}', is_active=True))
    db.session.commit()
    flash('Работа добавлена в галерею.', 'success')
    return redirect(url_for('admin_gallery'))


@app.route('/admin/gallery/<int:id>/toggle', methods=['POST'])
@admin_required
def admin_gallery_toggle(id):
    item = get_or_404(GalleryItem, id)
    item.is_active = not item.is_active
    db.session.commit()
    flash('Статус работы изменён.', 'success')
    return redirect(url_for('admin_gallery'))


@app.route('/admin/gallery/<int:id>/delete', methods=['POST'])
@admin_required
def admin_gallery_delete(id):
    item = get_or_404(GalleryItem, id)
    db.session.delete(item)
    db.session.commit()
    flash('Работа удалена из галереи.', 'info')
    return redirect(url_for('admin_gallery'))


@app.route('/admin/faq')
@admin_required
def admin_faq():
    faqs = FaqItem.query.order_by(FaqItem.position, FaqItem.id).all()
    return render_template('admin/faq.html', active='faq', faqs=faqs)


@app.route('/admin/faq/new', methods=['POST'])
@admin_required
def admin_faq_add():
    errors = []
    question = validate_text(request.form.get('question'), 300, 'Вопрос', errors, required=True, min_len=5)
    answer = validate_text(request.form.get('answer'), 2000, 'Ответ', errors, required=True, min_len=5)
    position = parse_int(request.form.get('position', '0')) or 0
    if errors:
        for error in errors:
            flash(error, 'danger')
        return redirect(url_for('admin_faq'))
    db.session.add(FaqItem(question=question, answer=answer, position=position, is_active=True))
    db.session.commit()
    flash('Вопрос добавлен.', 'success')
    return redirect(url_for('admin_faq'))


@app.route('/admin/faq/<int:id>/toggle', methods=['POST'])
@admin_required
def admin_faq_toggle(id):
    item = get_or_404(FaqItem, id)
    item.is_active = not item.is_active
    db.session.commit()
    flash('Статус вопроса изменён.', 'success')
    return redirect(url_for('admin_faq'))


@app.route('/admin/faq/<int:id>/delete', methods=['POST'])
@admin_required
def admin_faq_delete(id):
    item = get_or_404(FaqItem, id)
    db.session.delete(item)
    db.session.commit()
    flash('Вопрос удалён.', 'info')
    return redirect(url_for('admin_faq'))


@app.route('/admin/users')
@admin_required
def admin_users():
    users = User.query.order_by(User.id).all()
    return render_template('admin/users.html', active='users', users=users)


@app.errorhandler(400)
def bad_request(e):
    return render_template('error.html', code=400, message='Некорректный запрос'), 400


@app.errorhandler(403)
def forbidden(e):
    return render_template('error.html', code=403, message='Доступ запрещён'), 403


@app.errorhandler(404)
def not_found(e):
    return render_template('error.html', code=404, message='Страница не найдена'), 404


@app.errorhandler(413)
def too_large(e):
    return render_template('error.html', code=413, message='Файл слишком большой'), 413


@app.errorhandler(500)
def server_error(e):
    db.session.rollback()
    return render_template('error.html', code=500, message='Внутренняя ошибка сервера'), 500


if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        ensure_schema()
    app.run(
        host=os.environ.get('HOST', '127.0.0.1'),
        port=int(os.environ.get('PORT', '5000')),
        debug=os.environ.get('FLASK_DEBUG', '0') == '1',
    )
