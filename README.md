# PAKANA - AI-Powered Smart Cooking Assistant 🍳

**PAKANA** (Plan, Analyze, Kook, And Nutrition Assessment) is a comprehensive cooking planning system that combines the power of Generative AI (Groq) with the reliability of local data management (Excel).

## 🌟 Project Overview

This project was built to replace a manual Excel-based planner with a modern Web Application.
-   **Old Way:** Manual entry in Excel, VBA macros, hard to use on mobile.
-   **New Way:** Slick Web Interface, AI Auto-generation, Auto-Inventory Sync.

## 🚀 Key Features

### 1. Smart Recipe Search Engine 🧠
When you request a meal (e.g., "Chicken Curry"), the system intelligently searches in this order:
1.  **Cache**: Checks if you've cooked this before (uses existing AI recipe).
2.  **Database**: Checks your local CSV collection (`recipes.csv`).
3.  **AI Generation**: If not found, calls **Groq AI (Llama 3)** to generate a custom recipe instantly, including ingredients, steps, and nutrition.

### 2. Live Inventory Management 📦
-   **View Stock**: See exactly what's in your kitchen (`Kitchen_Stock` sheet).
-   **Auto-Deduct**: When you click **"Cook This!"**, the app automatically subtracts the ingredients from your stock.
-   **Grocery List**: Automatically identifies missing items.

### 3. User Profiles & Allergies 👤
-   Create profiles for family members (e.g., "Dad", "Mom", "Kid").
-   **Auto-Filter**: Selecting a user automatically loads their **Allergies** and **Diet Type** (e.g., Keto, Vegan).
-   The AI adapts the recipe to these constraints!

### 4. Excel-Based Analytics 📊
All data is saved to `PAKANA_Data.xlsx`. The system uses **Formal Excel Tables**, allowing you to create:
-   **Pivot Tables**: Drag-and-drop analysis of your costs, calories, and favorite meals.
-   **Expense Tracking**: See exactly how much you spent on food this week.

---

## � System Architecture (How it Works)

### 1. The Brain: `app.py` (Python/Flask)
This is the backend server.
-   **API Endpoints**:
    -   `/api/plan`: Receives dish name, user profile -> Returns Recipe + Nutrition + Cost.
    -   `/api/log_meal`: Saves cooking history -> Updates Stock.
    -   `/api/stock`: Manages inventory.
-   **Logic**:
    -   `calculate_nutrition()`: Sums up calories/protein from the `Nutrition_DB` sheet.
    -   `calculate_cost()`: Estimates price using the `Cost_Table` sheet.
    -   `save_session_data_to_excel()`: Writes all data to Excel tables for inspection.

### 2. The Face: `templates/index.html` & `static/app.js`
-   **Design**: Modern "Glassmorphism" UI with dark mode components.
-   **Interactivity**: JavaScript handles all button clicks, dropdowns, and data fetching without reloading the page.

### 3. The Memory: `data/PAKANA_Data.xlsx`
This single Excel file holds EVERYTHING. It has specific sheets:
-   **Kitchen_Stock**: Current inventory.
-   **User_Profiles**: Users and their dietary needs.
-   **Weekly_Log**: History of cooked meals.
-   **Nutrition_DB**: A learning database of ingredients (grows as AI finds new foods).
-   **Cost_Table**: Price reference for ingredients.
-   **Recipe_Database**: Saves every AI recipe so you don't need to generate it again.

---

## 🛠️ Installation & Sharing

This project is **100% Portable**. You can zip it and run it on any Windows PC.

### Prerequisites
-   Install [Python](https://www.python.org/downloads/).

### Setup (First Time)
1.  Open text terminal in the project folder.
2.  Install dependencies:
    ```bash
    pip install -r requirements.txt
    ```
    *(This installs Flask, Pandas, OpenPyXL, and Groq)*

### Running the App
1.  Run the server:
    ```bash
    python app.py
    ```
2.  Open your browser to: `http://localhost:5000`

---

## 📖 User Guide

1.  **Select Profile**: Choose who is cooking/eating (loads allergies).
2.  **Check Stock**: Look at the "Inventory" section to see what you have. (Add items if you went shopping!).
3.  **Plan Meal**:
    -   Enter Dish Name.
    -   Select Eaters (Adults/Kids).
    -   Click **"Generate Plan"**.
4.  **Review**:
    -   See the Cost estimate and Nutrition.
    -   Check the Grocery List for missing items.
5.  **Cook**:
    -   Click **"Cook This!"**.
    -   The app logs the meal to Excel and **removes ingredients from your stock**.

Enjoy your smart kitchen! 👨‍🍳
