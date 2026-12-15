"""
Skrypt seedujący bazę SQLite (backend/obiadex.db) dla projektu Obiadex.

Generuje powtarzalny (domyślnie SEED=42) zbiór danych dla 3 restauracji w Poznaniu:
- Burgerownia, Pizzeria, Śniadaniownia
- Nierówna liczba zamówień per restauracja: N(700, 34) (2026-12-01 .. 2027-01-25)
- Zamknięte: 24-25 grudnia 2026 oraz 1 stycznia 2027 (Sylwester 31.12 z wieczornym pikiem,
  26.12 i 6.01 traktowane jak dni świąteczne/weekendowe)
- Wagi popularności (BCG) i pary międzykategorialne (Apriori) losowane przez
  osobny moduł backend/scripts/generate_behavior.py
- Zróżnicowane rozkłady wieku (skośność i kurtoza), płci, godzin szczytu i lojalności
- Logi sesji (15% sesji bez zamówienia, dłuższy czas na menu wieczorem i w weekendy)
- Opinie o lokalach i daniach

Uruchomienie (z katalogu głównego repozytorium):
    python backend/scripts/seed.py
    python backend/scripts/seed.py --seed 123
"""

from __future__ import annotations

import argparse
import math
import random
import sqlite3
import sys
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
from faker import Faker

# Umożliwia import generate_behavior niezależnie od katalogu roboczego
SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from generate_behavior import generate_restaurant_behavior  # noqa: E402

# --- Konfiguracja globalna ---
DEFAULT_SEED = 42
START_DATE = date(2026, 12, 1)
END_DATE = date(2027, 1, 25)
CLOSED_DATES = {date(2026, 12, 24), date(2026, 12, 25), date(2027, 1, 1)}
HOLIDAY_WEEKEND_DATES = {date(2026, 12, 26), date(2027, 1, 6)}
NEW_YEARS_EVE = date(2026, 12, 31)

ROOT_DIR = Path(__file__).resolve().parents[2]
SCHEMA_PATH = ROOT_DIR / "backend" / "src" / "models" / "schema.sql"
DB_PATH = ROOT_DIR / "backend" / "obiadex.db"

