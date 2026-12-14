"""
Moduł losujący ukryte parametry zachowań zakupowych dla każdej restauracji:
- liczbę zamówień z rozkładu normalnego N(700, 34),
- losowe wagi popularności dań (rozkład log-normalny) — dzięki temu rozkład pozycji
  w Macierzy BCG wynika z przypadku, a nie jest wpisany na sztywno w słowniku menu,
- losowe 4–7 par międzykategorialnych pod algorytm Apriori (main+starter, main+drink,
  starter+drink; nigdy dwie pozycje z tej samej kategorii) z losową siłą 0.35–0.65.

Moduł jest deterministyczny dla zadanego SEED (powtarzalna losowość).
"""

from __future__ import annotations

import random
from typing import Any

import numpy as np

ORDERS_MEAN = 700.0
ORDERS_STD = 34.0
ALLOWED_CATEGORY_PAIRS = [
    ("main", "starter"),
    ("main", "drink"),
    ("starter", "drink"),
]


def generate_restaurant_behavior(
    menu_items: list[tuple[str, str, float, float]],
    py_rng: random.Random,
    np_rng: np.random.Generator,
) -> dict[str, Any]:
    """
    Losuje profil sprzedażowy dla pojedynczej restauracji na podstawie czystego menu
    (name, category, price, cost).

    Zwraca słownik:
      - target_orders: int (wylosowane z N(700, 34))
      - pop_weights: dict[str, float] (losowe wagi popularności dla każdej nazwy dania)
      - apriori_pairs: dict[str, list[tuple[str, float]]] (kierunkowe pary międzykategorialne)
    """
    target_orders = max(400, int(round(float(np_rng.normal(ORDERS_MEAN, ORDERS_STD)))))

    # 1. Losowe wagi popularności (rozkład log-normalny daje naturalny rozrzut:
    #    część produktów staje się hitami, część niszowa — nie wiemy z góry co trafi do jakiej ćwiartki BCG)
    pop_weights: dict[str, float] = {}
    items_by_cat: dict[str, list[str]] = {"main": [], "starter": [], "drink": []}
    for name, category, _price, _cost in menu_items:
        weight = float(np_rng.lognormal(mean=2.0, sigma=0.72))
        pop_weights[name] = round(max(1.5, min(45.0, weight)), 2)
        items_by_cat[category].append(name)

    # 2. Losowe 4–7 par wyłącznie między różnymi kategoriami (nigdy 2 pozycje z tej samej kategorii)
    n_pairs = py_rng.randint(4, 7)
    apriori_pairs: dict[str, list[tuple[str, float]]] = {}
    used_undirected: set[tuple[str, str]] = set()

    attempts = 0
    while len(used_undirected) < n_pairs and attempts < 100:
        attempts += 1
        cat_a, cat_b = py_rng.choice(ALLOWED_CATEGORY_PAIRS)
        item_a = py_rng.choice(items_by_cat[cat_a])
        item_b = py_rng.choice(items_by_cat[cat_b])

        key = tuple(sorted((item_a, item_b)))
        if key in used_undirected:
            continue

        used_undirected.add(key)
        prob = round(py_rng.uniform(0.35, 0.65), 2)
        apriori_pairs.setdefault(item_a, []).append((item_b, prob))

    return {
        "target_orders": target_orders,
        "pop_weights": pop_weights,
        "apriori_pairs": apriori_pairs,
    }


if __name__ == "__main__":
    # Krótki test podglądowy działania modułu
    sample_menu = [
        ("Danie A", "main", 40.0, 15.0),
        ("Danie B", "main", 45.0, 20.0),
        ("Starter 1", "starter", 18.0, 5.0),
        ("Starter 2", "starter", 16.0, 6.0),
        ("Napój 1", "drink", 14.0, 3.0),
        ("Napój 2", "drink", 18.0, 5.0),
    ]
    res = generate_restaurant_behavior(sample_menu, random.Random(42), np.random.default_rng(42))
    print("Wylosowana liczba zamówień:", res["target_orders"])
    print("Wylosowane wagi popularności:", res["pop_weights"])
    print("Wylosowane pary międzykategorialne:", res["apriori_pairs"])
