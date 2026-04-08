"""
PAKANA - AI-Powered Smart Cooking, Nutrition & Grocery Planning System
Flask Backend Server with SQLAlchemy Database
"""

import os
import json
import re
from flask import Flask, render_template, request, jsonify
from flask_sqlalchemy import SQLAlchemy
from flask_cors import CORS
from groq import Groq
from datetime import datetime, timedelta
from sqlalchemy.exc import SQLAlchemyError
from models import (
    db, User, Recipe, RecipeIngredient, InventoryItem, Meal, 
    NutritionLog, GroceryList, CachedRecipe
)

# Initialize Flask app
app = Flask(__name__)

# Configuration
app.config['SQLALCHEMY_DATABASE_URI'] = os.getenv(
    'DATABASE_URL', 
    'sqlite:///pakana.db'
)
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['JSON_SORT_KEYS'] = False

# Initialize extensions
db.init_app(app)
CORS(app)

# Configuration constants
GROQ_API_KEY = os.getenv('GROQ_API_KEY', '')

APPETITE_FACTORS = {
    'heavy_adult': 1.3,
    'normal_adult': 1.0,
    'kid': 0.6
}

SPICE_MULTIPLIERS = {
    'mild': 0.5,
    'medium': 1.0,
    'hot': 1.5
}

FORCE_GROQ_ONLY = os.getenv('PAKANA_GROQ_ONLY', '').lower() in {'1', 'true', 'yes'}

MEMORY_USERS = [
    {
        'Username': 'Mom',
        'Diet_Type': 'normal',
        'Allergies': '',
        'Appetite_Level': 'normal_adult',
    },
    {
        'Username': 'Dad',
        'Diet_Type': 'normal',
        'Allergies': '',
        'Appetite_Level': 'heavy_adult',
    },
    {
        'Username': 'Kid',
        'Diet_Type': 'normal',
        'Allergies': '',
        'Appetite_Level': 'kid',
    },
]

MEMORY_STOCK = {
    'rice': {'quantity': 5.0, 'unit': 'kg', 'cost_per_unit': 60.0},
    'chicken': {'quantity': 2.0, 'unit': 'kg', 'cost_per_unit': 260.0},
    'onion': {'quantity': 2.0, 'unit': 'kg', 'cost_per_unit': 40.0},
    'tomato': {'quantity': 1.5, 'unit': 'kg', 'cost_per_unit': 40.0},
    'oil': {'quantity': 2.0, 'unit': 'liter', 'cost_per_unit': 150.0},
}

MEMORY_RECIPE_CACHE = {}
MEMORY_WEEKLY_LOG = []
MEMORY_INGREDIENT_USAGE_LOG = []

# ============== UTILITY FUNCTIONS ==============

def normalize_ingredient_name(name):
    """Normalize ingredient text into a stable lookup key."""
    text = str(name or '').lower().strip()
    if not text or text in {'nan', 'none', 'null'}:
        return ''

    text = re.sub(r'\([^)]*\)', ' ', text)
    text = text.split(',')[0]

    removable_phrases = [
        'for garnish', 'to garnish', 'for frying', 'cleaned and soaked in water',
        'soaked in water', 'soaked in', 'broken into smaller pieces', 'as needed'
    ]
    for phrase in removable_phrases:
        text = text.replace(phrase, ' ')

    text = re.sub(r'[^a-z\s]', ' ', text)
    tokens = [token for token in text.split() if token]

    measurement_words = {
        'kg', 'g', 'gram', 'grams', 'ml', 'l', 'liter', 'litre', 'cup', 'cups',
        'tbsp', 'tablespoon', 'tablespoons', 'tsp', 'teaspoon', 'teaspoons',
        'piece', 'pieces', 'pinch'
    }
    descriptor_words = {
        'chopped', 'sliced', 'diced', 'fresh', 'dried', 'broken', 'cleaned',
        'soaked', 'small', 'smaller', 'warm', 'raw'
    }

    while tokens and (tokens[0] in measurement_words or re.match(r'^\d+(\.\d+)?$', tokens[0])):
        tokens.pop(0)

    normalized_tokens = [
        token for token in tokens
        if token not in descriptor_words and not re.match(r'^\d+(\.\d+)?$', token)
    ]
    return ' '.join(normalized_tokens).strip()