# --- Definicje 3 restauracji w Poznaniu (czyste menu: name, category, price, cost) ---
RESTAURANTS: list[dict[str, Any]] = [
    {
        "key": "burger",
        "name": "Bydło i Buła",
        "address": "ul. Święty Marcin 45, 61-806 Poznań",
        "latitude": 52.4076,
        "longitude": 16.9235,
        "is_promoted": 0,
        "theme_color": "#B91C1C",
        "logo_url": "/logos/bydlo-i-bula.png",
        "gender_probs": [0.58, 0.40, 0.02],  # M, F, other
        "payment_probs": [0.54, 0.37, 0.09],  # blik, karta, gotowka
        # Przesunięty w lewo (młodsi ~25 lat), wyraźna prawostronna skośność, wyższa kurtoza
        "age_profile": {"loc": 20.5, "scale": 3.5, "skew": 0.75, "tail": 1.25},
        "menu": [
            # 8 dań głównych (name, category, price, cost)
            ("Classic Smash Burger", "main", 36.0, 12.5),
            ("Double Cheese Bacon", "main", 44.0, 16.0),
            ("BBQ Jalapeno Burger", "main", 41.0, 20.5),
            ("Crispy Chicken Burger", "main", 38.0, 19.0),
            ("Truffle Umami Burger", "main", 52.0, 17.0),
            ("Halloumi Vege Burger", "main", 39.0, 13.0),
            ("Pulled Pork Burger", "main", 43.0, 24.0),
            ("Fish & Tartar Burger", "main", 40.0, 23.5),
            # 4 startery / dodatki
            ("Frytki belgijskie", "starter", 16.0, 4.0),
            ("Frytki z batatów", "starter", 20.0, 6.5),
            ("Krążki cebulowe", "starter", 18.0, 5.5),
            ("Coleslaw domowy", "starter", 12.0, 4.5),
            # 7 napojów bezalkoholowych
            ("Cola Zero 0.33l", "drink", 11.0, 2.8),
            ("Lemoniada cytrynowa", "drink", 16.0, 3.5),
            ("Woda niegazowana", "drink", 9.0, 2.0),
            ("Woda gazowana", "drink", 9.0, 2.0),
            ("Ice Tea brzoskwiniowa", "drink", 13.0, 3.2),
            ("Sok pomarańczowy", "drink", 14.0, 4.5),
            ("Milkshake waniliowy", "drink", 21.0, 6.5),
            # 3 napoje alkoholowe
            ("Piwo kraftowe IPA 0.5l", "drink", 20.0, 7.5),
            ("Lager beczkowy 0.5l", "drink", 17.0, 5.5),
            ("Cydr jabłkowy 0.33l", "drink", 18.0, 6.5),
        ],
    },
    {
        "key": "pizza",
        "name": "Forno Jeżyce",
        "address": "ul. Dąbrowskiego 38, 60-841 Poznań",
        "latitude": 52.4125,
        "longitude": 16.9062,
        "is_promoted": 0,
        "theme_color": "#15803D",
        "logo_url": "/logos/forno-jezyce.png",
        "gender_probs": [0.50, 0.48, 0.02],
        "payment_probs": [0.46, 0.41, 0.13],  # blik, karta, gotowka
        # Zbliżony do normalnego (~31 lat), lekka skośność, umiarkowana kurtoza
        "age_profile": {"loc": 31.0, "scale": 7.0, "skew": 0.1, "tail": 1.0},
        "menu": [
            # 8 dań głównych
            ("Margherita DOP", "main", 34.0, 9.5),
            ("Diavola Piccante", "main", 43.0, 14.0),
            ("Capricciosa", "main", 42.0, 19.5),
            ("Pepperoni", "main", 41.0, 18.5),
            ("Tartufata z truflą", "main", 54.0, 18.0),
            ("Parma i rukola", "main", 49.0, 17.5),
            ("Quattro Formaggi", "main", 45.0, 23.0),
            ("Marinara wegańska", "main", 31.0, 16.5),
            # 4 startery / dodatki
            ("Focaccia z rozmarynem", "starter", 18.0, 4.0),
            ("Bruschetta pomidorowa", "starter", 22.0, 6.5),
            ("Oliwki marynowane", "starter", 16.0, 5.0),
            ("Deska serów włoskich", "starter", 34.0, 19.0),
            # 7 napojów bezalkoholowych
            ("Lemoniada bazyliowa", "drink", 17.0, 3.5),
            ("Cola 0.33l", "drink", 11.0, 2.8),
            ("San Pellegrino 0.5l", "drink", 14.0, 4.5),
            ("Woda niegazowana", "drink", 9.0, 2.0),
            ("Chinotto włoskie", "drink", 15.0, 5.0),
            ("Sok jabłkowy tłoczony", "drink", 14.0, 4.2),
            ("Espresso", "drink", 11.0, 2.2),
            # 3 napoje alkoholowe
            ("Aperol Spritz", "drink", 28.0, 8.5),
            ("Wino domu czerwone 150ml", "drink", 22.0, 7.0),
            ("Piwo włoskie Peroni 0.33l", "drink", 17.0, 6.0),
        ],
    },
    {
        "key": "breakfast",
        "name": "Poranek na Wildzie",
        "address": "ul. Górna Wilda 72, 61-564 Poznań",
        "latitude": 52.3958,
        "longitude": 16.9245,
        "is_promoted": 0,
        "theme_color": "#D97706",
        "logo_url": "/logos/poranek-na-wildzie.png",
        "gender_probs": [0.38, 0.60, 0.02],
        "payment_probs": [0.38, 0.47, 0.15],  # blik, karta, gotowka
        # Przesunięty w prawo (~38 lat), ujemna skośność, niższa kurtoza (bardziej płaski)
        "age_profile": {"loc": 42.5, "scale": 11.5, "skew": -0.4, "tail": 0.68},
        "menu": [
            # 8 dań głównych
            ("Szakszuka z fetą", "main", 34.0, 10.5),
            ("Tost z awokado i jajkiem", "main", 36.0, 11.5),
            ("Jajka po benedyktyńsku", "main", 38.0, 18.0),
            ("Śniadanie angielskie", "main", 42.0, 21.0),
            ("Bajgiel z łososiem", "main", 39.0, 14.0),
            ("Pancakes z syropem klonowym", "main", 32.0, 9.5),
            ("Owsianka korzenna", "main", 26.0, 12.5),
            ("Tofu scramble", "main", 33.0, 17.5),
            # 4 startery / dodatki
            ("Croissant maślany", "starter", 13.0, 3.2),
            ("Cynamonka ciepła", "starter", 16.0, 4.0),
            ("Granola z jogurtem", "starter", 19.0, 6.5),
            ("Chleb na zakwasie z masłem", "starter", 12.0, 5.5),
            # 10 napojów: kawy, herbaty, lemoniady (bez alkoholu)
            ("Flat White", "drink", 17.0, 3.2),
            ("Cappuccino", "drink", 16.0, 3.0),
            ("Caffe Latte", "drink", 18.0, 3.4),
            ("Americano", "drink", 13.0, 2.2),
            ("Matcha Latte", "drink", 21.0, 5.5),
            ("Herbata Earl Grey liściasta", "drink", 15.0, 2.5),
            ("Herbata zimowa z pomarańczą", "drink", 19.0, 4.2),
            ("Lemoniada malinowa", "drink", 17.0, 3.8),
            ("Lemoniada cytrusowa", "drink", 16.0, 3.5),
            ("Świeżo wyciskany sok pomarańczowy", "drink", 19.0, 6.5),
        ],
    },
]

