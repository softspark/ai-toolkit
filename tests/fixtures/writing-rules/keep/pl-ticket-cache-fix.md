**Przyczyna:** zgłoszenie z 16:10 pokrywa się z importem 40 tys. zdjęć, który zajął wszystkie procesy generujące miniatury. Pod tym obciążeniem miniatura nie powstawała w limicie czasu, serwer zwracał pusty obrazek z kodem 200 i CDN trzymał go przez 24h.

**Rozwiązanie:** gdy miniatura nie zdąży powstać, serwer zwraca teraz 503 z nagłówkiem `Retry-After`, więc CDN jej nie zapisuje. Import ma osobną pulę procesów, a limit na wygenerowanie miniatury wzrósł z 2 do 8 sekund.
