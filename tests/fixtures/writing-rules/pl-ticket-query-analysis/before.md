Sprawdziłem co się dociąga i ile razy: endpoint `GET /api/orders` zwraca pole `items` — **pełne obiekty pozycji** (nie same identyfikatory, tylko kompletne encje), domyślnie bez limitu. Na stagingu jedno zamówienie hurtowe ma **120–150 takich pozycji** (realne `OrderItem`, nie zestawy — ten sklep w ogóle nie używa typu `bundle`).

Serializer pola `items` woła `getProduct()` dla każdej pozycji, co **ładuje cały produkt z bazy** (nie samą nazwę, tylko całą encję ze wszystkimi relacjami), mimo że lista pokazuje tylko `name`. To klasyczny, nieoptymalizowany N+1 na poziomie całych encji.