POSITIVE_COMMENTS = [
    "Świetne jedzenie i super szybkie zamówienie przez QR!",
    "Bardzo smaczne, na pewno wrócimy.",
    "Klimatyczne miejsce w Poznaniu, porcje w sam raz.",
    "Wszystko ciepłe i świeże, obsługa bardzo miła.",
    "Najlepsze w okolicy, polecam szczególnie w weekend.",
    "Bardzo wygodne menu w telefonie, bez czekania na kelnera.",
]
NEUTRAL_COMMENTS = [
    "Całkiem ok, chociaż w godzinach szczytu trzeba chwilę poczekać.",
    "Smacznie, ale ceny mogłyby być nieco niższe.",
    "Poprawnie, bez większych zachwytów.",
]
NEGATIVE_COMMENTS = [
    "Długi czas oczekiwania, jedzenie przyszło letnie.",
    "Pomylone zamówienie, ale szybko poprawili.",
    "Za głośno w lokalu w piątek wieczorem.",
]


def sample_age(rng: np.random.Generator, profile: dict[str, float]) -> int:
    """
    Generuje wiek z rozkładu Gaussa zmodyfikowanego transformacją Sinh-Arcsinh (SHASH),
    kontrolując przesunięcie (loc), skośność (skew) i kurtozę (tail).
    """
    z = rng.standard_normal()
    val = math.sinh((math.asinh(z) + profile["skew"]) * profile["tail"])
    age = int(round(profile["loc"] + profile["scale"] * val))
    return max(16, min(72, age))


def build_valid_dates(restaurant_key: str) -> tuple[list[date], list[float]]:
    """Zwraca listę otwartych dni w okresie 1.12.2026-25.01.2027 wraz z wagami ruchu."""
    dates: list[date] = []
    weights: list[float] = []
    cur = START_DATE
    while cur <= END_DATE:
        if cur not in CLOSED_DATES:
            dates.append(cur)
            is_weekend = cur.weekday() >= 5 or cur in HOLIDAY_WEEKEND_DATES
            if cur == NEW_YEARS_EVE:
                w = 1.8 if restaurant_key in ("burger", "pizza") else 0.7
            elif is_weekend:
                w = 1.45 if restaurant_key == "breakfast" else 1.35
            elif cur.weekday() == 4:
                w = 1.25 if restaurant_key in ("burger", "pizza") else 1.0
            else:
                w = 1.0
            weights.append(w)
        cur += timedelta(days=1)
    return dates, weights


def sample_order_timestamp(
    py_rng: random.Random,
    np_rng: np.random.Generator,
    restaurant_key: str,
    order_date: date,
) -> datetime:
    """Losuje godzinę zamówienia zgodnie z godzinami szczytu danego lokalu."""
    is_weekend = order_date.weekday() >= 5 or order_date in HOLIDAY_WEEKEND_DATES

    if restaurant_key == "breakfast":
        if is_weekend:
            hour_float = float(np_rng.normal(11.8, 1.5)) if py_rng.random() < 0.82 else py_rng.uniform(8.0, 15.8)
            hour_float = max(8.0, min(15.9, hour_float))
        else:
            hour_float = float(np_rng.normal(9.8, 1.4)) if py_rng.random() < 0.82 else py_rng.uniform(7.0, 15.8)
            hour_float = max(7.0, min(15.9, hour_float))
    else:
        if order_date == NEW_YEARS_EVE:
            hour_float = float(np_rng.normal(20.5, 1.4)) if py_rng.random() < 0.75 else py_rng.uniform(12.0, 18.0)
        else:
            r = py_rng.random()
            if r < 0.32:
                hour_float = float(np_rng.normal(13.0, 0.85))
            elif r < 0.82:
                peak = 19.8 if is_weekend else 19.2
                hour_float = float(np_rng.normal(peak, 1.15))
            else:
                hour_float = py_rng.uniform(11.2, 22.8)
        hour_float = max(11.0, min(22.95, hour_float))

    hour = int(hour_float)
    minute = int((hour_float - hour) * 60)
    second = py_rng.randint(0, 59)
    return datetime(order_date.year, order_date.month, order_date.day, hour, minute, second)


