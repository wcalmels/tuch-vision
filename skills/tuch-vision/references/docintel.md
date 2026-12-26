# TUCH-Vision V0.15 — structured document intelligence (pre-beta)
Local-only, opt-in, deterministic checks. Use explicit first-line type and one
label:value pair per line. Supported headers: Invoice / Factura; Purchase order /
Orden de compra; Dispatch note / Guía de despacho; Contract / Contrato; Technical
report / Informe técnico. Contract/report checks only recognize metadata, not clauses,
validity or engineering conclusions. Charts, complex tables, multi-item invoices,
partial orders, discounts, tax rate, grouping separators, currency conversion,
rounding and authenticity are not supported. Do not infer applicability.
English amounts use decimal point, Spanish amounts decimal comma, no grouping
(up to 4 fractional digits); values must match exactly, no tolerance. Do not
preprocess ambiguous formats into compliant numbers without operator verification.

Example:
    Purchase order
    Document ID: PO-1
    Counterparty: Sample Supplier
    Quantity: 28
    Unit: t
    Unit price: 3000
    Currency: CLP
    Net amount: 84000

Invoice requires Order reference, Tax amount, Total amount in addition to fields
above; dispatch requires Document ID, Order reference, Counterparty, Quantity, Unit.
Contract requires Document ID, Counterparty, Subject, Date; technical report requires
Document ID, Subject, Date. Dates ISO YYYY-MM-DD. Spanish labels: Identificador,
Referencia orden, Contraparte, Cantidad, Unidad, Precio unitario, Moneda, Monto neto,
Monto impuesto, Monto total, Asunto, Fecha.

Copy manifest example into an authorized directory, point to existing inputs and run:
    python scripts/docintel.py --project /approved/project --manifest manifest.json --out result.json

Native-text PDF requires pdfinfo/pdftotext installed locally (max 5 pages);
image OCR requires --ocr and installed model. Scanned PDF with no text is blocked,
not silently OCRed. Text/PDF extraction can process Spanish without an OCR model.
No automatic installation, upload or fallback. Reports contain recognized field
values and must be treated as sensitive local data, even when checks pass.
Explicit links mean complete order settlement/dispatch, not inferred associations.
Check document and relation assumptions independently. Links are not proof of identity.
Optional --engines calls FlowCert digest crosscheck and TADE candidate metadata only,
with digest/counts, not source files. PhiCS remains editorial-only; no validated
commercial baseline. No autonomous strategy promotion.