def to_float(value, default=0.0):
    """Safely convert value to float."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def parse_json_if_needed(value, default):
    """Parse JSON string into Python value, or return default on failure."""
    if value is None:
        return default
    if isinstance(value, (list, dict)):
        return value
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return default


def db_enabled():
    """Return True if DB-backed operations should be attempted."""
    return not FORCE_GROQ_ONLY


def get_inventory_item_snapshot(ingredient_name):
    """Get inventory snapshot from DB first, then memory fallback."""
    normalized = normalize_ingredient_name(ingredient_name)
    if not normalized:
        return None

    if db_enabled():
        try:
            item = InventoryItem.query.filter_by(item_name=normalized).first()
            if item:
                return {
                    'item_name': item.item_name,
                    'quantity': to_float(item.quantity),
                    'unit': item.unit,
                    'cost_per_unit': to_float(item.cost_per_unit),
                    'source': 'database',
                }
        except SQLAlchemyError:
            pass
        except Exception:
            pass

    memory_item = MEMORY_STOCK.get(normalized)
    if memory_item:
        return {
            'item_name': normalized,
            'quantity': to_float(memory_item.get('quantity', 0)),
            'unit': memory_item.get('unit', 'kg'),
            'cost_per_unit': to_float(memory_item.get('cost_per_unit', 0)),
            'source': 'memory',
        }

    return None


def upsert_inventory_item(item_name, quantity, unit, cost_per_unit=0):
    """Upsert inventory item into DB when available and always mirror to memory."""
    normalized = normalize_ingredient_name(item_name)
    if not normalized:
        return

    MEMORY_STOCK[normalized] = {
        'quantity': to_float(quantity),
        'unit': unit or 'kg',
        'cost_per_unit': to_float(cost_per_unit),
    }

    if db_enabled():
        try:
            item = InventoryItem.query.filter_by(item_name=normalized).first()
            if item:
                item.quantity = to_float(quantity)
                item.unit = unit or item.unit
                item.cost_per_unit = to_float(cost_per_unit)
            else:
                item = InventoryItem(
                    item_name=normalized,
                    quantity=to_float(quantity),
                    unit=unit or 'kg',
                    cost_per_unit=to_float(cost_per_unit),
                )
                db.session.add(item)
            db.session.commit()
        except SQLAlchemyError:
            db.session.rollback()
        except Exception:
            db.session.rollback()


def upsert_user_profile(username, diet_type='none', allergies=''):
    """Upsert a user profile into memory and DB when available."""
    name = str(username or '').strip()
    if not name:
        return

    # Memory update
    found = False
    for user in MEMORY_USERS:
        if user.get('Username', '').lower() == name.lower():
            user['Username'] = name
            user['Diet_Type'] = diet_type or user.get('Diet_Type', 'none')
            user['Allergies'] = allergies or ''
            found = True
            break
    if not found:
        MEMORY_USERS.append({
            'Username': name,
            'Diet_Type': diet_type or 'none',
            'Allergies': allergies or '',
            'Appetite_Level': 'normal_adult',
        })

    if db_enabled():
        try:
            db_user = User.query.filter(User.name.ilike(name)).first()
            if db_user:
                db_user.diet_type = diet_type or db_user.diet_type
                db_user.set_allergies([x.strip() for x in str(allergies or '').split(',') if x.strip()])
            else:
                db_user = User(
                    name=name,
                    diet_type=diet_type or 'none',
                    appetite_level='normal_adult',
                )
                db_user.set_allergies([x.strip() for x in str(allergies or '').split(',') if x.strip()])
                db.session.add(db_user)
            db.session.commit()
        except SQLAlchemyError:
            db.session.rollback()
        except Exception:
            db.session.rollback()


def parse_eaters_payload(eaters_payload):
    """Normalize eater payload from dict or list into a standard dict."""
    normalized = {'heavy_adult': 0.0, 'normal_adult': 0.0, 'kid': 0.0}

    if isinstance(eaters_payload, dict):
        for key in normalized:
            normalized[key] = max(0.0, to_float(eaters_payload.get(key, 0)))
        return normalized

    if isinstance(eaters_payload, list):
        for entry in eaters_payload:
            if not isinstance(entry, dict):
                continue
            eater_type = entry.get('type')
            if eater_type in normalized:
                normalized[eater_type] += max(0.0, to_float(entry.get('count', 0)))

    return normalized


def get_meal_label(total_people):
    """Return a display label for current plan."""
    if total_people <= 1:
        return {'emoji': '🍽️', 'label': 'Solo', 'color': 'meal-solo'}
    if total_people <= 3:
        return {'emoji': '🏡', 'label': 'Family', 'color': 'meal-family'}
    return {'emoji': '🎉', 'label': 'Group', 'color': 'meal-group'}


def model_recipe_to_payload(recipe):
    """Normalize DB recipe model into payload used by frontend."""
    return {
        'name': recipe.name,
        'ingredients': recipe.get_ingredients(),
        'instructions': parse_json_if_needed(recipe.steps, []),
        'servings': to_float(recipe.servings, 1) or 1,
        'description': recipe.description or '',
    }


def normalize_recipe_payload(recipe_data, fallback_name):
    """Normalize recipe object from AI response into frontend shape."""
    if not isinstance(recipe_data, dict):
        return None
    return {
        'name': recipe_data.get('name') or fallback_name,
        'ingredients': recipe_data.get('ingredients') or [],
        'instructions': recipe_data.get('instructions') or [],
        'servings': to_float(recipe_data.get('servings', 1), 1) or 1,
        'description': recipe_data.get('description') or recipe_data.get('cooking_time', ''),
    }


def estimate_price_inr(ingredient_name, unit='kg'):
    """Estimate price for an ingredient in INR"""
    key = normalize_ingredient_name(ingredient_name)

    # Check inventory (DB or memory)
    item = get_inventory_item_snapshot(ingredient_name)
    if item and item.get('cost_per_unit', 0) > 0:
        return item['cost_per_unit'], item.get('unit', unit)
    
    # Default prices for common Indian ingredients
    default_prices = {
        'rice': (60, 'kg'),
        'basmati rice': (120, 'kg'),
        'wheat flour': (40, 'kg'),
        'chicken': (260, 'kg'),
        'mutton': (750, 'kg'),
        'oil': (150, 'liter'),
        'ghee': (700, 'kg'),
        'milk': (65, 'liter'),
        'onion': (40, 'kg'),
        'tomato': (40, 'kg'),
        'potato': (25, 'kg'),
        'ginger': (180, 'kg'),
        'garlic': (100, 'kg'),
        'turmeric': (100, 'kg'),
        'coriander': (80, 'kg'),
        'cumin': (150, 'kg'),
        'salt': (20, 'kg'),
        'sugar': (45, 'kg'),
        'butter': (400, 'kg'),
        'cream': (280, 'kg'),
        'paneer': (350, 'kg'),
        'egg': (8, 'piece'),
    }
    
    for keyword, (price, price_unit) in default_prices.items():
        if keyword in key:
            return price, price_unit
    
    # Default fallback
    return 100 if unit != 'piece' else 10, unit


def estimate_nutrition_per_100g(ingredient_name):
    """Estimate nutrition per 100g for an ingredient"""
    key = str(ingredient_name or '').lower()
    
    default_nutrition = {
        'rice': {'calories': 130, 'protein': 2.7, 'carbs': 28, 'fat': 0.3},
        'chicken': {'calories': 239, 'protein': 27, 'carbs': 0, 'fat': 14},
        'mutton': {'calories': 294, 'protein': 25, 'carbs': 0, 'fat': 21},
        'egg': {'calories': 155, 'protein': 13, 'carbs': 1.1, 'fat': 11},
        'milk': {'calories': 42, 'protein': 3.4, 'carbs': 5, 'fat': 1},
        'yoghurt': {'calories': 61, 'protein': 3.5, 'carbs': 4.7, 'fat': 3.3},
        'onion': {'calories': 40, 'protein': 1.1, 'carbs': 9, 'fat': 0.1},
        'tomato': {'calories': 18, 'protein': 0.9, 'carbs': 3.9, 'fat': 0.2},
        'potato': {'calories': 77, 'protein': 2, 'carbs': 17, 'fat': 0.1},
        'oil': {'calories': 884, 'protein': 0, 'carbs': 0, 'fat': 100},
        'ghee': {'calories': 897, 'protein': 0, 'carbs': 0, 'fat': 99.5},
    }
    
    for keyword, nutrition in default_nutrition.items():
        if keyword in key:
            return nutrition
    
    # Default fallback
    return {'calories': 100, 'protein': 5, 'carbs': 10, 'fat': 5}


def get_recipe_from_groq(dish_name, spice_level='medium', diet_type='none', allergies=''):
    """Get recipe from Groq AI"""
    if not GROQ_API_KEY:
        return None

    client = Groq(api_key=GROQ_API_KEY)

    diet_instruction = f"Make it {diet_type} friendly." if diet_type != 'none' else ""
    allergy_instruction = f"IMPORTANT: Exclude these allergens: {allergies}." if allergies else ""
    
    prompt = f"""Generate a recipe for "{dish_name}" with {spice_level} spice level. {diet_instruction} {allergy_instruction}
        