def build_customer_visit_plan(
    py_rng: random.Random,
    target_orders: int,
) -> list[tuple[str, int]]:
    """
    Tworzy listę (segment, liczba_wizyt) sumującą się dokładnie do target_orders,
    z zachowaniem docelowych proporcji klientów:
    55% (±5%) jednorazowych (1), 37% (±5 p.p.) okazjonalnych (2–6), 8% (±5%) stałych (7–35).
    """
    # Średnia liczba wizyt na klienta ≈ 2.85 -> skalujemy liczbę klientów do target_orders
    n_total = max(120, int(round(target_orders / 2.85)))
    p_reg = py_rng.uniform(0.065, 0.095)
    p_occ = py_rng.uniform(0.35, 0.39)
    n_regular = round(n_total * p_reg)
    n_occasional = round(n_total * p_occ)
    n_onetime = n_total - n_regular - n_occasional

    plan: list[tuple[str, int]] = []
    for _ in range(n_regular):
        visits = min(35, max(7, int(round(py_rng.triangular(7, 25, 11)))))
        plan.append(("regular", visits))

    for _ in range(n_occasional):
        visits = py_rng.randint(2, 6)
        plan.append(("occasional", visits))

    for _ in range(n_onetime):
        plan.append(("onetime", 1))

    # Wyrównujemy sumę dokładnie do target_orders bez zmiany proporcji % segmentów
    total = sum(v for _, v in plan)
    adjustable = [i for i, (seg, _) in enumerate(plan) if seg in ("occasional", "regular")]
    while total != target_orders:
        idx = py_rng.choice(adjustable)
        seg, v = plan[idx]
        if total < target_orders:
            max_v = 6 if seg == "occasional" else 35
            if v < max_v:
                plan[idx] = (seg, v + 1)
                total += 1
        else:
            min_v = 2 if seg == "occasional" else 7
            if v > min_v:
                plan[idx] = (seg, v - 1)
                total -= 1

    return plan


