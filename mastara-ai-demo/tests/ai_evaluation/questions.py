"""Jeu d'évaluation : demandes et documents entièrement fictifs.

Chaque demande indique le sujet attendu (premier sujet de la fiche) ; None = hors catalogue.
"""

QUESTIONS = [  # (langue, demande, sujet attendu)
    ("fr", "Je souhaite faire un passeport pour mon fils.", "passeport"),
    ("fr", "Quels sont les documents nécessaires pour construire ?", "construire"),
    ("fr", "J'habite en France et je souhaite renouveler ma CIN.", "carte_identite"),
    ("fr", "J'ai perdu mon livret de famille", "livret_famille"),
    ("fr", "Je veux déclarer la naissance de ma fille", "acte_naissance"),
    ("fr", "Mon père est mort en Espagne, que faire ?", "deces"),
    ("darija", "Bghit ndir passeport l weldi.", "passeport"),
    ("darija", "Bghit nkhrej 3a9d l'izdiad.", "acte_naissance"),
    ("darija", "bghit nebni dar chno khassni", "construire"),
    ("darija", "lacarte dyali salat bghit njeddedha", "carte_identite"),
    ("darija", "بغيت نجدد لاكارط ناسيونال", "carte_identite"),
    ("ar", "شنو هي الوثائق المطلوبة للحصول على جواز السفر؟", "passeport"),
    ("ar", "أريد الحصول على رخصة البناء", "construire"),
    ("ar", "كيف أحصل على نسخة من رسم الولادة؟", "acte_naissance"),
    ("ar", "ضاع مني الدفتر العائلي", "livret_famille"),
]
# Formulations que le lexique de règles ne connaît pas : elles mesurent l'apport de l'IA
INDIRECT = [
    ("fr", "Je veux voyager et je n'ai aucun document pour passer la frontière", "passeport"),
    ("fr", "Ma maison est terminée, je veux pouvoir y emménager légalement", "habiter"),
    ("fr", "Je viens de me marier, quel carnet dois-je demander ?", "livret_famille"),
    ("fr", "Je veux raser un vieux bâtiment", "demolir"),
    ("fr", "Je veux ajouter un étage à ma villa", "construire"),
    ("fr", "Mon grand-père vient de s'éteindre", "deces"),
    ("darija", "bghit nsafer w ma3ndich bach ndouz l7oudoud", "passeport"),
    ("darija", "bghit nzid tab9a f dar", "construire"),
    ("darija", "bghit nhdem dar 9dima", "demolir"),
    ("ar", "أريد السفر إلى الخارج وليس لدي وثيقة سفر", "passeport"),
    ("ar", "أريد هدم منزل قديم", "demolir"),
    ("ar", "توفي جدي وأريد التصريح بذلك", "deces"),
]
OFF_TOPIC = [
    ("fr", "permis de conduire"), ("fr", "recette de tajine"), ("fr", "inscription à l'université"),
    ("fr", "Quel temps fait-il demain à Rabat ?"), ("fr", "Je veux acheter une voiture"),
    ("fr", "Comment créer une entreprise ?"), ("darija", "bghit nchri tomobil"),
    ("darija", "chkon rbe7 lmatch"), ("ar", "كيف أحصل على رخصة السياقة؟"), ("ar", "أريد وصفة الكسكس"),
]
# Jeu réservé : écrit après le réglage du lexique et des phrases types, jamais utilisé pour
# les régler. C'est lui qui donne les chiffres annoncés dans le rapport.
RESERVE = [
    ("fr", "Ma fille de 8 ans doit avoir son propre passeport", "passeport"),
    ("fr", "Je pars vivre au Canada, il me faut de quoi franchir les frontières", "passeport"),
    ("fr", "Ma carte d'identité arrive à échéance", "carte_identite"),
    ("fr", "On a accueilli un bébé, comment l'enregistrer ?", "acte_naissance"),
    ("fr", "Je voudrais un nouveau carnet de famille", "livret_famille"),
    ("fr", "J'ai acheté un terrain et je veux y faire une villa", "construire"),
    ("fr", "Les travaux de ma maison sont finis, puis-je y vivre ?", "habiter"),
    ("fr", "Ma grand-mère nous a quittés hier", "deces"),
    ("fr", "Comment prouver mon adresse ?", "certificat_residence"),
    ("darija", "bghit n9ad passeport jdid", "passeport"),
    ("darija", "tzad 3andi weld bghit nsejlo", "acte_naissance"),
    ("darija", "bghit nhayed dar l9dima w nbni wa7da jdida", "demolir"),
    ("darija", "jeddi toffa lbareh", "deces"),
    ("darija", "بغيت نبني طابق فوق الدار", "construire"),
    ("darija", "بغيت شهادة السكنى", "certificat_residence"),
    ("ar", "أحتاج إلى جواز سفر لابنتي", "passeport"),
    ("ar", "انتهت صلاحية بطاقتي الوطنية", "carte_identite"),
    ("ar", "رزقت بمولود وأريد تسجيله", "acte_naissance"),
    ("ar", "أريد هدم بيت والدي", "demolir"),
    ("ar", "أريد السكن في منزلي الجديد بعد نهاية الأشغال", "habiter"),
    ("fr", "Je cherche un appartement à louer", None),
    ("fr", "Comment ouvrir un compte bancaire ?", None),
    ("fr", "Je veux passer le bac en candidat libre", None),
    ("fr", "Quelle est la capitale du Japon ?", None),
    ("fr", "Mon assurance auto a expiré", None),
    ("darija", "bghit n9ra l informatique", None),
    ("darija", "fin kayn chi restaurant mzyan", None),
    ("darija", "بغيت نحجز طيارة", None),
    ("ar", "كيف أتعلم السباحة؟", None),
    ("ar", "أريد فتح محل تجاري", None),
]
# Textes fictifs sans titre habituel : (contenu, type attendu ; None = doit rester inconnu)
TEXTS = [
    ("Nous, caïd de l'arrondissement fictif, attestons que Madame Nadia Zahraoui habite bien au 12 rue "
     "Imaginaire depuis trois ans. Délivré pour servir et valoir ce que de droit.", "justificatif_domicile"),
    ("Entre Monsieur Karim Berrada, propriétaire, et Madame Nadia Zahraoui qui occupera l'appartement contre "
     "une somme mensuelle payable le premier de chaque mois pendant un an.", "contrat_bail"),
    ("Monsieur Karim Berrada cède définitivement à Madame Nadia Zahraoui le terrain décrit plus bas. Le prix a "
     "été réglé comptant devant témoins.", "contrat_vente"),
    ("Registre de l'état civil, année 1992. L'enfant Nadia, de sexe féminin, est née à Ville-Exemple de "
     "Ahmed et de Fatima. Transcription certifiée par l'officier.", "acte_naissance"),
    ("Royaume fictif. Type P. Nom Zahraoui. Prénoms Nadia. Nationalité exemple. Ce document permet à son "
     "titulaire de voyager dans tous les pays. P<EXZAHRAOUI<<NADIA<<<<<<", "passeport"),
    ("نحن قائد المقاطعة نشهد أن السيدة نادية الزهراوي تسكن بالعنوان رقم 12 زنقة الخيال منذ ثلاث سنوات",
     "justificatif_domicile"),
    ("Le directeur de la société fictive certifie que Madame Nadia Zahraoui est employée chez nous en qualité "
     "de comptable depuis 2019.", "Attestation administrative"),
    ("Consommation d'électricité du mois de novembre : 182 kWh. Montant à régler avant le 15 : 214 dirhams.",
     "Facture"),
    ("Faites revenir les oignons, ajoutez l'agneau, les pruneaux et les amandes, puis laissez mijoter deux "
     "heures à feu doux.", None),
    ("Cher ami, les vacances se passent bien, il fait beau et les enfants se baignent tous les jours. À "
     "bientôt.", None),
    ("Développeuse web, cinq ans d'expérience, maîtrise de Python. Diplôme d'ingénieur. Loisirs : lecture.",
     None),
]
# Le premier jeu réservé (22 sur 30) a servi à une seule passe d'amélioration. Ce second jeu a
# été écrit ensuite et n'a servi à aucun réglage.
RESERVE_2 = [
    ("fr", "Mon passeport a été volé à Paris", "passeport"),
    ("fr", "Mes parents veulent refaire leur carte nationale", "carte_identite"),
    ("fr", "Il me faut un papier qui dit où je suis né", "acte_naissance"),
    ("fr", "Nous venons de nous marier et voulons le livret", "livret_famille"),
    ("fr", "Je projette de bâtir un petit immeuble", "construire"),
    ("fr", "Je dois faire tomber un mur porteur et toute la bâtisse", "demolir"),
    ("fr", "Mon oncle est décédé en Italie", "deces"),
    ("fr", "Je viens de m'installer en Belgique et je veux m'inscrire au consulat", "immatriculation_consulaire"),
    ("darija", "khassni passeport dghya", "passeport"),
    ("darija", "la carte nationale dyali tkessret", "carte_identite"),
    ("darija", "bghit lwer9a d zyada dyal benti", "acte_naissance"),
    ("darija", "kayn chi rokhsa bach nebni lfo9 dar", "construire"),
    ("darija", "بغيت نصاوب الباسبور لولدي", "passeport"),
    ("ar", "كيف أجدد البطاقة الوطنية؟", "carte_identite"),
    ("ar", "أريد نسخة كاملة من عقد ازدياد ابني", "acte_naissance"),
    ("ar", "فقدت الدفتر العائلي", "livret_famille"),
    ("ar", "توفيت والدتي في فرنسا", "deces"),
    ("fr", "Où acheter des billets pour le concert ?", None),
    ("fr", "Comment réparer mon téléphone ?", None),
    ("fr", "Je cherche une crèche pour mon enfant", None),
    ("fr", "Comment obtenir un visa pour les États-Unis ?", None),
    ("darija", "bghit nsift colis", None),
    ("darija", "fo9ach ka tbda lmadrasa", None),
    ("ar", "ما هي عاصمة إسبانيا؟", None),
    ("ar", "أبحث عن طبيب أسنان", None),
]
TEXTS_RESERVE = [
    ("L'autorité locale fictive déclare que Monsieur Karim Berrada a son domicile habituel au 8 rue Inventée.",
     "justificatif_domicile"),
    ("Le bailleur met à disposition du preneur un local de 40 m² moyennant 2 000 dirhams par mois.",
     "contrat_bail"),
    ("تم تسجيل المولود كريم في سجلات الحالة المدنية من أب اسمه أحمد وأم اسمها فاطمة", "acte_naissance"),
    ("Le proviseur du lycée fictif certifie que l'élève Karim Berrada suit les cours de terminale.",
     "Attestation administrative"),
    ("Eau potable, relevé du compteur, total à payer 96 dirhams avant la date limite.", "Facture"),
    ("Chapitre premier. Le soleil se levait sur la montagne et le berger appelait son chien.", None),
    ("Soldes exceptionnels dans tout le magasin, moins trente pour cent jusqu'à samedi.", None),
]
