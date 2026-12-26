"""Generate PDF-rendered synthetic bilingual fixtures; run native OCR, no external models."""
from __future__ import annotations
import argparse,json,tempfile,subprocess,sys
from pathlib import Path
from PIL import Image,ImageFilter
from pilot import run,preflight

TEXT={
"eng":[("Quality inspection","Batch 48195 - Seal intact","Net weight: 28.50 kg"),
("Figure 3. Temperature history","Start: 14.2 degrees C","End: 19.7 degrees C"),
("Manuscript editorial record","Chapter 4 - revision pending","Reference number 7201"),
("Equipment handover form","Inspected by sample operator","Pressure: 4.8 bar"),
("Stock dispatch confirmation","Reference number 10389","Total pallets: 16"),
("Laboratory worksheet","Sample AB-52","Reported value: 0.037 mm")],
"spa":[("Inspección de calidad","Lote 48195 - Sello íntegro","Peso neto: 28,50 kg"),
("Figura 3. Historial de temperatura","Inicio: 14,2 grados C","Fin: 19,7 grados C"),
("Registro editorial del manuscrito","Capítulo 4 - revisión pendiente","Referencia número 7201"),
("Acta de entrega de equipos","Revisión por operador de prueba","Presión: 4,8 bar"),
("Confirmación de despacho","Referencia número 10389","Total de palés: 16"),
("Hoja de laboratorio","Muestra AB-52","Valor medido: 0,037 mm")]
}
def fixtures(root):
    # Optional benchmark-only PDF renderer dependencies, not required by pilot.
    from reportlab.pdfgen import canvas
    from reportlab.lib.pagesizes import A4
    rows=[]
    for language,examples in TEXT.items():
        for i,lines in enumerate(examples):
            for variant in ("clean","degraded"):
                ident=f"{language}-{i+1}-{variant}";pdf=root/(ident+".pdf");image=root/(ident+".png")
                c=canvas.Canvas(str(pdf),pagesize=A4);c.setFont("Helvetica",18 if variant=="clean" else 12)
                c.setFillGray(0 if variant=="clean" else .36)
                for j,line in enumerate(lines):c.drawString(48,790-j*23,line)
                c.save()
                subprocess.run(["pdftoppm","-f","1","-l","1","-r","150" if variant=="clean" else "100","-png","-singlefile",str(pdf),str(root/ident)],check=True,timeout=30,capture_output=True)
                # crop to the upper content block, variant independently perturbed
                with Image.open(image) as im:
                    im=im.convert("L").crop((0,0,im.width,int(im.height*.19)))
                    if variant=="degraded":im=im.rotate((-1 if i%2 else 1)*3,resample=Image.Resampling.BICUBIC,fillcolor=255).filter(ImageFilter.GaussianBlur(.65))
                    im.save(image)
                truth=root/(ident+".txt");truth.write_text("\n".join(lines),encoding="utf8")
                rows.append({"id":ident,"image":image.name,"truth":truth.name,"language":language,"source_kind":"synthetic_render"})
    # No actual documents or private source content; synthetic samples only.
    p=root/"manifest.json";p.write_text(json.dumps({"schema":"vision-pilot-manifest/1","cases":rows}))
    return p
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("json",type=Path);a=p.parse_args()
    with tempfile.TemporaryDirectory(prefix="tuch-pilot-") as d:
        root=Path(d);manifest=fixtures(root);r=run(root,manifest)
    r["fixture_scope"]="24 synthetic PDF-rendered images, six text templates per language with clean/degraded variants; no real scans"
    with a.json.open("x",encoding="utf8") as f:json.dump(r,f,indent=2,ensure_ascii=False)
    print(json.dumps({"decision":r["decision"],"summary":r["summary"],"preflight":r["preflight"]},indent=2))
if __name__=="__main__":main()
