import os
import requests

MODE = os.getenv("API_MODE", "demo")

DEMO_FOODS = [
    {
        "name": "Royal Canin Adult",
        "brand": "Royal Canin",
        "image_url": "https://images.unsplash.com/photo-1589924691995-400dc9ecc119?auto=format&fit=crop&w=600&q=80",
        "ingredients": "Курица, рис, кукуруза, животные жиры, витамины",
        "quantity": "2 кг"
    },
    {
        "name": "Purina Pro Plan Small Adult",
        "brand": "Purina",
        "image_url": "https://images.unsplash.com/photo-1601758228041-f3b2795255f1?auto=format&fit=crop&w=600&q=80",
        "ingredients": "Лосось, рис, овёс, минералы",
        "quantity": "1.5 кг"
    },
    {
        "name": "Whiskas для взрослых кошек",
        "brand": "Whiskas",
        "image_url": "https://images.unsplash.com/photo-1514888286974-6c03e2ca1dba?auto=format&fit=crop&w=600&q=80",
        "ingredients": "Мясо и субпродукты, злаки, таурин",
        "quantity": "800 г"
    }
]


def search_pet_food(query):
    if not isinstance(query, str) or not query.strip():
        return []
    q = query.strip()[:80]

    if MODE == "demo":
        q_lower = q.lower()
        matched = [item for item in DEMO_FOODS
                   if q_lower in item["name"].lower() or q_lower in item["brand"].lower()]
        return matched if matched else DEMO_FOODS

    try:
        response = requests.get(
            "https://world.openpetfoodfacts.org/cgi/search.pl",
            params={
                "search_terms": q,
                "search_simple": 1,
                "action": "process",
                "json": 1,
                "page_size": 12,
                "fields": "product_name,brands,image_url,ingredients_text,quantity"
            },
            timeout=6
        )
        response.raise_for_status()
        data = response.json()
    except requests.RequestException:
        return []

    products = data.get("products", [])
    result = []
    for item in products:
        name = item.get("product_name") or "Без названия"
        brand = item.get("brands") or "Не указан"
        image = item.get("image_url") or ""
        ingredients = item.get("ingredients_text") or "Состав не указан"
        quantity = item.get("quantity") or ""
        if name:
            result.append({
                "name": name,
                "brand": brand,
                "image_url": image,
                "ingredients": ingredients,
                "quantity": quantity
            })
    return result