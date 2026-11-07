"""Słownik kategorii produktowych i przykładowych nazw pozycji faktur.

Z tego pliku korzysta generator faktur (losuje pozycje) oraz moduł NLP
(zbiór uczący: nazwa pozycji -> kategoria).
"""
import random

KATEGORIE = {
    "Artykuły biurowe": {
        "jednostki": ["szt", "op"],
        "cena": (2, 60),
        "produkty": ["Papier ksero A4", "Długopis niebieski", "Segregator A4", "Zszywacz biurowy",
                     "Teczka z gumką", "Notes samoprzylepny", "Koperty C5", "Marker permanentny",
                     "Korektor w taśmie", "Spinacze biurowe", "Dziurkacz", "Zakreślacz żółty",
                     "Klej w sztyfcie", "Kalendarz biurowy", "Taśma klejąca"],
        "dodatki": ["80g", "Pilot", "Leitz", "100 szt.", "Stabilo", "Herlitz", "czarny", "75 mm", "Donau", "biały"],
    },
    "Sprzęt komputerowy": {
        "jednostki": ["szt", "kpl"],
        "cena": (40, 4500),
        "produkty": ["Laptop Dell Latitude", "Monitor LED 24 cale", "Mysz bezprzewodowa", "Klawiatura USB",
                     "Dysk SSD", "Pamięć RAM DDR4", "Drukarka laserowa", "Toner do drukarki",
                     "Router WiFi", "Kabel HDMI", "Stacja dokująca", "Słuchawki z mikrofonem",
                     "Pendrive USB", "Kamera internetowa", "Zasilacz UPS"],
        "dodatki": ["Logitech", "1 TB", "16 GB", "HP", "Samsung", "2 m", "czarna", "Lenovo", "TP-Link", "Kingston"],
    },
    "Usługi IT": {
        "jednostki": ["godz", "usł", "mies"],
        "cena": (80, 3000),
        "produkty": ["Licencja Microsoft 365", "Hosting strony www", "Usługa programistyczna",
                     "Wsparcie techniczne", "Abonament chmury AWS", "Domena internetowa",
                     "Konfiguracja serwera", "Audyt bezpieczeństwa IT", "Licencja antywirusowa",
                     "Wdrożenie systemu ERP", "Kopia zapasowa danych", "Serwis komputera",
                     "Projekt aplikacji mobilnej", "Administracja siecią", "Certyfikat SSL"],
        "dodatki": ["roczna", "miesięczny", "pakiet Pro", "na 12 mies.", "Business", "Standard", "zdalne", "Premium", "1 stanowisko", "Basic"],
    },
    "Paliwo": {
        "jednostki": ["l"],
        "cena": (5, 8),
        "produkty": ["Olej napędowy ON", "Benzyna Pb95", "Benzyna Pb98", "Gaz LPG", "Paliwo Verva ON",
                     "Diesel Efecta", "Olej napędowy Arktyczny", "Benzyna bezołowiowa",
                     "Paliwo V-Power", "AdBlue", "Paliwo Ultimate Diesel", "Autogaz LPG",
                     "Tankowanie ON", "Tankowanie Pb95", "Olej napędowy zimowy"],
        "dodatki": ["Orlen", "BP", "Shell", "Lotos", "Circle K", "dystrybutor 3", "Moya", "Amic", "flota", "karta paliwowa"],
    },
    "Żywność i napoje": {
        "jednostki": ["szt", "kg", "op"],
        "cena": (2, 80),
        "produkty": ["Kawa ziarnista", "Herbata czarna", "Woda mineralna", "Mleko UHT", "Cukier biały",
                     "Ciastka maślane", "Sok pomarańczowy", "Kanapka z serem", "Owoce sezonowe",
                     "Catering lunch", "Pizza margherita", "Jogurt naturalny", "Kawa rozpuszczalna",
                     "Napój gazowany", "Batonik czekoladowy"],
        "dodatki": ["1 kg", "Lipton", "1,5 l", "Łaciate", "500 g", "Tchibo", "100 szt.", "Cisowianka", "Jacobs", "0,5 l"],
    },
    "Środki czystości": {
        "jednostki": ["szt", "l", "op"],
        "cena": (3, 90),
        "produkty": ["Płyn do mycia naczyń", "Ręczniki papierowe", "Papier toaletowy", "Mydło w płynie",
                     "Płyn do podłóg", "Worki na śmieci", "Środek do WC", "Płyn do szyb",
                     "Ścierki z mikrofibry", "Proszek do prania", "Odświeżacz powietrza",
                     "Gąbki kuchenne", "Rękawice nitrylowe", "Płyn dezynfekujący", "Kostka do zmywarki"],
        "dodatki": ["Ludwik", "5 l", "Velvet", "120 l", "Domestos", "Ajax", "Clin", "10 rolek", "Finish", "Bref"],
    },
    "Usługi transportowe": {
        "jednostki": ["usł", "km", "kurs"],
        "cena": (2, 2500),
        "produkty": ["Przesyłka kurierska", "Transport towaru", "Usługa spedycyjna", "Przewóz palet",
                     "Przejazd taxi", "Bilet kolejowy", "Wynajem busa", "Dostawa krajowa",
                     "Przesyłka paczkomatowa", "Fracht morski", "Transport międzynarodowy",
                     "Przeprowadzka biura", "Opłata drogowa", "Parking strzeżony", "Bilet lotniczy"],
        "dodatki": ["DPD", "InPost", "DHL", "Bolt", "PKP Intercity", "trasa Kraków-Wrocław", "UPS", "ekspres", "do 30 kg", "FedEx"],
    },
    "Telekomunikacja": {
        "jednostki": ["mies", "usł", "szt"],
        "cena": (20, 400),
        "produkty": ["Abonament telefoniczny", "Internet światłowodowy", "Pakiet danych mobilnych",
                     "Rozmowy międzynarodowe", "Karta SIM", "Abonament internetu LTE",
                     "Telefonia stacjonarna", "Usługa roamingu", "Numer infolinii", "Abonament VoIP",
                     "Telewizja kablowa", "Doładowanie telefonu", "Internet mobilny",
                     "Opłata za łącze", "Pakiet SMS"],
        "dodatki": ["Orange", "Play", "T-Mobile", "Plus", "Netia", "UPC", "300 Mb/s", "50 GB", "firmowy", "Vectra"],
    },
    "Materiały budowlane": {
        "jednostki": ["szt", "kg", "m2", "op"],
        "cena": (5, 600),
        "produkty": ["Cement portlandzki", "Farba lateksowa", "Płyta gipsowo-kartonowa", "Klej do płytek",
                     "Wkręty do drewna", "Pustak ceramiczny", "Wełna mineralna", "Panele podłogowe",
                     "Silikon sanitarny", "Gips szpachlowy", "Deska sosnowa", "Pianka montażowa",
                     "Grunt głęboko penetrujący", "Kołki rozporowe", "Taśma malarska"],
        "dodatki": ["25 kg", "Dulux", "Knauf", "Atlas", "Ceresit", "10 l", "biała", "Śnieżka", "Isover", "Tytan"],
    },
    "Szkolenia": {
        "jednostki": ["usł", "godz", "os"],
        "cena": (150, 5000),
        "produkty": ["Szkolenie BHP", "Kurs języka angielskiego", "Szkolenie z Excela", "Konferencja branżowa",
                     "Warsztaty sprzedażowe", "Kurs programowania Python", "Szkolenie RODO",
                     "Kurs pierwszej pomocy", "Webinar marketingowy", "Szkolenie z zarządzania",
                     "Coaching biznesowy", "Kurs księgowości", "Certyfikacja ISO",
                     "Szkolenie z obsługi wózka", "Studia podyplomowe"],
        "dodatki": ["online", "stacjonarne", "dla 10 osób", "2 dni", "poziom B2", "zaawansowany", "z certyfikatem", "grupowe", "indywidualne", "podstawowy"],
    },
}

LISTA_KATEGORII = list(KATEGORIE.keys())


def wszystkie_nazwy():
    """Zwraca listę (nazwa, kategoria): każdy produkt bez dodatku i z każdym dodatkiem."""
    dane = []
    for kategoria, opis in KATEGORIE.items():
        for produkt in opis["produkty"]:
            dane.append((produkt, kategoria))
            for dodatek in opis["dodatki"]:
                dane.append((f"{produkt} {dodatek}", kategoria))
    return dane


def losowa_pozycja():
    """Losuje jedną pozycję faktury: nazwa, kategoria, jednostka i cena netto."""
    kategoria = random.choice(LISTA_KATEGORII)
    opis = KATEGORIE[kategoria]
    nazwa = random.choice(opis["produkty"])
    if random.random() < 0.6:
        nazwa += " " + random.choice(opis["dodatki"])
    cena = round(random.uniform(*opis["cena"]), 2)
    return {"nazwa": nazwa, "kategoria": kategoria,
            "jednostka": random.choice(opis["jednostki"]), "cena_netto": cena}