def generate_basket(
    py_rng: random.Random,
    segment: str,
    favorites: list[dict[str, Any]],
    menu_by_cat: dict[str, list[dict[str, Any]]],
    menu_by_name: dict[str, dict[str, Any]],
    apriori_pairs: dict[str, list[tuple[str, float]]],
) -> list[tuple[dict[str, Any], int]]:
    """
    Buduje koszyk (lista par: (item, quantity)) zgodnie z segmentem klienta,
    losowo wygenerowanymi parami międzykategorialnymi (Apriori) oraz outlierami.
    """
    mains = menu_by_cat["main"]
    starters = menu_by_cat["starter"]
    drinks = menu_by_cat["drink"]

    def pick_weighted(items: list[dict[str, Any]]) -> dict[str, Any]:
        return py_rng.choices(items, weights=[i["pop_weight"] for i in items], k=1)[0]

    basket: dict[int, tuple[dict[str, Any], int]] = {}

    def add_item(item: dict[str, Any], qty: int = 1) -> None:
        if item["id"] in basket:
            old_item, old_qty = basket[item["id"]]
            basket[item["id"]] = (old_item, old_qty + qty)
        else:
            basket[item["id"]] = (item, qty)

    def apply_pairs(scale: float = 1.0) -> None:
        """Aplikuje wylosowane reguły Apriori dla produktów już znajdujących się w koszyku."""
        current_items = [it for it, _ in basket.values()]
        for it in current_items:
            for paired_name, prob in apriori_pairs.get(it["name"], []):
                if py_rng.random() < prob * scale:
                    add_item(menu_by_name[paired_name], 1)

    # ~5% jednorazowych i ~1.5% okazjonalnych to outliery (duże zamówienia grupowe)
    is_outlier = (segment == "onetime" and py_rng.random() < 0.05) or (
        segment == "occasional" and py_rng.random() < 0.015
    )

    if is_outlier:
        for _ in range(py_rng.randint(3, 6)):
            add_item(pick_weighted(mains), 1)
        for _ in range(py_rng.randint(2, 4)):
            add_item(pick_weighted(starters), 1)
        for _ in range(py_rng.randint(3, 6)):
            add_item(pick_weighted(drinks), 1)
        return list(basket.values())

    if segment == "regular":
        # Stali: mniejszy koszyk, w ~75% biorą swoje ulubione danie główne
        main_item = py_rng.choice(favorites) if py_rng.random() < 0.75 else pick_weighted(mains)
        add_item(main_item, 1)
        apply_pairs(scale=0.55)
        if not any(i["category"] == "drink" for i, _ in basket.values()) and py_rng.random() < 0.40:
            add_item(pick_weighted(drinks), 1)
        if not any(i["category"] == "starter" for i, _ in basket.values()) and py_rng.random() < 0.15:
            add_item(pick_weighted(starters), 1)

    elif segment == "occasional":
        # Okazjonalni: koszyk blisko mediany (±10 zł), tu najmocniej działają pary Apriori
        add_item(pick_weighted(mains), 1)
        if py_rng.random() < 0.35:
            add_item(pick_weighted(starters), 1)
        apply_pairs(scale=1.0)
        if not any(i["category"] == "drink" for i, _ in basket.values()) and py_rng.random() < 0.72:
            add_item(pick_weighted(drinks), 1)

    else:
        # Jednorazowi: duży rozrzut (od samej kawy/startera po zamówienie dla 2 osób)
        r = py_rng.random()
        if r < 0.16:
            add_item(pick_weighted(starter_or_drink := py_rng.choice([starters, drinks])), 1)
            apply_pairs(scale=0.85)
            if starter_or_drink is starters and not any(i["category"] == "drink" for i, _ in basket.values()):
                if py_rng.random() < 0.65:
                    add_item(pick_weighted(drinks), 1)
        elif r < 0.78:
            add_item(pick_weighted(mains), 1)
            apply_pairs(scale=0.75)
            if not any(i["category"] == "drink" for i, _ in basket.values()) and py_rng.random() < 0.55:
                add_item(pick_weighted(drinks), 1)
        else:
            for _ in range(2):
                add_item(pick_weighted(mains), 1)
            apply_pairs(scale=0.55)
            if sum(q for i, q in basket.values() if i["category"] == "drink") < 2:
                add_item(pick_weighted(drinks), 1)

    return list(basket.values())


def sample_menu_time(py_rng: random.Random, ts: datetime, abandoned: bool) -> int:
    """Czas spędzony na przeglądaniu menu (s): dłuższy wieczorem (17+) i w weekendy."""
    is_weekend = ts.weekday() >= 5 or ts.date() in HOLIDAY_WEEKEND_DATES
    is_evening = ts.hour >= 17

    base = 115.0
    if is_evening:
        base += 55.0
    if is_weekend:
        base += 45.0
    if abandoned:
        base *= 0.85

    sec = int(round(py_rng.gauss(base, 40.0)))
    return max(20, min(600, sec))


