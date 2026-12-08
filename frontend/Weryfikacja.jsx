// Widok weryfikacji: po lewej podgląd faktury, po prawej edytowalny nagłówek i tabela pozycji.
// Zmiany są trzymane w stanie komponentu (useState) i wysyłane dopiero po „Zapisz zmiany”
// - tylko zmienione pola: nagłówek przez PUT /dokumenty/{id}/naglowek, każda pozycja przez PUT /pozycje/{id}.

const POLA_NAGLOWKA = [
  ["invoice_number", "Numer faktury"], ["issue_date", "Data wystawienia"], ["sale_date", "Data sprzedaży"],
  ["seller_name", "Sprzedawca"], ["seller_nip", "NIP sprzedawcy"],
  ["buyer_name", "Nabywca"], ["buyer_nip", "NIP nabywcy"],
  ["net_total", "Suma netto"], ["vat_total", "Suma VAT"], ["gross_total", "Suma brutto"],
];
const POLA_POZYCJI = [
  ["name", "Nazwa"], ["quantity", "Ilość"], ["unit", "J.m."], ["unit_price_net", "Cena netto"],
  ["vat_rate", "VAT %"], ["net_value", "Netto"], ["gross_value", "Brutto"],
];
const LICZBOWE = ["net_total", "vat_total", "gross_total", "quantity", "unit_price_net", "net_value", "gross_value"];
const DATY = ["issue_date", "sale_date"];

