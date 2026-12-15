-- Schemat bazy danych Obiadex (7 tabel)
-- Język: SQL (DDL) — dialekt SQLite (kompatybilny w 99% z PostgreSQL)

PRAGMA foreign_keys = ON;

-- 1. Restauracje (3 lokale w jednym mieście + dane pod OpenStreetMap i edytor wyglądu)
CREATE TABLE IF NOT EXISTS restaurants (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    address TEXT NOT NULL,
    latitude REAL NOT NULL,
    longitude REAL NOT NULL,
    is_promoted INTEGER NOT NULL DEFAULT 0, -- 0 = zwykła, 1 = wyróżniona na mapie (krok 82)
    theme_color TEXT DEFAULT '#1e223bff',     -- edytor wyglądu (krok 55)
    logo_url TEXT
);

-- 2. Pozycje w menu (powiązane 1:N z restauracją)
CREATE TABLE IF NOT EXISTS menu_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    restaurant_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    category TEXT NOT NULL,                 -- np. pizza, burger, napój, deser
    price REAL NOT NULL CHECK (price >= 0), -- cena sprzedaży
    cost REAL NOT NULL CHECK (cost >= 0),   -- koszt wytworzenia (do marży w Macierzy BCG - krok 71)
    is_available INTEGER NOT NULL DEFAULT 1,
    FOREIGN KEY (restaurant_id) REFERENCES restaurants(id) ON DELETE CASCADE
);

-- 3. Klienci / Goście (identyfikowani przez anonimowe UUID z localStorage)
CREATE TABLE IF NOT EXISTS customers (
    id TEXT PRIMARY KEY,                    -- UUID generowane po stronie klienta / Fakera
    age INTEGER CHECK (age BETWEEN 10 AND 120),
    gender TEXT CHECK (gender IN ('M', 'F', 'other')),
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- 4. Zamówienia / Rachunki (łączą klienta z restauracją; podstawa pod KPI, Retention, CLV i prognozę ruchu)
CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    restaurant_id INTEGER NOT NULL,
    customer_id TEXT NOT NULL,
    total_amount REAL NOT NULL CHECK (total_amount >= 0),
    payment_method TEXT NOT NULL CHECK (payment_method IN ('karta', 'blik', 'gotowka')),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (restaurant_id) REFERENCES restaurants(id) ON DELETE CASCADE,
    FOREIGN KEY (customer_id) REFERENCES customers(id) ON DELETE CASCADE
);

-- 5. Pozycje w zamówieniu (koszyk — podstawa pod ML: Apriori/upselling i wolumen w Macierzy BCG)
CREATE TABLE IF NOT EXISTS order_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER NOT NULL,
    menu_item_id INTEGER NOT NULL,
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    unit_price REAL NOT NULL CHECK (unit_price >= 0),
    FOREIGN KEY (order_id) REFERENCES orders(id) ON DELETE CASCADE,
    FOREIGN KEY (menu_item_id) REFERENCES menu_items(id) ON DELETE CASCADE
);

-- 6. Logi sesji użytkownika (czas przeglądania menu i porzucone koszyki - kroki 57, 58, 79)
CREATE TABLE IF NOT EXISTS session_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    restaurant_id INTEGER NOT NULL,
    customer_id TEXT,
    time_on_menu_sec INTEGER NOT NULL CHECK (time_on_menu_sec >= 0),
    cart_abandoned INTEGER NOT NULL DEFAULT 0, -- 0 = kupił/wyszedł bez koszyka, 1 = porzucił koszyk
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (restaurant_id) REFERENCES restaurants(id) ON DELETE CASCADE,
    FOREIGN KEY (customer_id) REFERENCES customers(id) ON DELETE SET NULL
);

-- 7. Opinie o restauracjach i daniach (krok 54)
CREATE TABLE IF NOT EXISTS reviews (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    restaurant_id INTEGER NOT NULL,
    menu_item_id INTEGER,                   -- opcjonalne (opinia może dotyczyć całej restauracji)
    customer_id TEXT NOT NULL,
    rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
    comment TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (restaurant_id) REFERENCES restaurants(id) ON DELETE CASCADE,
    FOREIGN KEY (menu_item_id) REFERENCES menu_items(id) ON DELETE SET NULL,
    FOREIGN KEY (customer_id) REFERENCES customers(id) ON DELETE CASCADE
);

-- Indeksy przyspieszające zapytania analityczne z Etapu 4 (krok 80)
CREATE INDEX IF NOT EXISTS idx_orders_restaurant_date ON orders(restaurant_id, created_at);
CREATE INDEX IF NOT EXISTS idx_orders_customer ON orders(customer_id);
CREATE INDEX IF NOT EXISTS idx_order_items_order ON order_items(order_id);
CREATE INDEX IF NOT EXISTS idx_order_items_menu_item ON order_items(menu_item_id);
CREATE INDEX IF NOT EXISTS idx_session_logs_restaurant ON session_logs(restaurant_id, created_at);
