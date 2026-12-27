import json
import unittest
from unittest.mock import patch

from modules.m3_catalog import catalog_v2 as v
from modules.m3_catalog.schema import Catalog, Sources
from modules.m3_catalog.importer import load


def read(name):
    return (v.OUT / (name + "_v2.json")).read_bytes()


class VersionTwo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cat = Catalog.model_validate_json(read("procedures"))
        cls.src = Sources.model_validate_json(read("sources"))
        cls.audit = json.loads(read("review"))
        cls.meta = json.loads(read("metadata"))
        cls.new = [x for x in cls.cat.procedures if x.source=="idarati"]

    def test_provenance(self):
        self.src.check(self.cat)
        self.assertEqual([str(p.source_url) for p in self.new], v.URLS)
        self.assertEqual(len(set(v.URLS)),20)
        self.assertTrue(all(p.status=="draft" and p.documents for p in self.new))
        self.assertEqual(len(self.meta["m1"]),20)

    def test_original_order(self):
        original,_ = load(v.OUT)
        self.assertEqual(original.procedures[:6], self.cat.procedures[:6])
        self.assertEqual([str(p.source_url) for p in original.procedures[6:11]],v.EXAMPLES)

    def test_review(self):
        decisions = self.audit["initial_review"]
        self.assertEqual(len({(a["url"],a["line"]) for a in decisions}),15)
        self.assertEqual(sum(a["decision"]=="validation_humaine" for a in decisions),12)
        for proc, rec in zip(self.new,self.meta["records"],strict=True):
            blocked = {d["document_id"] for d in rec["documents"] if d["review"]}
            self.assertFalse(blocked.intersection(d.document_id for d in proc.documents))

    def test_exclusive_choices(self):
        for idx,field in [(0,"preuve_residence"),(2,"bien_immatricule")]:
            proc = self.new[idx]
            for option in next(q.options for q in proc.questions if q.id==field):
                matches = [d for d in proc.documents if d.condition and d.condition.field==field and d.condition.value==option]
                self.assertEqual(len(matches),1)
        for idx in [5,6]:
            self.assertNotIn("Ancien passeport",[d.name for d in self.new[idx].documents])
        self.assertTrue(all(d.condition.field=="motif_cni" for d in self.new[9].documents))
        self.assertFalse(next(d for d in self.new[19].documents if d.document_id=="certificat_scolarite").mandatory)

    def test_edges(self):
        refs = {p.procedure_id:str(p.source_url) for p in self.new}
        edges = self.meta["relations"]
        self.assertEqual(len({(e["procedure_id"],e["related_procedure_id"]) for e in edges}),10)
        for e in edges:
            self.assertEqual(refs[e["procedure_id"]],e["source_url"])
            self.assertIn(e["related_procedure_id"],refs)
            self.assertTrue(e["evidence"])

    def test_offline(self):
        with patch("requests.get",side_effect=AssertionError("réseau")):
            rows, audit = v.collect(False)
        self.assertEqual([x.project() for x in rows],self.new)
        self.assertEqual(audit,self.audit["initial_review"])

    def test_changed_text(self):
        with patch.object(v,"SIGNATURES",["different"]*20):
            with self.assertRaisesRegex(ValueError,"Fiche modifiée"):
                v.collect(False)
