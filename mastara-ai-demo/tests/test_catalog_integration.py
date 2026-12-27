from pathlib import Path
from tempfile import TemporaryDirectory
from shutil import copytree
import json
import unittest

from modules.m3_catalog.catalog_manager import DATA, update_catalog, lock
from modules.m3_catalog.importer import load
from modules.m3_catalog.local_importer import import_folder
from modules.m3_catalog.validator import Record


class Integration(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.main = self.root/"m3_catalog"
        self.raw = self.root/"idarati_raw"
        self.raw.mkdir()
        self.work = self.root/"idarati_processed"
        copytree(DATA/"idarati_processed/baseline", self.main)
        self.file = self.raw/"test.html"
        self.file.write_text("<h1>Simulation</h1><h2>Documents requis</h2><p>Photo</p>", "utf8")

    def test_publish_repeat_refresh(self):
        def run():
            return import_folder(self.raw, root=self.root, publish=True)
        self.assertTrue(run()["published"])
        self.assertEqual(len(load(self.main)[0].procedures),7)
        self.assertEqual(run()["cache_hits"],1)
        self.assertFalse(run()["published"])
        self.file.write_text("<h1>Simulation</h1><h2>Documents requis</h2><p>CNI</p>", "utf8")
        self.assertEqual(run()["actions"][0]["action"],"update")
        self.assertEqual(load(self.main)[0].procedures[-1].documents[0].document_id,"carte_identite")

    def test_partial_recovery(self):
        bad = self.raw/"bad.pdf"
        bad.write_bytes(b"bad")
        report = import_folder(self.raw,root=self.root,publish=True)
        self.assertTrue(report["errors"])
        self.assertFalse(report["published"])
        self.assertEqual(len(load(self.main)[0].procedures),6)
        bad.unlink()
        self.assertTrue(import_folder(self.raw,root=self.root,publish=True)["published"])

    def test_lock(self):
        with lock(self.work), self.assertRaises(FileExistsError):
            update_catalog([],root=self.root)

    def test_duplicate_existing_pdf(self):
        from modules.m3_catalog.local_importer import read_file
        x = read_file(DATA.parent/"03-DOCUMENTATION/administratif_arabe.pdf")
        report = update_catalog([x],root=self.root)
        self.assertEqual(report["actions"][0]["action"],"duplicate")
        self.assertEqual(report["catalog_size"],6)

    def test_five_records(self):
        from modules.m3_catalog.idarati_connector import EXAMPLES, import_procedures
        records, errors = import_procedures(EXAMPLES, offline=True)
        self.assertFalse(errors)
        report = update_catalog(records,root=self.root)
        self.assertEqual(report["idarati"],5)
        self.assertEqual(report["document_lines"],29)
        self.assertEqual(report["rules"],5)
        self.assertEqual(report["relations"],2)
        cat,_ = load(self.work/"candidate")
        self.assertEqual(len(cat.procedures),11)
        self.assertTrue(all(p.status=="draft" for p in cat.procedures))
        self.assertEqual(len(load(self.main)[0].procedures),6)
