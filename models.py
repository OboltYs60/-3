from datetime import timedelta

from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


class User(db.Model):
    __tablename__ = 'users'

    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    phone = db.Column(db.String(30), nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    full_name = db.Column(db.String(120), nullable=False)
    role = db.Column(db.String(20), default='user', nullable=False)
    created_at = db.Column(db.DateTime, server_default=db.func.now())

    pets = db.relationship('Pet', backref='owner', lazy=True, cascade='all, delete-orphan')
    orders = db.relationship('Order', backref='customer', lazy=True, cascade='all, delete-orphan')
    grooming_requests = db.relationship('GroomingRequest', backref='client', lazy=True, cascade='all, delete-orphan')
    grooming_reviews = db.relationship('Review', backref='author', lazy=True, cascade='all, delete-orphan')
    product_reviews = db.relationship('ProductReview', backref='author', lazy=True, cascade='all, delete-orphan')
    custom_cakes = db.relationship('CustomCakeRequest', backref='client', lazy=True, cascade='all, delete-orphan')
    notifications = db.relationship('Notification', backref='user', lazy=True, cascade='all, delete-orphan')


class Pet(db.Model):
    __tablename__ = 'pets'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    name = db.Column(db.String(60), nullable=False)
    species = db.Column(db.String(40), default='Собака')
    breed = db.Column(db.String(100))
    age_months = db.Column(db.Integer)
    weight_kg = db.Column(db.Float)
    phone = db.Column(db.String(30))
    photo_url = db.Column(db.String(300))


class Category(db.Model):
    __tablename__ = 'categories'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    slug = db.Column(db.String(100), unique=True, nullable=False, index=True)

    products = db.relationship('Product', backref='category', lazy=True)


class Product(db.Model):
    __tablename__ = 'products'

    id = db.Column(db.Integer, primary_key=True)
    category_id = db.Column(db.Integer, db.ForeignKey('categories.id'))
    name = db.Column(db.String(200), nullable=False)
    brand = db.Column(db.String(100), default='Dog Cake')
    description = db.Column(db.Text)
    composition = db.Column(db.String(500))
    weight_info = db.Column(db.String(100))
    unit = db.Column(db.String(40), default='за шт')
    price = db.Column(db.Numeric(10, 2), nullable=False)
    discount = db.Column(db.Integer, default=0)
    stock = db.Column(db.Integer, default=0)
    is_featured = db.Column(db.Boolean, default=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    views = db.Column(db.Integer, default=0, nullable=False)
    image_url = db.Column(db.String(300))
    created_at = db.Column(db.DateTime, server_default=db.func.now())

    gallery = db.relationship('ProductImage', backref='product', lazy=True, cascade='all, delete-orphan')
    order_items = db.relationship('OrderItem', backref='product', lazy=True)
    reviews = db.relationship('ProductReview', backref='product', lazy=True, cascade='all, delete-orphan')

    @property
    def final_price(self):
        if self.discount and self.discount > 0:
            return round(float(self.price) * (100 - self.discount) / 100, 2)
        return float(self.price)

    @property
    def main_image(self):
        if self.gallery:
            return self.gallery[0].image_url
        return self.image_url

    @property
    def visible_reviews(self):
        return [r for r in self.reviews if not r.is_hidden]

    @property
    def avg_rating(self):
        visible = self.visible_reviews
        if not visible:
            return None
        return round(sum(r.rating for r in visible) / len(visible), 1)


class ProductImage(db.Model):
    __tablename__ = 'product_images'

    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey('products.id'), nullable=False)
    image_url = db.Column(db.String(300), nullable=False)


class Order(db.Model):
    __tablename__ = 'orders'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    created_at = db.Column(db.DateTime, server_default=db.func.now())
    status = db.Column(db.String(50), default='Новый')
    total = db.Column(db.Numeric(10, 2), default=0)
    address = db.Column(db.String(300), nullable=False)
    phone = db.Column(db.String(30))
    comment = db.Column(db.Text)
    preferred_date = db.Column(db.Date)
    promo_code = db.Column(db.String(50))
    promo_discount = db.Column(db.Numeric(10, 2), default=0)

    items = db.relationship('OrderItem', backref='order', lazy=True, cascade='all, delete-orphan')


class OrderItem(db.Model):
    __tablename__ = 'order_items'

    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('orders.id'), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey('products.id'), nullable=False)
    qty = db.Column(db.Integer, nullable=False, default=1)
    price = db.Column(db.Numeric(10, 2), nullable=False)

    @property
    def line_total(self):
        return round(float(self.price) * self.qty, 2)


