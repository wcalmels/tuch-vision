# V0.16 — line-item intelligence / partial reconciliation (pre-beta)
Use explicit first-line type and metadata, then a bounded table delimited by
Items: / Partidas: and End items / Fin partidas. Fields follow V0.15 conventions
except quantity, unit, unit price and line net belong in the table; order and
invoice metadata include currency and document net. Invoice also requires tax and
total; dispatch requires ID, reference and counterparty.
Example:
    Purchase order
    Document ID: PO-01
    Counterparty: Sample Supplier
    Currency: CLP
    Net amount: 86000
    Items:
    SKU | Quantity | Unit | Unit price | Net amount
    SALT | 28 | t | 3000 | 84000
    SEAL | 2 | unit | 1000 | 2000
    End items
Spanish header: Código | Cantidad | Unidad | Precio unitario | Monto neto.
Dispatch header omits price and net. Same header sequence mandatory.
Alternative aligned table uses at least two spaces between each column.
No grouping, currency conversion, tax-rate verification, discounts or credits;
single explicit row per SKU per document, no inferred row merging.
PDF requires native text; image OCR must be authorized and language installed.
No automatic links: operator declares disjoint groups with order, children and
open/closed claim. Compare by SKU within each group; invoice may not exceed
recorded dispatch, neither may exceed ordered quantity. Partial balances are
not failures unless closure claimed. Duplicated source bytes or document IDs
within type require review. Reject unknown SKUs, unit/price/currency discrepancies,
wrong references and malformed tables. Evidence line indices refer to extracted
text, not PDF visual coordinates. Output includes sensitive field values.
    python scripts/semantic.py --project /approved/project --manifest manifest.json --out result.json
Optional --ocr --shadow: English-only fixed PSM 4 and 11 shadow routes; no
automatic correction or promotion. Candidate requires exact typed agreement of
both routes and no conflict with surviving baseline fields/items. Same OCR
engine, not independent witnesses. Human review mandatory. --engines explicitly
enables FlowCert digest and TADE candidate metadata; PhiCS not calibrated for
commercial documents. No external service, automatic upload, production approval,
payment approval, authenticity verification or legal certification.
