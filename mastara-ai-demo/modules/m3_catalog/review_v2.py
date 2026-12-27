"""Décisions de lecture limitées aux versions effectivement comparées."""
from .schema import Question, Condition
from .validator import Piece

# Les numéros sont les positions (base 1) des lignes dans la rubrique officielle.
NOTES = {
    0: {
        1: "Une seule preuve parmi la déclaration sur l’honneur et la dernière facture eau/électricité.",
        3: "Portée incertaine de la restriction aux militaires sur les deux attestations.",
    },
    1: {1: "Quatre modes de preuve, dont une référence de registre sans fichier. Ne pas imposer un téléversement."},
    2: {
        1: "Une demande signée. Les options concernent le signataire et ne créent pas trois pièces.",
        2: "Liste des bâtiments concernés par le dossier télécom interrompue.",
        3: "Fin des prescriptions du plan de construction absente.",
        4: "Référence du décret de sécurité incendie incomplète.",
        5: "Cas de modification, renouvellement ou lotissement. Solution de remplacement coupée.",
        8: "Titre de propriété ou preuve équivalente du droit de construire. Équivalence à apprécier.",
        9: "Référence du décret de performance énergétique interrompue.",
        10: "Le statut foncier détermine le type de plan. Deux branches exclusives.",
        12: "Le cas échéant ne précise pas le déclencheur du plan de situation.",
        13: "Nombre de copies et services payants applicables non précisés.",
    },
    4: {
        2: "Trois alternatives d’état civil. Portée des six mois et du bilinguisme à confirmer.",
        5: "Liste ouverte de justificatifs de résidence. Équivalence à apprécier, notamment pour le mineur.",
    },
}


def split_rule(item, old, field, label, variants):
    item.questions.append(Question(id=field, label=label, options=list(variants)))
    pos = item.documents.index(old)
    item.documents[pos:pos+1] = [
        Piece(document_id=code, name=name, mandatory=True, evidence=old.evidence,
              original_condition=phrase, condition=Condition(field=field, operator="eq", value=value))
        for value, (code, name, phrase) in variants.items()
    ]


def review_initial(item, index, baseline):
    findings = []
    if index not in NOTES:
        return findings
    if item.fingerprint != baseline.fingerprint:
        raise ValueError(f"Source modifiée, réexaminer les lignes de {item.procedure_id}")
    for line, note in sorted(NOTES[index].items(), reverse=True):
        d = item.documents[line-1]
        if not d.review or d.evidence != f"Documents requis, ligne {line}":
            raise ValueError("Décalage dans la rubrique des pièces")
        resolved = False
        if (index,line) == (0,1):
            split_rule(item, d, "preuve_residence", "Quelle preuve de résidence présentez-vous ?", {
                "declaration": ("declaration_residence", "Déclaration de résidence sur l’honneur", "Déclaration sur l’honneur de résidence"),
                "facture": ("facture_eau_electricite", "Dernière facture acquittée d’eau et d’électricité", "dernière facture de paiement des frais de consommation d’eau et d’électricité")})
            resolved = True
        elif (index,line) == (2,1):
            d.name = "Demande signée par le demandeur, l’architecte concepteur ou un mandataire (annexe 5)"
            d.document_id = "demande_construction"
            d.mandatory, d.review, d.original_condition = True, False, None
            resolved = True
        elif (index,line) == (2,10):
            split_rule(item, d, "bien_immatricule", "Le bien est-il immatriculé ?", {
                "oui": ("plan_ancfcc", "Plan des limites du terrain délivré par l’ANCFCC", "lorsque le bien est immatriculé"),
                "non": ("plan_topographique", "Plan topographique", "lorsque le bien n’est pas immatriculé")})
            resolved = True
        if resolved:
            item.review = [s for s in item.review if not s.startswith(f"Pièce {line} :")]
        findings.append(dict(procedure_id=item.procedure_id, url=item.source_url, line=line,
                             decision="structuree" if resolved else "validation_humaine", reason=note))
    return findings[::-1]
