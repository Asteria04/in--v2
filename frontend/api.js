// Wspólne elementy dla wszystkich komponentów: komunikacja z serwerem, token, słowniki.

// Komponenty React-Bootstrap i hooki React - deklarowane raz, dostępne we wszystkich plikach .jsx
const { Alert, Badge, Button, ButtonGroup, Card, Col, Container, Form, InputGroup, Modal, Nav, Navbar,
        Row, Spinner, Tab, Table, Tabs } = ReactBootstrap;
const { useState, useEffect, useRef } = React;

const STATUSY = {
  PENDING:    { tekst: "Oczekuje",        kolor: "secondary" },
  PROCESSING: { tekst: "Przetwarzanie",   kolor: "info" },
  DONE:       { tekst: "Do weryfikacji",  kolor: "warning" },
  FAILED:     { tekst: "Błąd",            kolor: "danger" },
  APPROVED:   { tekst: "Zatwierdzony",    kolor: "success" },
};

// Token sesji trzymamy w localStorage, żeby odświeżenie strony nie wylogowywało.
function pobierzToken() {
  try { return localStorage.getItem("token"); } catch { return null; }
}
function ustawToken(token) {
  try { token ? localStorage.setItem("token", token) : localStorage.removeItem("token"); } catch {}
}

// Jedno miejsce do wysyłania żądań: dokleja token, zamienia błędy na wyjątki z polskim opisem.
// Przy błędzie walidacji (422) wyjątek ma też pole `pola`: { nazwa_pola: komunikat }.
async function api(sciezka, { metoda = "GET", dane, blob = false } = {}) {
  const naglowki = {};
  const token = pobierzToken();
  if (token) naglowki.Authorization = "Bearer " + token;
  let body;
  if (dane instanceof FormData) {
    body = dane;                     // pliki - przeglądarka sama ustawi Content-Type
  } else if (dane !== undefined) {
    body = JSON.stringify(dane);
    naglowki["Content-Type"] = "application/json";
  }
  const odp = await fetch("/api" + sciezka, { method: metoda, headers: naglowki, body });
  if (odp.status === 401 && token) {
    ustawToken(null);
    window.dispatchEvent(new Event("sesja-wygasla"));   // App pokaże ekran logowania
  }
  if (!odp.ok) {
    let j = {};
    try { j = await odp.json(); } catch {}
    const blad = new Error(typeof j.detail === "string" ? j.detail : `Błąd ${odp.status}`);
    blad.pola = j.pola || {};
    throw blad;
  }
  if (blob) return odp.blob();
  return (odp.headers.get("content-type") || "").includes("json") ? odp.json() : null;
}

// Pobranie pliku (eksport) - przez blob, bo zwykły link nie wyśle tokenu.
async function pobierzPlik(sciezka, nazwa) {
  const dane = await api(sciezka, { blob: true });
  const url = URL.createObjectURL(dane);
  const a = document.createElement("a");
  a.href = url;
  a.download = nazwa;
  a.click();
  URL.revokeObjectURL(url);
}

const zl = (x) => x == null ? "—" : Number(x).toLocaleString("pl-PL", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + " zł";
const data = (iso) => iso ? new Date(iso).toLocaleString("pl-PL") : "—";
