import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import fitz
from pydantic import ValidationError

from modules.m3_catalog.idarati_connector import EXAMPLES, check_url, import_procedure, import_procedures
from modules.m3_catalog.idarati_extractor import extract_procedure, html_text
from modules.m3_catalog.local_importer import read_file
from modules.m3_catalog.public_facts import reduce_public
from modules.m3_catalog.validator import Record

ROOT = Path(__file__).resolve().parents[1]


class Extract(unittest.TestCase):
    def test_offline_no_network(self):
        with patch("requests.get", side_effect=AssertionError("network")):
            rows, errors = import_procedures(EXAMPLES + EXAMPLES, offline=True)
        self.assertFalse(errors)
        self.assertEqual(len(rows), 5)

    def test_offline_miss(self):
        with TemporaryDirectory() as folder, self.assertLogs("idarati", level="WARNING"):
            records, errors = import_procedures(EXAMPLES[:1], offline=True, work=Path(folder))
            self.assertEqual(records, [])
            self.assertIn("FileNotFoundError", errors[0]["error"])

    def test_m1_models(self):
        from modules.m3_catalog.catalog_manager import as_m1
        rows, _ = import_procedures(EXAMPLES, offline=True)
        for x in rows:
            y = as_m1(x)
            self.assertEqual(y.id, x.procedure_id)
            self.assertEqual(len(y.conditions),len(x.questions))
            self.assertEqual(len(y.required_documents),len(x.project().documents))

    def test_live_sample_replay(self):
        item = Record.model_validate_json((ROOT/"data/idarati_processed/cache"/(EXAMPLES[0].split("/")[-1]+".json")).read_bytes())
        self.assertEqual(item.fees, "Gratuit")
        self.assertEqual(len(item.documents), 3)
        self.assertEqual(item.documents[2].original_condition, "pour les militaires")
        self.assertEqual(item.project().documents[0].document_id, "photo_identite")
        self.assertIn("الدرك", item.name_ar)

    def test_restrict_urls(self):
        for u in ["http://idarati.ma", EXAMPLES[0]+"?url=x", EXAMPLES[0].replace("ma/","ma.invalid/")]:
            with self.assertRaises(ValueError):
                check_url(u)
        with self.assertRaises(ValueError):
            import_procedures(EXAMPLES+[EXAMPLES[0][:-1]+"1"])

    def test_local_html(self):
        html = "<main><h1>Fiche test</h1><h2>Documents requis</h2><ul><li>Copie de la CNI pour les Marocains</li><li>Carte de séjour pour les étrangers résidant au Maroc</li><li>Photo facultative</li></ul></main>"
        x = extract_procedure(html_text(html), reference="test.html")
        self.assertEqual(len(x.documents), 3)
        self.assertEqual(len(x.questions), 1)
        self.assertEqual(x.documents[1].condition.value, "etranger_resident")
        self.assertEqual(x.documents[0].document_id, "carte_identite")
        self.assertFalse(x.documents[-1].mandatory)
        self.assertIsNone(x.fees)
        self.assertIsNone(x.documents[0].validity_days)

    def test_arabic(self):
        item = extract_procedure("اختبار\nالوثائق المطلوبة\nنسخة من البطاقة الوطنية\nشهادة للقاصرين\nالرسوم: مجانا", reference="test.pdf")
        self.assertEqual(item.name_ar, "اختبار")
        self.assertEqual(item.documents[0].document_id,"carte_identite")
        self.assertEqual(item.documents[1].condition.field,"mineur")
        self.assertEqual(item.fees,"مجانا")

    def test_local_pdf(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)/"input.pdf"
            with fitz.open() as pdf:
                pdf.new_page().insert_text((50,50),"Test PDF\nDocuments requis\n2 copies du formulaire\nCertificat valable 20 jours")
                pdf.save(path)
            item = read_file(path)
            self.assertEqual(item.documents[0].copies,2)
            self.assertEqual(item.documents[1].validity_days,20)

    def test_pdf_form(self):
        x = read_file(ROOT/"03-DOCUMENTATION/administratif_arabe.pdf")
        self.assertEqual(x.procedure_id,"PROC_001")
        self.assertEqual(len(x.documents),4)
        self.assertTrue(all(d.condition and d.evidence for d in x.documents))

    def test_dynamic_response(self):
        with self.assertRaises(ValueError):
            extract_procedure("Accueil\nNavigation",reference="test")

    def test_live_parser(self):
        text = "Titre\nLa traduction est fournie\nAdministration test\nDocuments requis\nCopie du constat d’alignement, si la construction projetée est contiguë à une voie publique\nA ou B\nCoût\nGratuit"
        x = reduce_public(extract_procedure(text,reference="test",url=EXAMPLES[2]),Path("absent"))
        self.assertEqual(x.project().documents[0].condition.field,"voie_publique")
        self.assertIsNone(x.documents[1].mandatory)
        self.assertEqual(len(x.project().documents),1)
        raw = x.model_dump(mode="json")
        raw["status"] = "validated"
        with self.assertRaises(ValidationError):
            Record.model_validate_json(json.dumps(raw))