class GroomingRequest(db.Model):
    __tablename__ = 'grooming_requests'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    pet_id = db.Column(db.Integer, db.ForeignKey('pets.id'))
    pet_name = db.Column(db.String(60))
    species = db.Column(db.String(40))
    breed = db.Column(db.String(100))
    age_months = db.Column(db.Integer)
    service = db.Column(db.String(100))
    slot = db.Column(db.DateTime, nullable=False)
    duration_hours = db.Column(db.Integer, nullable=False, default=2, server_default='2')
    phone = db.Column(db.String(30))
    comment = db.Column(db.Text)
    status = db.Column(db.String(50), default='Ожидает')
    admin_comment = db.Column(db.String(300))
    created_at = db.Column(db.DateTime, server_default=db.func.now())

    pet = db.relationship('Pet', backref='grooming_requests', lazy=True)
    review = db.relationship('Review', backref='grooming', uselist=False, lazy=True, cascade='all, delete-orphan')

    @property
    def ends_at(self):
        return self.slot + timedelta(hours=self.duration_hours or 2)

    @property
    def time_range(self):
        return f'{self.slot:%H:%M}–{self.ends_at:%H:%M}'


class Review(db.Model):
    __tablename__ = 'reviews'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    grooming_id = db.Column(db.Integer, db.ForeignKey('grooming_requests.id'), nullable=False, unique=True)
    rating = db.Column(db.Integer, nullable=False, default=5)
    text = db.Column(db.Text)
    is_hidden = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, server_default=db.func.now())


class ProductReview(db.Model):
    __tablename__ = 'product_reviews'
    __table_args__ = (db.UniqueConstraint('user_id', 'product_id', name='uq_product_review_user_product'),)

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey('products.id'), nullable=False)
    rating = db.Column(db.Integer, nullable=False, default=5)
    text = db.Column(db.Text)
    image_url = db.Column(db.String(300))
    is_hidden = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, server_default=db.func.now())


class CustomCakeRequest(db.Model):
    __tablename__ = 'custom_cake_requests'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    pet_name = db.Column(db.String(60), nullable=False)
    filling = db.Column(db.String(100), nullable=False)
    shape = db.Column(db.String(50), nullable=False)
    weight_grams = db.Column(db.Integer, nullable=False)
    inscription = db.Column(db.String(120))
    decoration = db.Column(db.Text)
    preferred_date = db.Column(db.Date, nullable=False)
    phone = db.Column(db.String(30))
    photo_url = db.Column(db.String(300))
    estimated_price = db.Column(db.Numeric(10, 2), default=0)
    status = db.Column(db.String(50), default='Ожидает')
    admin_comment = db.Column(db.String(300))
    created_at = db.Column(db.DateTime, server_default=db.func.now())


class Notification(db.Model):
    __tablename__ = 'notifications'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    title = db.Column(db.String(160), nullable=False)
    text = db.Column(db.String(500))
    link = db.Column(db.String(300))
    is_read = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, server_default=db.func.now())


class PartnerAd(db.Model):
    __tablename__ = 'partner_ads'

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(120), nullable=False)
    description = db.Column(db.String(500))
    phone = db.Column(db.String(40))
    address = db.Column(db.String(200))
    image_url = db.Column(db.String(400))
    link = db.Column(db.String(400))
    is_active = db.Column(db.Boolean, default=True)


class PromoCode(db.Model):
    __tablename__ = 'promo_codes'

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(50), unique=True, nullable=False, index=True)
    discount_percent = db.Column(db.Integer, nullable=False, default=10)
    is_active = db.Column(db.Boolean, default=True)
    is_used = db.Column(db.Boolean, default=False)
    used_by_user_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    used_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, server_default=db.func.now())


class GalleryItem(db.Model):
    __tablename__ = 'gallery_items'

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(160), nullable=False)
    description = db.Column(db.String(400))
    image_url = db.Column(db.String(400), nullable=False)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, server_default=db.func.now())


class FaqItem(db.Model):
    __tablename__ = 'faq_items'

    id = db.Column(db.Integer, primary_key=True)
    question = db.Column(db.String(300), nullable=False)
    answer = db.Column(db.Text, nullable=False)
    position = db.Column(db.Integer, default=0)
    is_active = db.Column(db.Boolean, default=True)