def seed_database(seed: int = DEFAULT_SEED) -> None:
    py_rng = random.Random(seed)
    np_rng = np.random.default_rng(seed)
    Faker.seed(seed)
    _fake = Faker("pl_PL")

    if DB_PATH.exists():
        DB_PATH.unlink()

    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))

    # 1. Wstaw restauracje, ich menu oraz wylosuj ukryte profile zachowań (osobny moduł)
    rest_records: list[dict[str, Any]] = []
    for rest in RESTAURANTS:
        behavior = generate_restaurant_behavior(rest["menu"], py_rng, np_rng)

        cur = conn.execute(
            """
            INSERT INTO restaurants (name, address, latitude, longitude, is_promoted, theme_color, logo_url)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                rest["name"],
                rest["address"],
                rest["latitude"],
                rest["longitude"],
                rest["is_promoted"],
                rest["theme_color"],
                rest["logo_url"],
            ),
        )
        rest_id = cur.lastrowid

        menu_by_cat: dict[str, list[dict[str, Any]]] = {"main": [], "starter": [], "drink": []}
        menu_by_name: dict[str, dict[str, Any]] = {}
        for name, cat, price, cost in rest["menu"]:
            m_cur = conn.execute(
                """
                INSERT INTO menu_items (restaurant_id, name, category, price, cost, is_available)
                VALUES (?, ?, ?, ?, ?, 1)
                """,
                (rest_id, name, cat, price, cost),
            )
            item_obj = {
                "id": m_cur.lastrowid,
                "name": name,
                "category": cat,
                "price": price,
                "cost": cost,
                "pop_weight": behavior["pop_weights"][name],
            }
            menu_by_cat[cat].append(item_obj)
            menu_by_name[name] = item_obj

        rest_records.append(
            {
                **rest,
                "id": rest_id,
                "target_orders": behavior["target_orders"],
                "apriori_pairs": behavior["apriori_pairs"],
                "menu_by_cat": menu_by_cat,
                "menu_by_name": menu_by_name,
            }
        )

    # 2. Generuj klientów, zamówienia, pozycje, logi sesji i opinie
    shared_customer_pool: list[str] = []
    stats_summary: list[str] = []

    for r_idx, rest in enumerate(rest_records):
        target_orders = rest["target_orders"]
        valid_dates, date_weights = build_valid_dates(rest["key"])
        visit_plan = build_customer_visit_plan(py_rng, target_orders)

        seg_counts = {"onetime": 0, "occasional": 0, "regular": 0}
        ages_for_rest: list[int] = []
        orders_inserted = 0

        for segment, n_visits in visit_plan:
            seg_counts[segment] += 1

            # ~15% szans na ponowne użycie klienta z innego lokalu (dla lokalu 2 i 3)
            if r_idx > 0 and shared_customer_pool and py_rng.random() < 0.15:
                customer_id = py_rng.choice(shared_customer_pool)
                age_row = conn.execute("SELECT age FROM customers WHERE id = ?", (customer_id,)).fetchone()
                ages_for_rest.append(age_row[0])
            else:
                customer_id = str(uuid.UUID(int=py_rng.getrandbits(128), version=4))
                age = sample_age(np_rng, rest["age_profile"])
                gender = py_rng.choices(["M", "F", "other"], weights=rest["gender_probs"], k=1)[0]
                created_dt = datetime(2026, 11, 1) + timedelta(days=py_rng.randint(0, 30))
                conn.execute(
                    "INSERT INTO customers (id, age, gender, created_at) VALUES (?, ?, ?, ?)",
                    (customer_id, age, gender, created_dt.strftime("%Y-%m-%d %H:%M:%S")),
                )
                shared_customer_pool.append(customer_id)
                ages_for_rest.append(age)

            favorites = py_rng.choices(
                rest["menu_by_cat"]["main"],
                weights=[m["pop_weight"] for m in rest["menu_by_cat"]["main"]],
                k=py_rng.choice([1, 2]),
            )

            chosen_dates = py_rng.choices(valid_dates, weights=date_weights, k=n_visits)
            chosen_dates.sort()

            for order_date in chosen_dates:
                ts = sample_order_timestamp(py_rng, np_rng, rest["key"], order_date)
                ts_str = ts.strftime("%Y-%m-%d %H:%M:%S")

                basket = generate_basket(
                    py_rng,
                    segment,
                    favorites,
                    rest["menu_by_cat"],
                    rest["menu_by_name"],
                    rest["apriori_pairs"],
                )
                total_amount = round(sum(item["price"] * qty for item, qty in basket), 2)
                payment_method = py_rng.choices(
                    ["blik", "karta", "gotowka"],
                    weights=rest["payment_probs"],
                    k=1,
                )[0]

                o_cur = conn.execute(
                    """
                    INSERT INTO orders (restaurant_id, customer_id, total_amount, payment_method, created_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (rest["id"], customer_id, total_amount, payment_method, ts_str),
                )
                order_id = o_cur.lastrowid
                orders_inserted += 1

                for item, qty in basket:
                    conn.execute(
                        """
                        INSERT INTO order_items (order_id, menu_item_id, quantity, unit_price)
                        VALUES (?, ?, ?, ?)
                        """,
                        (order_id, item["id"], qty, item["price"]),
                    )

                menu_sec = sample_menu_time(py_rng, ts, abandoned=False)
                conn.execute(
                    """
                    INSERT INTO session_logs (restaurant_id, customer_id, time_on_menu_sec, cart_abandoned, created_at)
                    VALUES (?, ?, ?, 0, ?)
                    """,
                    (rest["id"], customer_id, menu_sec, ts_str),
                )

                if py_rng.random() < 0.20:
                    rating = py_rng.choices([5, 4, 3, 2, 1], weights=[52, 28, 11, 5, 4], k=1)[0]
                    if rating >= 4:
                        comment = py_rng.choice(POSITIVE_COMMENTS)
                    elif rating == 3:
                        comment = py_rng.choice(NEUTRAL_COMMENTS)
                    else:
                        comment = py_rng.choice(NEGATIVE_COMMENTS)

                    reviewed_item = basket[0][0]["id"] if py_rng.random() < 0.7 else None
                    rev_ts = (ts + timedelta(minutes=py_rng.randint(25, 180))).strftime("%Y-%m-%d %H:%M:%S")
                    conn.execute(
                        """
                        INSERT INTO reviews (restaurant_id, menu_item_id, customer_id, rating, comment, created_at)
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (rest["id"], reviewed_item, customer_id, rating, comment, rev_ts),
                    )

        # 3. Dodatkowe 15% sesji bez zamówienia
        n_no_order_sessions = round(target_orders * (0.15 / 0.85))
        for _ in range(n_no_order_sessions):
            s_date = py_rng.choices(valid_dates, weights=date_weights, k=1)[0]
            ts = sample_order_timestamp(py_rng, np_rng, rest["key"], s_date)
            is_evening_or_wknd = ts.hour >= 17 or s_date.weekday() >= 5
            abandoned = 1 if py_rng.random() < (0.72 if is_evening_or_wknd else 0.55) else 0
            menu_sec = sample_menu_time(py_rng, ts, abandoned=bool(abandoned))
            cid = py_rng.choice(shared_customer_pool) if py_rng.random() < 0.4 else None
            conn.execute(
                """
                INSERT INTO session_logs (restaurant_id, customer_id, time_on_menu_sec, cart_abandoned, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (rest["id"], cid, menu_sec, abandoned, ts.strftime("%Y-%m-%d %H:%M:%S")),
            )

        arr = np.array(ages_for_rest, dtype=float)
        mean_age = arr.mean()
        std_age = arr.std()
        skew_age = float(np.mean(((arr - mean_age) / std_age) ** 3))
        kurt_age = float(np.mean(((arr - mean_age) / std_age) ** 4) - 3.0)
        tot_cust = sum(seg_counts.values())
        n_pairs = sum(len(v) for v in rest["apriori_pairs"].values())
        stats_summary.append(
            f"- {rest['name']}: {orders_inserted} zamówień | klienci={tot_cust} "
            f"(1x: {seg_counts['onetime']/tot_cust:.1%}, 2-6x: {seg_counts['occasional']/tot_cust:.1%}, "
            f"7+x: {seg_counts['regular']/tot_cust:.1%}) | "
            f"losowe pary={n_pairs} | wiek: śr={mean_age:.1f}, skew={skew_age:+.2f}, kurt={kurt_age:+.2f}"
        )

    conn.commit()

    closed_check = conn.execute(
        """
        SELECT COUNT(*) FROM orders
        WHERE date(created_at) IN ('2026-12-24', '2026-12-25', '2027-01-01')
        """
    ).fetchone()[0]
    total_customers = conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0]
    total_sessions = conn.execute("SELECT COUNT(*) FROM session_logs").fetchone()[0]
    total_reviews = conn.execute("SELECT COUNT(*) FROM reviews").fetchone()[0]
    pay_rows = conn.execute(
        "SELECT payment_method, COUNT(*) FROM orders GROUP BY payment_method ORDER BY COUNT(*) DESC"
    ).fetchall()
    conn.close()

    pay_str = ", ".join(f"{m}: {c}" for m, c in pay_rows)
    print(f"Baza wygenerowana (SEED={seed}): {DB_PATH}")
    print(f"Unikalni klienci: {total_customers} | Sesje: {total_sessions} | Opinie: {total_reviews}")
    print(f"Metody płatności: {pay_str}")
    print(f"Zamówienia w dni zamknięte (24.12, 25.12, 01.01): {closed_check}")
    print("\nPodsumowanie per restauracja:")
    for line in stats_summary:
        print(line)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed bazy SQLite dla projektu Obiadex.")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED, help="Ziarno losowości (domyślnie 42).")
    args = parser.parse_args()
    seed_database(seed=args.seed)
