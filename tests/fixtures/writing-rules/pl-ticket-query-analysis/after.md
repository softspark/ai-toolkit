Sprawdziłem, co się dociąga i ile razy. Endpoint `GET /api/orders` zwraca pole `items`, czyli **pełne obiekty pozycji**: kompletne encje, a nie same identyfikatory. Domyślnie nie ma limitu. Na stagingu jedno zamówienie hurtowe ma **120–150 takich pozycji**. To realne `OrderItem`, a nie zestawy (ten sklep w ogóle nie używa typu `bundle`).

Lista pokazuje tylko `name`, a mimo to serializer pola `items` woła `getProduct()` dla każdej pozycji i **ładuje cały produkt z bazy**, ze wszystkimi relacjami zamiast samej nazwy. To klasyczny, nieoptymalizowany N+1 na poziomie całych encji.