Return ONLY a JSON object with this exact structure (no other text):
{{
    "name": "{dish_name}",
    "ingredients": [
        {{"name": "ingredient name", "qty": 100, "unit": "g"}},
    ],
    "servings": 4,
    "cooking_time": "30 minutes",
    "instructions": ["step 1", "step 2", ...]
}}
"""

    try:
        response = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3,
            max_tokens=2000
        )
        
        content = response.choices[0].message.content.strip()
        json_match = re.search(r'\{[\s\S]*\}', content)
        
        if json_match:
            return json.loads(json_match.group())
    except Exception as e:
        print(f"Error with Groq API: {e}")
    
    return None


def build_fallback_recipe(dish_name, spice_level='medium'):
    """Return a minimal offline recipe when AI is unavailable."""
    base_name = str(dish_name or 'Home Style Meal').strip() or 'Home Style Meal'
    return {
        'name': base_name.title(),
        'ingredients': [
            {'name': 'oil', 'qty': 20, 'unit': 'ml'},
            {'name': 'onion', 'qty': 120, 'unit': 'g'},
            {'name': 'tomato', 'qty': 150, 'unit': 'g'},
            {'name': 'salt', 'qty': 5, 'unit': 'g'},
            {'name': 'turmeric', 'qty': 3, 'unit': 'g'},
            {'name': 'rice', 'qty': 250, 'unit': 'g'},
        ],
        'servings': 2,
        'instructions': [
            f"Heat oil in a pan and saute onion until soft. Keep spice at {spice_level} intensity.",
            'Add tomato, salt, and turmeric, then cook until the masala thickens.',
            f"Add your preferred main component for {base_name} and cook until tender.",
            'Simmer for 8-10 minutes, adjust seasoning, and serve hot with rice.',
        ],
        'description': 'Offline fallback recipe used because Groq was unavailable.',
    }


def scale_ingredients(ingredients, scale_factor):
    """Scale ingredient quantities"""
    scaled = []
    for ing in ingredients:
        scaled.append({
            **ing,
            'qty': ing.get('qty', 1) * scale_factor
        })
    return scaled


def calculate_nutrition(ingredients):
    """Calculate total nutrition from ingredients"""
    total = {'calories': 0, 'protein': 0, 'carbs': 0, 'fat': 0}
    
    for ing in ingredients:
        nutrition = estimate_nutrition_per_100g(ing.get('name', ''))
        qty_grams = ing.get('qty', 0)
        
        # Convert to grams if needed
        unit = ing.get('unit', 'g')
        if unit == 'kg':
            qty_grams *= 1000
        elif unit in ['l', 'liter', 'litre']:
            qty_grams *= 1000  # Approximate for liquids
        elif unit == 'ml':
            qty_grams *= 1  # Approximate
        
        if qty_grams > 0:
            factor = qty_grams / 100
            for key in total:
                total[key] += nutrition.get(key, 0) * factor
    
    return total


def calculate_cost(ingredients):
    """Calculate total cost from ingredients"""
    return calculate_cost_details(ingredients).get('total', 0.0)


def calculate_line_cost(qty, unit, rate, rate_unit):
    """Calculate line-item cost while handling common unit conversions."""
    qty = to_float(qty)
    rate = to_float(rate)
    unit = (unit or '').lower()
    rate_unit = (rate_unit or '').lower()

    if qty <= 0 or rate <= 0:
        return 0.0

    if unit == rate_unit:
        return qty * rate
    if unit == 'g' and rate_unit == 'kg':
        return (qty / 1000.0) * rate
    if unit == 'kg' and rate_unit == 'g':
        return (qty * 1000.0) * rate
    if unit in {'l', 'liter', 'litre'} and rate_unit in {'l', 'liter', 'litre'}:
        return qty * rate
    if unit == 'ml' and rate_unit in {'l', 'liter', 'litre'}:
        return (qty / 1000.0) * rate
    if unit in {'l', 'liter', 'litre'} and rate_unit == 'ml':
        return (qty * 1000.0) * rate
    if unit == 'piece' and rate_unit == 'piece':
        return qty * rate

    # Unknown unit combination, fallback to direct multiplication.
    return qty * rate


def calculate_cost_details(ingredients):
    """Calculate cost with line-item details expected by frontend."""
    breakdown = []
    total = 0.0

    for ing in ingredients:
        name = ing.get('name', '')
        qty = to_float(ing.get('qty', 0))
        unit = ing.get('unit', 'g')

        rate, rate_unit = estimate_price_inr(name, unit)
        line_cost = calculate_line_cost(qty, unit, rate, rate_unit)
        total += line_cost

        breakdown.append({
            'name': name,
            'qty': qty,
            'unit': unit,
            'rate': to_float(rate),
            'rate_unit': rate_unit,
            'cost': line_cost,
            'matched': True,
            'price_source': 'expected_market',
            'expected_rate': to_float(rate),
            'expected_rate_unit': rate_unit,
        })

    return {
        'currency': 'INR',
        'total': round(total, 2),
        'total_expected': round(total, 2),
        'unpriced_count': 0,
        'estimated_items_count': 0,
        'missing_db_count': 0,
        'breakdown': breakdown,
    }


def check_inventory(ingredients):
    """Check inventory availability for ingredients"""
    missing = []
    available = []
    
    for ing in ingredients:
        item = get_inventory_item_snapshot(ing.get('name', ''))
        
        qty_needed = to_float(ing.get('qty', 0))
        unit_needed = ing.get('unit', 'g')
        qty_available = to_float(item.get('quantity', 0)) if item else 0.0
        
        if not item or qty_available < qty_needed:
            qty_to_get = max(0.0, qty_needed - qty_available)
            price_rate, price_rate_unit = estimate_price_inr(ing.get('name', ''), unit_needed)
            missing.append({
                'name': ing.get('name', ''),
                'qty_needed': qty_needed,
                'qty_available': qty_available,
                'qty_to_buy': max(0, qty_to_get),
                'unit': unit_needed,
                'price_estimate': calculate_line_cost(qty_to_get, unit_needed, price_rate, price_rate_unit)
            })
        else:
            available.append({
                'name': ing.get('name', ''),
                'qty': qty_available,
                'unit': item.get('unit', unit_needed)
            })
    
    return available, missing


# ============== FLASK ROUTES ==============

@app.route('/')
def home():
    """Serve the main page"""
    return render_template('index.html')


@app.route('/dashboard')
def dashboard():
    """Serve the dashboard"""
    return render_template('dashboard.html')


@app.route('/api/dashboard', methods=['GET'])
def api_dashboard():
    """Get dashboard data"""
    try:
        weekly_log = list(MEMORY_WEEKLY_LOG)
        usage_log = list(MEMORY_INGREDIENT_USAGE_LOG)

        # Fallback to DB logs when memory is empty.
        if db_enabled() and not weekly_log:
            try:
                meals = Meal.query.order_by(Meal.meal_date.desc()).limit(50).all()
                for meal in meals:
                    ingredients = meal.recipe.get_ingredients() if meal.recipe else []
                    scaled = scale_ingredients(
                        ingredients,
                        to_float(meal.servings, 1) / max(to_float(meal.recipe.servings if meal.recipe else 1, 1), 1)
                    )
                    nutrition = calculate_nutrition(scaled)
                    estimated_cost = calculate_cost(scaled)

                    weekly_log.append({
                        'dish': meal.recipe.name if meal.recipe else 'Meal',
                        'people': to_float(meal.servings, 1),
                        'cost': to_float(meal.cost_actual, estimated_cost),
                        'calories': to_float(nutrition.get('calories', 0)),
                        'date': meal.meal_date.isoformat() if meal.meal_date else datetime.utcnow().isoformat(),
                    })

                    for ing in scaled:
                        usage_log.append({
                            'ingredient': normalize_ingredient_name(ing.get('name', '')),
                            'quantity': to_float(ing.get('qty', 0)),
                            'unit': ing.get('unit', 'g'),
                            'date': meal.meal_date.isoformat() if meal.meal_date else datetime.utcnow().isoformat(),
                        })
            except SQLAlchemyError:
                pass
            except Exception:
                pass

        total_meals = len(weekly_log)
        total_spend = sum(to_float(item.get('cost', 0)) for item in weekly_log)
        avg_cost = (total_spend / total_meals) if total_meals else 0.0
        avg_calories = (
            sum(to_float(item.get('calories', 0)) for item in weekly_log) / total_meals
            if total_meals else 0.0
        )

        # Build 7-day trend.
        today = datetime.utcnow().date()
        day_labels = []
        spend_values = []
        calorie_values = []
        for offset in range(6, -1, -1):
            day = today - timedelta(days=offset)
            day_key = day.isoformat()
            day_labels.append(day.strftime('%d %b'))
            day_items = [item for item in weekly_log if str(item.get('date', '')).startswith(day_key)]
            spend_values.append(round(sum(to_float(item.get('cost', 0)) for item in day_items), 2))
            calorie_values.append(round(sum(to_float(item.get('calories', 0)) for item in day_items), 2))

        # Latest macro split approximation from most recent meal ingredients.
        latest_nutrition = {'protein': 0.0, 'carbs': 0.0, 'fat': 0.0}
        if weekly_log:
            latest = weekly_log[-1]
            latest_nutrition = {
                'protein': to_float(latest.get('protein', 0)),
                'carbs': to_float(latest.get('carbs', 0)),
                'fat': to_float(latest.get('fat', 0)),
            }

        # Ingredient usage summary.
        usage_totals = {}
        for row in usage_log:
            ingredient = str(row.get('ingredient') or '').strip()
            if not ingredient:
                continue
            usage_totals[ingredient] = usage_totals.get(ingredient, 0.0) + to_float(row.get('quantity', 0))

        top_ingredients = [
            {'name': name, 'quantity': round(quantity, 2)}
            for name, quantity in sorted(usage_totals.items(), key=lambda x: x[1], reverse=True)[:5]
        ]

        stock_items_count = len(MEMORY_STOCK)
        priced_ingredients = sum(1 for item in MEMORY_STOCK.values() if to_float(item.get('cost_per_unit', 0)) > 0)

        budget_target = 15000.0
        budget_spent = total_spend
        budget_remaining = max(0.0, budget_target - budget_spent)
        budget_progress_pct = min(100.0, (budget_spent / budget_target) * 100.0) if budget_target > 0 else 0.0

        recent_dishes = [
            {
                'name': row.get('dish', 'Meal'),
                'date': str(row.get('date', ''))[:10],
                'cost': to_float(row.get('cost', 0)),
            }
            for row in weekly_log[-8:]
        ]

        return jsonify({
            'kpis': {
                'total_meals': total_meals,
                'total_spend': round(total_spend, 2),
                'avg_cost': round(avg_cost, 2),
                'avg_calories': round(avg_calories, 2),
                'stock_items': stock_items_count,
                'priced_ingredients': priced_ingredients,
            },
            'spend_trend': {
                'labels': day_labels,
                'values': spend_values,
            },
            'calorie_trend': {
                'labels': day_labels,
                'values': calorie_values,
            },
            'macro_split': latest_nutrition,
            'budget': {
                'target': budget_target,
                'spent': round(budget_spent, 2),
                'remaining': round(budget_remaining, 2),
                'progress_pct': round(budget_progress_pct, 2),
            },
            'top_ingredients': top_ingredients,
            'recent_dishes': recent_dishes,
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/plan', methods=['POST'])
def api_plan():
    """Generate a meal plan"""
    try:
        data = request.get_json() or {}
        dish_name = str(data.get('dish_name') or data.get('dish') or '').strip()
        if not dish_name:
            return jsonify({'error': 'Dish name is required'}), 400

        spice_level = str(data.get('spice_level', 'medium') or 'medium').lower()
        eaters = parse_eaters_payload(data.get('eaters', {}))
        weighted_people = sum(
            to_float(eaters.get(eater_type, 0)) * APPETITE_FACTORS.get(eater_type, 1.0)
            for eater_type in APPETITE_FACTORS
        )
        total_people = weighted_people if weighted_people > 0 else 1.0

        # Prefer payload diet/allergy values from frontend.
        diet_type = str(data.get('diet_type') or 'none')
        allergies = str(data.get('allergies') or '').strip()
        username = str(data.get('username') or '').strip()

        # Optional user profile enrichment.
        if username and (not allergies or diet_type in {'', 'none'}):
            memory_user = next(
                (u for u in MEMORY_USERS if u.get('Username', '').lower() == username.lower()),
                None
            )
            if memory_user:
                allergies = allergies or memory_user.get('Allergies', '')
                diet_type = diet_type if diet_type not in {'', 'none'} else memory_user.get('Diet_Type', 'none')

        cache_key = dish_name.lower()
        recipe_payload = MEMORY_RECIPE_CACHE.get(cache_key)
        source = 'cache' if recipe_payload else 'ai'

        # Optional DB-backed cache lookup.
        if not recipe_payload and db_enabled():
            try:
                cached = CachedRecipe.query.filter_by(search_query=cache_key).first()
                if cached and cached.recipe:
                    recipe_payload = model_recipe_to_payload(cached.recipe)
                    source = 'cache'
            except SQLAlchemyError:
                pass
            except Exception:
                pass

        # Optional DB-backed fuzzy lookup.
        if not recipe_payload and db_enabled():
            try:
                recipe = Recipe.query.filter(Recipe.name.ilike(f'%{dish_name}%')).first()
                if recipe:
                    recipe_payload = model_recipe_to_payload(recipe)
                    source = 'database'
            except SQLAlchemyError:
                pass
            except Exception:
                pass

        # AI generation fallback.
        if not recipe_payload:
            recipe_data = get_recipe_from_groq(dish_name, spice_level, diet_type, allergies)
            recipe_payload = normalize_recipe_payload(recipe_data, dish_name)

            if not recipe_payload:
                recipe_payload = normalize_recipe_payload(
                    build_fallback_recipe(dish_name, spice_level),
                    dish_name
                )
                source = 'ai'

            MEMORY_RECIPE_CACHE[cache_key] = recipe_payload
            source = source or 'ai'

            # Best-effort DB persistence.
            if db_enabled():
                try:
                    persisted = Recipe(
                        name=recipe_payload.get('name', dish_name),
                        description=recipe_payload.get('description', ''),
                        ingredients=json.dumps(recipe_payload.get('ingredients', [])),
                        steps=json.dumps(recipe_payload.get('instructions', [])),
                        servings=int(max(1, round(to_float(recipe_payload.get('servings', 1), 1)))),
                        is_custom=True,
                        source='ai',
                    )
                    db.session.add(persisted)
                    db.session.commit()

                    cache_entry = CachedRecipe(search_query=cache_key, recipe_id=persisted.id)
                    db.session.add(cache_entry)
                    db.session.commit()
                except SQLAlchemyError:
                    db.session.rollback()
                except Exception:
                    db.session.rollback()

        base_servings = to_float(recipe_payload.get('servings', 1), 1) or 1
        scale_factor = total_people / base_servings

        ingredients = scale_ingredients(recipe_payload.get('ingredients', []), scale_factor)
        steps = [
            str(step).strip()
            for step in recipe_payload.get('instructions', [])
            if str(step).strip()
        ]
        nutrition = calculate_nutrition(ingredients)
        cost = calculate_cost_details(ingredients)
        available, missing = check_inventory(ingredients)

        grocery_list = []
        for item in missing:
            qty_to_buy = to_float(item.get('qty_to_buy', 0))
            if qty_to_buy <= 0:
                continue
            grocery_list.append({
                'name': item.get('name', ''),
                'qty': qty_to_buy,
                'unit': item.get('unit', 'g'),
                'status': 'missing' if to_float(item.get('qty_available', 0)) <= 0 else 'low',
            })

        return jsonify({
            'meal_id': None,
            'dish': recipe_payload.get('name', dish_name),
            'recipe_name': recipe_payload.get('name', dish_name),
            'source': source,
            'servings': round(total_people, 2),
            'meal_label': get_meal_label(total_people),
            'ingredients': ingredients,
            'steps': steps,
            'description': recipe_payload.get('description', f'AI generated recipe for {dish_name}'),
            'tags': [tag for tag in [spice_level, diet_type, source] if tag and tag != 'none'],
            'nutrition': nutrition,
            'cost': cost,
            'grocery_list': grocery_list,
            'available': available,
            'missing': missing,
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/search', methods=['GET'])
def api_search():
    """Search for recipes"""
    try:
        query = request.args.get('q', '')
        
        if not query:
            return jsonify([])
        
        results = []

        if db_enabled():
            try:
                recipes = Recipe.query.filter(Recipe.name.ilike(f'%{query}%')).limit(10).all()
                results = [{
                    'id': r.id,
                    'name': r.name,
                    'source': r.source
                } for r in recipes]
            except SQLAlchemyError:
                results = []
            except Exception:
                results = []

        if not results:
            q = query.lower()
            for index, recipe in enumerate(MEMORY_RECIPE_CACHE.values(), start=1):
                recipe_name = str(recipe.get('name', ''))
                if q in recipe_name.lower():
                    results.append({'id': index, 'name': recipe_name, 'source': 'cache'})
                if len(results) >= 10:
                    break

        return jsonify(results)
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/stock', methods=['GET', 'POST'])
def api_stock():
    """Get or update stock"""
    try:
        if request.method == 'GET':
            stock_map = {}

            if db_enabled():
                try:
                    items = InventoryItem.query.all()
                    for item in items:
                        stock_map[item.item_name] = {
                            'quantity': to_float(item.quantity),
                            'unit': item.unit,
                            'cost_per_unit': to_float(item.cost_per_unit),
                        }
                except SQLAlchemyError:
                    pass
                except Exception:
                    pass

            if not stock_map:
                stock_map = {
                    name: {
                        'quantity': to_float(item.get('quantity', 0)),
                        'unit': item.get('unit', 'kg'),
                        'cost_per_unit': to_float(item.get('cost_per_unit', 0)),
                    }
                    for name, item in MEMORY_STOCK.items()
                }

            return jsonify(stock_map)
        
        else:  # POST
            data = request.get_json() or {}
            name = data.get('name')
            if not name:
                return jsonify({'error': 'name is required'}), 400

            upsert_inventory_item(
                item_name=name,
                quantity=data.get('quantity', data.get('qty', 0)),
                unit=data.get('unit', 'kg'),
                cost_per_unit=data.get('cost_per_unit', data.get('cost', 0)),
            )

            return jsonify({'success': True})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/stock/update', methods=['POST'])
def api_stock_update():
    """Bulk update stock rows (frontend table save)."""
    try:
        data = request.get_json() or {}
        updates = data.get('updates', [])

        for update in updates:
            if not isinstance(update, dict):
                continue
            name = update.get('name')
            if not str(name or '').strip():
                continue
            upsert_inventory_item(
                item_name=name,
                quantity=update.get('qty', update.get('quantity', 0)),
                unit=update.get('unit', 'kg'),
                cost_per_unit=update.get('cost_per_unit', update.get('cost', 0)),
            )

        return jsonify({'success': True, 'updated': len(updates)})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/log_meal', methods=['POST'])
def api_log_meal():
    """Log a cooked meal and update inventory"""
    try:
        data = request.get_json() or {}
        meal_id = data.get('meal_id')

        # Legacy DB flow (meal_id based).
        if meal_id and db_enabled():
            try:
                meal = Meal.query.get(meal_id)
                if meal:
                    meal.was_cooked = True
                    ingredients = meal.recipe.get_ingredients()
                    scaled = scale_ingredients(ingredients, meal.servings / max(meal.recipe.servings, 1))

                    for ing in scaled:
                        item = InventoryItem.query.filter_by(
                            item_name=normalize_ingredient_name(ing.get('name', ''))
                        ).first()
                        if item:
                            item.quantity = max(0.0, to_float(item.quantity) - to_float(ing.get('qty', 0)))
                            item.last_updated = datetime.utcnow()

                    nutrition = calculate_nutrition(scaled)
                    nutrition_log = NutritionLog(
                        meal_id=meal_id,
                        calories=nutrition['calories'],
                        protein=nutrition['protein'],
                        carbs=nutrition['carbs'],
                        fat=nutrition['fat']
                    )
                    db.session.add(nutrition_log)
                    db.session.commit()
                    return jsonify({'success': True})
            except SQLAlchemyError:
                db.session.rollback()
            except Exception:
                db.session.rollback()

        # Frontend flow (dish + ingredients payload).
        dish_name = str(data.get('dish') or data.get('dish_name') or 'Untitled Meal')
        people = to_float(data.get('people', 1), 1)
        cost = to_float(data.get('cost', 0))
        calories = to_float(data.get('calories', 0))
        ingredients = data.get('ingredients', []) if isinstance(data.get('ingredients', []), list) else []
        nutrition = calculate_nutrition(ingredients)

        now_iso = datetime.utcnow().isoformat()
        MEMORY_WEEKLY_LOG.append({
            'dish': dish_name,
            'people': people,
            'cost': cost,
            'calories': calories or to_float(nutrition.get('calories', 0)),
            'protein': to_float(nutrition.get('protein', 0)),
            'carbs': to_float(nutrition.get('carbs', 0)),
            'fat': to_float(nutrition.get('fat', 0)),
            'date': now_iso,
        })

        for ing in ingredients:
            name = normalize_ingredient_name(ing.get('name', ''))
            qty = to_float(ing.get('qty', 0))
            unit = ing.get('unit', 'g')
            if not name:
                continue

            MEMORY_INGREDIENT_USAGE_LOG.append({
                'ingredient': name,
                'quantity': qty,
                'unit': unit,
                'date': now_iso,
            })

            if name in MEMORY_STOCK:
                MEMORY_STOCK[name]['quantity'] = max(0.0, to_float(MEMORY_STOCK[name].get('quantity', 0)) - qty)

            if db_enabled():
                try:
                    db_item = InventoryItem.query.filter_by(item_name=name).first()
                    if db_item:
                        db_item.quantity = max(0.0, to_float(db_item.quantity) - qty)
                        db_item.last_updated = datetime.utcnow()
                        db.session.commit()
                except SQLAlchemyError:
                    db.session.rollback()
                except Exception:
                    db.session.rollback()

        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/users', methods=['GET', 'POST'])
def api_users():
    """Get or create users"""
    try:
        if request.method == 'GET':
            users_payload = []

            if db_enabled():
                try:
                    users = User.query.all()
                    users_payload = [{
                        'Username': u.name,
                        'Diet_Type': u.diet_type,
                        'Allergies': ', '.join(u.get_allergies()),
                        'Appetite_Level': u.appetite_level,
                    } for u in users]
                except SQLAlchemyError:
                    users_payload = []
                except Exception:
                    users_payload = []

            if not users_payload:
                users_payload = [dict(user) for user in MEMORY_USERS]

            return jsonify(users_payload)
        
        else:  # POST
            data = request.get_json() or {}
            username = data.get('name') or data.get('username') or data.get('Username')
            if not str(username or '').strip():
                return jsonify({'error': 'username is required'}), 400

            allergies_value = data.get('allergies', '')
            if isinstance(allergies_value, list):
                allergies_value = ', '.join(str(x).strip() for x in allergies_value if str(x).strip())

            upsert_user_profile(
                username=username,
                diet_type=data.get('diet_type', data.get('Diet_Type', 'none')),
                allergies=allergies_value,
            )

            return jsonify({'success': True})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/users/update', methods=['POST'])
def api_users_update():
    """Update a user profile from planner form."""
    try:
        data = request.get_json() or {}
        username = data.get('username') or data.get('name')
        if not str(username or '').strip():
            return jsonify({'error': 'username is required'}), 400

        upsert_user_profile(
            username=username,
            diet_type=data.get('diet_type', 'none'),
            allergies=data.get('allergies', ''),
        )

        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/grocery', methods=['GET'])
def api_grocery():
    """Get grocery list"""
    try:
        groceries = []
        if db_enabled():
            try:
                groceries = GroceryList.query.filter_by(is_purchased=False).all()
            except SQLAlchemyError:
                groceries = []
            except Exception:
                groceries = []

        return jsonify([{
            'id': g.id,
            'item_name': g.item_name,
            'quantity_needed': g.quantity_needed,
            'unit': g.unit,
            'quantity_available': g.quantity_available,
            'quantity_to_buy': g.quantity_to_buy,
            'estimated_cost': g.estimated_cost
        } for g in groceries])
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/analytics', methods=['GET'])
def api_analytics():
    """Get analytics data"""
    try:
        weekly_log = list(MEMORY_WEEKLY_LOG)
        ingredient_usage_log = list(MEMORY_INGREDIENT_USAGE_LOG)
        user_nutrition = []

        if db_enabled():
            try:
                # Optional nutrition summary for dashboard compatibility.
                rows = db.session.query(
                    User.name,
                    db.func.sum(NutritionLog.calories),
                    db.func.sum(NutritionLog.protein),
                    db.func.sum(NutritionLog.carbs),
                    db.func.sum(NutritionLog.fat)
                ).join(Meal).join(NutritionLog).group_by(User.id).all()

                user_nutrition = [{
                    'user': row[0],
                    'calories': float(row[1] or 0),
                    'protein': float(row[2] or 0),
                    'carbs': float(row[3] or 0),
                    'fat': float(row[4] or 0)
                } for row in rows]
            except SQLAlchemyError:
                user_nutrition = []
            except Exception:
                user_nutrition = []

        return jsonify({
            'weekly_log': weekly_log,
            'ingredient_usage_log': ingredient_usage_log,
            'user_nutrition': user_nutrition,
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500


# ============== DATABASE INITIALIZATION ==============

def initialize_db():
    """Initialize the database"""
    with app.app_context():
        if not db_enabled():
            print("PAKANA is running in Groq-only mode (PAKANA_GROQ_ONLY enabled)")
            return

        try:
            db.create_all()

            # Add default data if empty
            if User.query.count() == 0:
                users = [
                    User(name='Mom', diet_type='normal', appetite_level='normal_adult'),
                    User(name='Dad', diet_type='normal', appetite_level='heavy_adult'),
                    User(name='Kid', diet_type='normal', appetite_level='kid'),
                ]
                for user in users:
                    db.session.add(user)

                items = [
                    InventoryItem(item_name='rice', quantity=5, unit='kg', cost_per_unit=60),
                    InventoryItem(item_name='chicken', quantity=2, unit='kg', cost_per_unit=260),
                    InventoryItem(item_name='onion', quantity=2, unit='kg', cost_per_unit=40),
                    InventoryItem(item_name='tomato', quantity=1.5, unit='kg', cost_per_unit=40),
                    InventoryItem(item_name='oil', quantity=2, unit='liter', cost_per_unit=150),
                ]
                for item in items:
                    db.session.add(item)

                db.session.commit()
                print("Database initialized with default data")
        except SQLAlchemyError:
            db.session.rollback()
            print("Database unavailable - continuing with in-memory fallback")
        except Exception:
            db.session.rollback()
            print("Database unavailable - continuing with in-memory fallback")


# ============== MAIN ==============

if __name__ == '__main__':
    with app.app_context():
        initialize_db()
    
    app.run(debug=True, host='0.0.0.0', port=5000)
