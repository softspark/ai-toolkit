Workery kolejki, które generują faktury PDF, rosną do 600-800 MB RAM każdy. Kiedy pamięci zabraknie, kernel zabija procesy po kolei: najpierw workery, potem Redisa. Stąd w logach zerwane połączenia z Redisem w tej samej sekundzie.

Między 9:00 a 9:30 do kolejki trafiło ok. 2000 zadań, kilka skończyło się błędem 500. Pliki PDF mają do 300 KB, a worker zjada 800 MB, więc winny jest szablon faktury, a nie wielkość dokumentu.
