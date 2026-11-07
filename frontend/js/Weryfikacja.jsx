// Widok weryfikacji: po lewej podgląd faktury, po prawej edytowalny nagłówek i tabela pozycji.

const POLA_NAGLOWKA = [
  ["numer", "Numer faktury"], ["data_wystawienia", "Data wystawienia"], ["data_sprzedazy", "Data sprzedaży"],
  ["sprzedawca", "Sprzedawca"], ["nip_sprzedawcy", "NIP sprzedawcy"],
  ["nabywca", "Nabywca"], ["nip_nabywcy", "NIP nabywcy"],
  ["suma_netto", "Suma netto"], ["suma_vat", "Suma VAT"], ["suma_brutto", "Suma brutto"],
];
const POLA_POZYCJI = [
  ["nazwa", "Nazwa"], ["ilosc", "Ilość"], ["jednostka", "J.m."], ["cena_netto", "Cena netto"],
  ["vat", "VAT %"], ["wartosc_netto", "Netto"], ["wartosc_brutto", "Brutto"],
];
const LICZBOWE = ["suma_netto", "suma_vat", "suma_brutto", "ilosc", "cena_netto", "vat", "wartosc_netto", "wartosc_brutto"];

// wartość z pola formularza -> wartość do API ("" -> null, "12,5" -> 12.5)
function doApi(pole, wartosc) {
  if (!LICZBOWE.includes(pole)) return wartosc ?? null;
  if (wartosc === "" || wartosc == null) return null;
  const liczba = Number(String(wartosc).replace(",", "."));
  return pole === "vat" ? Math.round(liczba) : liczba;
}
const rozne = (a, b) => String(a ?? "") !== String(b ?? "");

function Podglad({ id, liczbaStron }) {
  const [strona, setStrona] = useState(0);
  const [url, setUrl] = useState(null);

  useEffect(() => {
    let adres = null;
    api(`/dokumenty/${id}/podglad/${strona}`, { blob: true })
      .then((b) => { adres = URL.createObjectURL(b); setUrl(adres); })
      .catch(() => setUrl(null));
    return () => adres && URL.revokeObjectURL(adres);
  }, [id, strona, liczbaStron]);

  return (
    <>
      {liczbaStron > 1 && (
        <ButtonGroup size="sm" className="mb-2">
          {Array.from({ length: liczbaStron }, (_, i) => (
            <Button key={i} variant={i === strona ? "primary" : "outline-primary"} onClick={() => setStrona(i)}>
              Strona {i + 1}
            </Button>
          ))}
        </ButtonGroup>
      )}
      <div className="podglad">
        {url ? <img src={url} alt="Podgląd faktury" /> : <div className="p-5 text-center text-muted">Podgląd niedostępny</div>}
      </div>
    </>
  );
}

