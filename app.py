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


def estimate_price_inr(ingredient_name, unit='kg'):
    """Estimate price for an ingredient in INR"""
    key = str(ingredient_name or '').lower()
    
    # Check if item exists in inventory
    item = InventoryItem.query.filter_by(item_name=ingredient_name).first()
    if item:
        return item.cost_per_unit, item.unit
    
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
    total_cost = 0
    
    for ing in ingredients:
        price, price_unit = estimate_price_inr(ing.get('name', ''), ing.get('unit', 'kg'))
        qty = ing.get('qty', 0)
        unit = ing.get('unit', 'kg')
        
        # Convert to base unit for cost calculation
        if unit == 'kg' and price_unit == 'kg':
            total_cost += qty * price
        elif unit == 'g' and price_unit == 'kg':
            total_cost += (qty / 1000) * price
        elif unit in ['l', 'liter'] and price_unit == 'liter':
            total_cost += qty * price
        elif unit == 'ml' and price_unit == 'liter':
            total_cost += (qty / 1000) * price
        elif unit == 'piece' and price_unit == 'piece':
            total_cost += qty * price
    
    return total_cost


def check_inventory(ingredients):
    """Check inventory availability for ingredients"""
    missing = []
    available = []
    
    for ing in ingredients:
        item = InventoryItem.query.filter_by(
            item_name=normalize_ingredient_name(ing.get('name', ''))
        ).first()
        
        qty_needed = ing.get('qty', 0)
        unit_needed = ing.get('unit', 'g')
        
        if not item or item.quantity < qty_needed:
            qty_to_get = qty_needed - (item.quantity if item else 0)
            missing.append({
                'name': ing.get('name', ''),
                'qty_needed': qty_needed,
                'qty_available': item.quantity if item else 0,
                'qty_to_buy': max(0, qty_to_get),
                'unit': unit_needed,
                'price_estimate': estimate_price_inr(ing.get('name', ''), unit_needed)[0] * qty_to_get
            })
        else:
            available.append({
                'name': ing.get('name', ''),
                'qty': item.quantity,
                'unit': item.unit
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
        # Get user count
        user_count = User.query.count()
        
        # Get recent meals
        recent_meals = Meal.query.order_by(Meal.meal_date.desc()).limit(10).all()
        
        # Calculate total nutrition
        total_nutrition = db.session.query(
            db.func.sum(NutritionLog.calories),
            db.func.sum(NutritionLog.protein),
            db.func.sum(NutritionLog.carbs),
            db.func.sum(NutritionLog.fat)
        ).first()
        
        return jsonify({
            'users': user_count,
            'recent_meals': [{
                'id': m.id,
                'recipe': m.recipe.name,
                'user': m.user.name,
                'date': m.meal_date.isoformat(),
                'servings': m.servings
            } for m in recent_meals],
            'total_nutrition': {
                'calories': float(total_nutrition[0] or 0),
                'protein': float(total_nutrition[1] or 0),
                'carbs': float(total_nutrition[2] or 0),
                'fat': float(total_nutrition[3] or 0)
            }
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/plan', methods=['POST'])
def api_plan():
    """Generate a meal plan"""
    try:
        data = request.get_json()
        dish_name = data.get('dish_name', '')
        user_id = data.get('user_id')
        eaters = data.get('eaters', {})
        spice_level = data.get('spice_level', 'medium')
        
        # Get user details
        user = User.query.get(user_id) if user_id else None
        diet_type = user.diet_type if user else 'none'
        allergies = ','.join(user.get_allergies()) if user else ''
        
        # Check cache first
        cached = CachedRecipe.query.filter_by(query=dish_name.lower()).first()
        
        if cached:
            recipe = cached.recipe
            source = 'cache'
        else:
            # Search in database
            recipe = Recipe.query.filter(Recipe.name.ilike(f'%{dish_name}%')).first()
            
            if recipe:
                source = 'database'
            else:
                # Get from AI
                recipe_data = get_recipe_from_groq(dish_name, spice_level, diet_type, allergies)
                
                if not recipe_data:
                    return jsonify({'error': 'Could not generate recipe'}), 400
                
                # Save recipe to database
                recipe = Recipe(
                    name=recipe_data.get('name', dish_name),
                    description=recipe_data.get('cooking_time', ''),
                    ingredients=json.dumps(recipe_data.get('ingredients', [])),
                    steps=json.dumps(recipe_data.get('instructions', [])),
                    servings=recipe_data.get('servings', 4),
                    is_custom=True,
                    source='ai'
                )
                db.session.add(recipe)
                db.session.commit()
                
                # Cache it
                cache_entry = CachedRecipe(query=dish_name.lower(), recipe_id=recipe.id)
                db.session.add(cache_entry)
                db.session.commit()
                
                source = 'ai'
        
        # Scale recipe based on eaters
        total_people = sum(eaters.values())
        scale_factor = max(total_people, 1) / recipe.servings
        
        ingredients = scale_ingredients(recipe.get_ingredients(), scale_factor)
        nutrition = calculate_nutrition(ingredients)
        cost = calculate_cost(ingredients)
        available, missing = check_inventory(ingredients)
        
        # Create meal entry
        meal = Meal(
            user_id=user_id,
            recipe_id=recipe.id,
            servings=int(total_people)
        )
        db.session.add(meal)
        db.session.commit()
        
        return jsonify({
            'meal_id': meal.id,
            'recipe_name': recipe.name,
            'source': source,
            'ingredients': ingredients,
            'nutrition': nutrition,
            'cost': cost,
            'available': available,
            'missing': missing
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
        
        recipes = Recipe.query.filter(Recipe.name.ilike(f'%{query}%')).limit(10).all()
        
        return jsonify([{
            'id': r.id,
            'name': r.name,
            'source': r.source
        } for r in recipes])
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/stock', methods=['GET', 'POST'])
def api_stock():
    """Get or update stock"""
    try:
        if request.method == 'GET':
            items = InventoryItem.query.all()
            return jsonify([{
                'id': item.id,
                'name': item.item_name,
                'quantity': item.quantity,
                'unit': item.unit,
                'category': item.category,
                'cost_per_unit': item.cost_per_unit
            } for item in items])
        
        else:  # POST
            data = request.get_json()
            item = InventoryItem.query.filter_by(item_name=data['name']).first()
            
            if item:
                item.quantity = data.get('quantity', item.quantity)
                item.unit = data.get('unit', item.unit)
                item.cost_per_unit = data.get('cost_per_unit', item.cost_per_unit)
            else:
                item = InventoryItem(
                    item_name=data['name'],
                    quantity=data.get('quantity', 0),
                    unit=data.get('unit', 'kg'),
                    cost_per_unit=data.get('cost_per_unit', 0)
                )
                db.session.add(item)
            
            db.session.commit()
            return jsonify({'success': True})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/log_meal', methods=['POST'])
def api_log_meal():
    """Log a cooked meal and update inventory"""
    try:
        data = request.get_json()
        meal_id = data.get('meal_id')
        
        meal = Meal.query.get(meal_id)
        if not meal:
            return jsonify({'error': 'Meal not found'}), 404
        
        # Mark as cooked
        meal.was_cooked = True
        
        # Deduct ingredients from inventory
        ingredients = meal.recipe.get_ingredients()
        scaled = scale_ingredients(ingredients, meal.servings / meal.recipe.servings)
        
        for ing in scaled:
            item = InventoryItem.query.filter_by(
                item_name=normalize_ingredient_name(ing.get('name', ''))
            ).first()
            
            if item:
                item.quantity -= ing.get('qty', 0)
                item.last_updated = datetime.utcnow()
        
        # Log nutrition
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
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/users', methods=['GET', 'POST'])
def api_users():
    """Get or create users"""
    try:
        if request.method == 'GET':
            users = User.query.all()
            return jsonify([{
                'id': u.id,
                'name': u.name,
                'diet_type': u.diet_type,
                'allergies': u.get_allergies(),
                'appetite_level': u.appetite_level
            } for u in users])
        
        else:  # POST
            data = request.get_json()
            user = User(
                name=data['name'],
                diet_type=data.get('diet_type', 'normal'),
                appetite_level=data.get('appetite_level', 'normal_adult')
            )
            user.set_allergies(data.get('allergies', []))
            db.session.add(user)
            db.session.commit()
            
            return jsonify({'id': user.id, 'success': True})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/grocery', methods=['GET'])
def api_grocery():
    """Get grocery list"""
    try:
        groceries = GroceryList.query.filter_by(is_purchased=False).all()
        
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
        # Total nutrition per user
        user_nutrition = db.session.query(
            User.name,
            db.func.sum(NutritionLog.calories),
            db.func.sum(NutritionLog.protein),
            db.func.sum(NutritionLog.carbs),
            db.func.sum(NutritionLog.fat)
        ).join(Meal).join(NutritionLog).group_by(User.id).all()
        
        return jsonify({
            'user_nutrition': [{
                'user': row[0],
                'calories': float(row[1] or 0),
                'protein': float(row[2] or 0),
                'carbs': float(row[3] or 0),
                'fat': float(row[4] or 0)
            } for row in user_nutrition]
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500


# ============== DATABASE INITIALIZATION ==============

def initialize_db():
    """Initialize the database"""
    with app.app_context():
        db.create_all()
        
        # Add default data if empty
        if User.query.count() == 0:
            # Create default users
            users = [
                User(name='Mom', diet_type='normal', appetite_level='normal_adult'),
                User(name='Dad', diet_type='normal', appetite_level='heavy_adult'),
                User(name='Kid', diet_type='normal', appetite_level='kid'),
            ]
            for user in users:
                db.session.add(user)
            
            # Create default inventory items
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


# ============== MAIN ==============

if __name__ == '__main__':
    with app.app_context():
        initialize_db()
    
    app.run(debug=True, host='0.0.0.0', port=5000)