// wartość z pola formularza -> wartość do API ("" -> null, "12,5" -> "12.5").
// Poprawność (np. „abc” w kwocie) sprawdza serwer - zwraca 422 z komunikatem dla pola.
function doApi(pole, wartosc) {
  if (wartosc === "" || wartosc == null) return null;
  if (LICZBOWE.includes(pole)) return String(wartosc).replace(",", ".");
  if (pole === "category_id") return Number(wartosc);
  return wartosc;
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
  const [bledyPol, setBledyPol] = useState({});   // { naglowek: {pole: komunikat}, [id pozycji]: {...} }
  const [blad, setBlad] = useState(null);
  const [info, setInfo] = useState(null);
  const [czeka, setCzeka] = useState(false);

  async function wczytaj() {
    try {
      const d = await api(`/dokumenty/${id}`);
      setDok(d);
      setNaglowek({ ...(d.header || {}) });
      setPozycje(d.items.map((p) => ({ ...p })));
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
  const prog = dok.confidence_threshold;
  const oryginal = Object.fromEntries(dok.items.map((p) => [p.id, p]));
  const zmianyNaglowka = Object.fromEntries(POLA_NAGLOWKA
    .filter(([k]) => rozne(naglowek[k], dok.header?.[k])).map(([k]) => [k, doApi(k, naglowek[k])]));
  const zmianyPozycji = pozycje.map((p) => [p.id, Object.fromEntries([...POLA_POZYCJI, ["category_id"]]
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
      setBlad(Object.keys(err.pola || {}).length ? "Zapis przerwany – popraw zaznaczone pola. " + err.message : err.message);
    } finally {
      setCzeka(false);
    }
  }

  // wysyła jedno żądanie; przy błędzie 422 zapamiętuje komunikaty dla pól i przerywa zapis
  async function wyslij(klucz, sciezka, zmiany) {
    try {
      await api(sciezka, { metoda: "PUT", dane: zmiany });
    } catch (err) {
      if (Object.keys(err.pola || {}).length) setBledyPol((b) => ({ ...b, [klucz]: err.pola }));
      throw err;
    }
  }

  async function zapiszZmiany() {
    setBledyPol({});
    if (Object.keys(zmianyNaglowka).length) {
      await wyslij("naglowek", `/dokumenty/${id}/naglowek`, zmianyNaglowka);
    }
    for (const [itemId, zmiany] of zmianyPozycji) {
      await wyslij(itemId, `/pozycje/${itemId}`, zmiany);
    }
    await wczytaj();
  }

  const zapisz = () => wykonaj(zapiszZmiany, "Zapisano zmiany");
  const zatwierdz = () => wykonaj(async () => {
    if (saZmiany) await zapiszZmiany();   // niezapisane zmiany są najpierw zapisywane
    await api(`/dokumenty/${id}/zatwierdz`, { metoda: "POST" });
    await wczytaj();
  }, "Dokument zatwierdzony");

  // dodanie i usunięcie pozycji działają od razu, bez czekania na „Zapisz”
  const dodajPozycje = () => wykonaj(async () => {
    const nowa = await api(`/dokumenty/${id}/pozycje`, { metoda: "POST" });
    setDok({ ...dok, items: [...dok.items, nowa] });
    setPozycje([...pozycje, { ...nowa }]);
  });
  const usunPozycje = (p) => confirm(`Usunąć pozycję „${p.name || "bez nazwy"}”?`) && wykonaj(async () => {
    await api(`/pozycje/${p.id}`, { metoda: "DELETE" });
    setDok({ ...dok, items: dok.items.filter((x) => x.id !== p.id) });
    setPozycje(pozycje.filter((x) => x.id !== p.id));
  });

  // edycja pola usuwa jego komunikat o błędzie
  function bezBledu(klucz, pole) {
    if (!bledyPol[klucz]?.[pole]) return;
    const { [pole]: _, ...reszta } = bledyPol[klucz];
    setBledyPol({ ...bledyPol, [klucz]: reszta });
  }
  const zmienNaglowek = (pole, wartosc) => { setNaglowek({ ...naglowek, [pole]: wartosc }); bezBledu("naglowek", pole); };
  const zmienPozycje = (i, pole, wartosc) => {
    setPozycje(pozycje.map((p, j) => j === i ? { ...p, [pole]: wartosc } : p));
    bezBledu(pozycje[i].id, pole);
  };

  const sumaPozycji = pozycje.reduce((s, p) => s + (Number(doApi("gross_value", p.gross_value)) || 0), 0);
  const sumaNaglowka = naglowek.gross_total === "" || naglowek.gross_total == null ? null : Number(doApi("gross_total", naglowek.gross_total));
  const sumyRozne = edycja && sumaNaglowka != null && !isNaN(sumaNaglowka) && pozycje.length > 0
    && Math.abs(sumaPozycji - sumaNaglowka) > 0.01;

  return (
    <>
      <div className="d-flex flex-wrap align-items-center gap-2 mb-3">
        <Button variant="outline-secondary" onClick={() => {
          if (!saZmiany || confirm("Masz niezapisane zmiany. Wyjść mimo to?")) onWroc();
        }}>← Dokumenty</Button>
        <h2 className="h5 mb-0 me-2">{dok.filename}</h2>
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
      {wToku && <Alert variant="info"><Spinner size="sm" className="me-2" />Trwa odczyt dokumentu ({dok.ocr_engine || "OCR"}). To może potrwać około minuty na stronę.</Alert>}
      {dok.status === "FAILED" && <Alert variant="danger">Przetwarzanie nie powiodło się: {dok.error_message}</Alert>}
      {dok.status === "APPROVED" && <Alert variant="success">Dokument jest zatwierdzony i nie można go już edytować.</Alert>}

      <Row className="g-3">
        <Col lg={5}>
          <Podglad id={id} liczbaStron={dok.page_count || 1} />
        </Col>
        <Col lg={7}>
          <Card className="mb-3">
            <Card.Header>Dane faktury</Card.Header>
            <Card.Body>
              <Row className="g-2">
                {POLA_NAGLOWKA.map(([k, etykieta]) => {
                  const komunikat = bledyPol.naglowek?.[k];
                  const nieodczytane = edycja && (dok.header?.[k] == null || dok.header?.[k] === "");
                  return (
                    <Col key={k} sm={6}>
                      <Form.Group>
                        <Form.Label className="small text-muted mb-0">{etykieta}</Form.Label>
                        <Form.Control size="sm" disabled={!edycja} value={naglowek[k] ?? ""}
                                      type={DATY.includes(k) ? "date" : "text"}
                                      inputMode={LICZBOWE.includes(k) ? "decimal" : undefined}
                                      isInvalid={!!komunikat}
                                      className={nieodczytane ? "niska-pewnosc" : ""}
                                      title={nieodczytane ? "Nie udało się odczytać tego pola" : undefined}
                                      onChange={(e) => zmienNaglowek(k, e.target.value)} />
                        <Form.Control.Feedback type="invalid">{komunikat}</Form.Control.Feedback>
                      </Form.Group>
                    </Col>
                  );
                })}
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
                    <th>Lp.</th>
                    {POLA_POZYCJI.map(([k, etykieta]) => <th key={k}>{etykieta}</th>)}
                    <th>Kategoria</th>
                    {edycja && <th></th>}
                  </tr>
                </thead>
                <tbody>
                  {pozycje.length === 0 && (
                    <tr><td colSpan={10} className="text-center text-muted py-3">Brak pozycji</td></tr>
                  )}
                  {pozycje.map((p, i) => {
                    const bledy = bledyPol[p.id] || {};
                    const niepewnaKategoria = !p.is_verified && p.confidence != null && p.confidence < prog;
                    const niepewnyOdczyt = p.ocr_confidence != null && p.ocr_confidence < prog;
                    return (
                      <tr key={p.id}>
                        <td className="text-muted small">{p.position_no}</td>
                        {POLA_POZYCJI.map(([k]) => (
                          <td key={k} className={k === "name" ? "kolumna-nazwa" : ""}>
                            <Form.Control size="sm" disabled={!edycja} value={p[k] ?? ""} isInvalid={!!bledy[k]}
                                          inputMode={LICZBOWE.includes(k) ? "decimal" : undefined}
                                          className={k === "name" && niepewnyOdczyt ? "niska-pewnosc" : ""}
                                          title={k === "name" && p.ocr_confidence != null ? `Pewność odczytu OCR: ${Math.round(p.ocr_confidence * 100)}%` : undefined}
                                          onChange={(e) => zmienPozycje(i, k, e.target.value)} />
                            <Form.Control.Feedback type="invalid">{bledy[k]}</Form.Control.Feedback>
                          </td>
                        ))}
                        <td className="kolumna-kategoria">
                          <Form.Select size="sm" disabled={!edycja} value={p.category_id ?? ""} isInvalid={!!bledy.category_id}
                                       className={niepewnaKategoria ? "niska-pewnosc" : ""}
                                       onChange={(e) => zmienPozycje(i, "category_id", e.target.value)}>
                            <option value="">— bez kategorii —</option>
                            {kategorie.map((k) => <option key={k.id} value={k.id}>{k.name}</option>)}
                          </Form.Select>
                          <div className="small text-muted">
                            {p.is_verified ? "ustawiona ręcznie" : p.confidence != null ? `pewność ${Math.round(p.confidence * 100)}%` : ""}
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
            Żółte tło: pole nieodczytane albo pewność kategorii lub odczytu OCR niższa niż {Math.round(prog * 100)}% – warto sprawdzić.
            Poprawione kategorie system zapamiętuje i uczy się na nich.
          </div>
        </Col>
      </Row>
    </>
  );
}