function Weryfikacja({ id, onWroc }) {
  const [dok, setDok] = useState(null);           // stan z serwera (punkt odniesienia dla zmian)
  const [naglowek, setNaglowek] = useState({});   // edytowana kopia
  const [pozycje, setPozycje] = useState([]);     // edytowana kopia
  const [kategorie, setKategorie] = useState([]);
  const [blad, setBlad] = useState(null);
  const [info, setInfo] = useState(null);
  const [czeka, setCzeka] = useState(false);

  async function wczytaj() {
    try {
      const d = await api(`/dokumenty/${id}`);
      setDok(d);
      setNaglowek({ ...(d.naglowek || {}) });
      setPozycje(d.pozycje.map((p) => ({ ...p })));
    } catch (err) {
      setBlad(err.message);
    }
  }

  useEffect(() => {
    wczytaj();
    api("/kategorie").then(setKategorie).catch((err) => setBlad(err.message));
  }, [id]);

  // dokument jeszcze w przetwarzaniu - sprawdzamy co 3 s
  const wToku = dok && (dok.status === "PENDING" || dok.status === "PROCESSING");
  useEffect(() => {
    if (!wToku) return;
    const t = setInterval(wczytaj, 3000);
    return () => clearInterval(t);
  }, [wToku]);

  if (!dok) return blad ? <Alert variant="danger">{blad}</Alert> : <Spinner />;

  const edycja = dok.status === "DONE";
  const oryginal = Object.fromEntries(dok.pozycje.map((p) => [p.id, p]));
  const zmianyNaglowka = Object.fromEntries(POLA_NAGLOWKA
    .filter(([k]) => rozne(naglowek[k], dok.naglowek?.[k])).map(([k]) => [k, doApi(k, naglowek[k])]));
  const zmianyPozycji = pozycje.map((p) => [p.id, Object.fromEntries([...POLA_POZYCJI, ["kategoria"]]
    .filter(([k]) => rozne(p[k], oryginal[p.id]?.[k])).map(([k]) => [k, doApi(k, p[k])]))])
    .filter(([, z]) => Object.keys(z).length);
  const saZmiany = Object.keys(zmianyNaglowka).length > 0 || zmianyPozycji.length > 0;

  async function wykonaj(akcja, komunikat) {
    setCzeka(true);
    setBlad(null);
    setInfo(null);
    try {
      await akcja();
      if (komunikat) setInfo(komunikat);
    } catch (err) {
      setBlad(err.message);
    } finally {
      setCzeka(false);
    }
  }

  async function zapiszZmiany() {
    if (Object.keys(zmianyNaglowka).length) {
      await api(`/dokumenty/${id}/naglowek`, { metoda: "PUT", dane: zmianyNaglowka });
    }
    for (const [itemId, zmiany] of zmianyPozycji) {
      await api(`/pozycje/${itemId}`, { metoda: "PUT", dane: zmiany });
    }
    await wczytaj();
  }

  const zapisz = () => wykonaj(zapiszZmiany, "Zapisano zmiany");
  const zatwierdz = () => wykonaj(async () => {
    if (saZmiany) await zapiszZmiany();
    await api(`/dokumenty/${id}/zatwierdz`, { metoda: "POST" });
    await wczytaj();
  }, "Dokument zatwierdzony");

  // dodanie i usunięcie pozycji działają od razu, bez czekania na „Zapisz”
  const dodajPozycje = () => wykonaj(async () => {
    const nowa = await api(`/dokumenty/${id}/pozycje`, { metoda: "POST" });
    setDok({ ...dok, pozycje: [...dok.pozycje, nowa] });
    setPozycje([...pozycje, { ...nowa }]);
  });
  const usunPozycje = (p) => confirm(`Usunąć pozycję „${p.nazwa || "bez nazwy"}”?`) && wykonaj(async () => {
    await api(`/pozycje/${p.id}`, { metoda: "DELETE" });
    setDok({ ...dok, pozycje: dok.pozycje.filter((x) => x.id !== p.id) });
    setPozycje(pozycje.filter((x) => x.id !== p.id));
  });

  const zmienPozycje = (i, pole, wartosc) => setPozycje(pozycje.map((p, j) => j === i ? { ...p, [pole]: wartosc } : p));

  const sumaPozycji = pozycje.reduce((s, p) => s + (Number(doApi("wartosc_brutto", p.wartosc_brutto)) || 0), 0);
  const sumaNaglowka = doApi("suma_brutto", naglowek.suma_brutto);
  const sumyRozne = edycja && sumaNaglowka != null && pozycje.length > 0 && Math.abs(sumaPozycji - sumaNaglowka) > 0.01;

  return (
    <>
      <div className="d-flex flex-wrap align-items-center gap-2 mb-3">
        <Button variant="outline-secondary" onClick={() => {
          if (!saZmiany || confirm("Masz niezapisane zmiany. Wyjść mimo to?")) onWroc();
        }}>← Dokumenty</Button>
        <h2 className="h5 mb-0 me-2">{dok.nazwa}</h2>
        <Badge bg={STATUSY[dok.status].kolor} text={dok.status === "DONE" ? "dark" : undefined}>{STATUSY[dok.status].tekst}</Badge>
        <div className="ms-auto d-flex flex-wrap gap-2">
          {edycja && <Button variant="primary" disabled={!saZmiany || czeka} onClick={zapisz}>Zapisz zmiany</Button>}
          {edycja && <Button variant="success" disabled={czeka} onClick={zatwierdz}>Zatwierdź</Button>}
          {(dok.status === "DONE" || dok.status === "APPROVED") && (
            <ButtonGroup>
              <Button variant="outline-dark" onClick={() => pobierzPlik(`/dokumenty/${id}/eksport?format=csv`, `faktura_${id}.csv`).catch((e) => setBlad(e.message))}>CSV</Button>
              <Button variant="outline-dark" onClick={() => pobierzPlik(`/dokumenty/${id}/eksport?format=json`, `faktura_${id}.json`).catch((e) => setBlad(e.message))}>JSON</Button>
            </ButtonGroup>
          )}
        </div>
      </div>

      {blad && <Alert variant="danger" dismissible onClose={() => setBlad(null)}>{blad}</Alert>}
      {info && <Alert variant="success" dismissible onClose={() => setInfo(null)}>{info}</Alert>}
      {wToku && <Alert variant="info"><Spinner size="sm" className="me-2" />Trwa odczyt dokumentu ({dok.silnik_ocr || "OCR"}). To może potrwać około minuty na stronę.</Alert>}
      {dok.status === "FAILED" && <Alert variant="danger">Przetwarzanie nie powiodło się: {dok.blad}</Alert>}
      {dok.status === "APPROVED" && <Alert variant="success">Dokument jest zatwierdzony i nie można go już edytować.</Alert>}

      <Row className="g-3">
        <Col lg={5}>
          <Podglad id={id} liczbaStron={dok.liczba_stron || 1} />
        </Col>
        <Col lg={7}>
          <Card className="mb-3">
            <Card.Header>Dane faktury</Card.Header>
            <Card.Body>
              <Row className="g-2">
                {POLA_NAGLOWKA.map(([k, etykieta]) => (
                  <Col key={k} sm={6}>
                    <Form.Group>
                      <Form.Label className="small text-muted mb-0">{etykieta}</Form.Label>
                      <Form.Control size="sm" disabled={!edycja} value={naglowek[k] ?? ""}
                                    inputMode={LICZBOWE.includes(k) ? "decimal" : undefined}
                                    onChange={(e) => setNaglowek({ ...naglowek, [k]: e.target.value })} />
                    </Form.Group>
                  </Col>
                ))}
              </Row>
            </Card.Body>
          </Card>

          <Card>
            <Card.Header className="d-flex align-items-center">
              Pozycje ({pozycje.length})
              {edycja && <Button size="sm" variant="outline-primary" className="ms-auto" onClick={dodajPozycje}>+ Dodaj pozycję</Button>}
            </Card.Header>
            <Card.Body className="p-0">
              {sumyRozne && (
                <Alert variant="warning" className="m-2 py-2 small">
                  Suma brutto pozycji ({zl(sumaPozycji)}) różni się od sumy brutto faktury ({zl(sumaNaglowka)}). Sprawdź pozycje.
                </Alert>
              )}
              <Table size="sm" responsive className="tabela-pozycji mb-0">
                <thead>
                  <tr>
                    {POLA_POZYCJI.map(([k, etykieta]) => <th key={k}>{etykieta}</th>)}
                    <th>Kategoria</th>
                    {edycja && <th></th>}
                  </tr>
                </thead>
                <tbody>
                  {pozycje.length === 0 && (
                    <tr><td colSpan={9} className="text-center text-muted py-3">Brak pozycji</td></tr>
                  )}
                  {pozycje.map((p, i) => {
                    const niepewna = !p.kategoria_reczna && p.pewnosc != null && p.pewnosc < dok.prog_pewnosci;
                    const kategorieDoWyboru = kategorie.map((k) => k.nazwa);
                    if (p.kategoria && !kategorieDoWyboru.includes(p.kategoria)) kategorieDoWyboru.push(p.kategoria);
                    return (
                      <tr key={p.id}>
                        {POLA_POZYCJI.map(([k]) => (
                          <td key={k} className={k === "nazwa" ? "kolumna-nazwa" : ""}>
                            <Form.Control size="sm" disabled={!edycja} value={p[k] ?? ""}
                                          className={k === "nazwa" && p.pewnosc_ocr != null && p.pewnosc_ocr < 0.8 ? "niska-pewnosc" : ""}
                                          title={k === "nazwa" && p.pewnosc_ocr != null ? `Pewność odczytu OCR: ${Math.round(p.pewnosc_ocr * 100)}%` : undefined}
                                          onChange={(e) => zmienPozycje(i, k, e.target.value)} />
                          </td>
                        ))}
                        <td className="kolumna-kategoria">
                          <Form.Select size="sm" disabled={!edycja} value={p.kategoria ?? ""}
                                       className={niepewna ? "niska-pewnosc" : ""}
                                       onChange={(e) => zmienPozycje(i, "kategoria", e.target.value)}>
                            <option value="">— wybierz —</option>
                            {kategorieDoWyboru.map((k) => <option key={k} value={k}>{k}</option>)}
                          </Form.Select>
                          <div className="small text-muted">
                            {p.kategoria_reczna ? "ustawiona ręcznie" : p.pewnosc != null ? `pewność ${Math.round(p.pewnosc * 100)}%` : ""}
                          </div>
                        </td>
                        {edycja && (
                          <td>
                            <Button size="sm" variant="outline-danger" title="Usuń pozycję" onClick={() => usunPozycje(p)}>✕</Button>
                          </td>
                        )}
                      </tr>
                    );
                  })}
                </tbody>
              </Table>
            </Card.Body>
          </Card>
          <div className="small text-muted mt-2">
            Żółte tło: niska pewność kategorii (poniżej {Math.round(dok.prog_pewnosci * 100)}%) lub odczytu OCR – warto sprawdzić.
            Poprawione kategorie system zapamiętuje i uczy się na nich.
          </div>
        </Col>
      </Row>
    </>
  );
}
