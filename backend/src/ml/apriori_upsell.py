import pandas as pd 
import sqlite3
from pathlib import Path
from mlxtend.frequent_patterns import apriori, association_rules
DB_PATH = Path(__file__).resolve().parents[2] / "obiadex.db"
"""
- confidence oznacza jak czesto pojawia sie drugi produkt pod warunkiem ze 
    klient wybral juz pierwszy (jest kierunkowy)
- support to odsetek wszystkich zamowien w ktorych wystapila para produktow
- lift oznacza ile razy czesciej produkty sa kupowane razem, niz gdyby
    klienci wrzucali je do koszyka zupelnie niezaleznie od siebie
    jesli lift> 1 (np.3) to oznacza to, że gosc wybierający produkt x wybiera 
    produkt y 3 razy czesciej niz przecietny gosc w lokalu
"""

def get_apriori_rules(restaurant_id,
                min_support=0.02,
                min_lift=1.2,
                min_confidence = 0.25):
    with sqlite3.connect(DB_PATH) as conn:
        df = pd.read_sql_query(
            """
            SELECT
            oi.order_id,
            mi.name AS item_name
            FROM order_items oi
            JOIN orders o ON o.id = oi.order_id
            JOIN menu_items mi ON mi.id = oi.menu_item_id
            WHERE o.restaurant_id = ?
            """,
            conn,
            params=(restaurant_id,)
        )
        if df.empty:
            return pd.DataFrame(columns=["antecedents", "consequents", "support", "confidence", "lift"])
    df = (pd.crosstab(df["order_id"], df["item_name"]) > 0)
    frequent_itemsets = apriori(df, min_support = min_support, use_colnames=True)

    if frequent_itemsets.empty:
        return pd.DataFrame(columns=["antecedents", "consequents", "support", "confidence", "lift"])

    res = association_rules(frequent_itemsets, metric="lift", min_threshold=min_lift)
    res = res.sort_values(by=["lift", "confidence"], ascending=False)
    res = res[res["confidence"]>=min_confidence]
    return res[["antecedents", "consequents", "support", "confidence", "lift"]]
if __name__ == "__main__":
    print(get_apriori_rules(1))
