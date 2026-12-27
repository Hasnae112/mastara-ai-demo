"""Traductions de l'interface : le français sert de clé, l'arabe est centralisé ici.

`t()` traduit les textes de l'interface, `te()` les phrases produites par le moteur.
Le contenu administratif (noms de procédures, de pièces, questions) n'est jamais traduit.
Une traduction absente s'affiche en français. Textes arabes à faire relire par un
locuteur natif avant tout usage public.
"""
from __future__ import annotations

import re
import threading
from typing import Any, Optional

_local = threading.local()  # une session Streamlit = un fil d'exécution


def set_language(language: str) -> None:
    _local.language = language if language == "ar" else "fr"


def language() -> str:
    return getattr(_local, "language", "fr")


def t(text: str, **values: Any) -> str:
    if language() == "ar":
        text = AR.get(text, text)
    return text.format(**values) if values else text


def te(text: Optional[str]) -> str:
    """Traduit un message du moteur par motifs ; laisse tel quel ce qui n'est pas reconnu."""
    text = text or ""
    if language() != "ar" or not text:
        return text
    if text in AR:
        return AR[text]
    for pattern, replacement in _ENGINE:
        text = pattern.sub(replacement, text)
    return text


AR: dict[str, str] = {
    # Navigation
    "Accueil": "الرئيسية",
    "Procédures": "المساطر",
    "Aide": "المساعدة",
    "À propos": "حول المنصة",
    "Confidentialité": "الخصوصية",
    "Sources des procédures": "مصادر المساطر",
    "Limites du diagnostic": "حدود التشخيص",
    "Progression": "مراحل التقدم",
    "Source officielle vérifiée": "مصدر رسمي تم التحقق منه",
    "{n} à confirmer": "{n} يجب تأكيدها",
    "Procédure": "المسطرة",
    "Situation": "الوضعية",
    "Documents": "الوثائق",
    "Bilan": "النتيجة",
    "Retour": "رجوع",
    "Retour à l'accueil": "العودة إلى الرئيسية",
    "Retour aux démarches": "العودة إلى المساطر",
    "Prototype académique d'aide à la préparation des dossiers administratifs, sans affiliation "
    "gouvernementale officielle.":
        "نموذج أكاديمي للمساعدة على إعداد الملفات الإدارية، دون أي ارتباط رسمي بجهة حكومية.",
    # Accueil
    "Préparez votre dossier en toute confiance": "حضّر ملفك الإداري بكل ثقة",
    "Identifiez les pièces nécessaires, vérifiez vos documents et obtenez un diagnostic "
    "personnalisé avant de vous déplacer.":
        "تعرّف على الوثائق المطلوبة، وتحقق من وثائقك، واحصل على تشخيص خاص بملفك قبل أن تتنقل.",
    "Vérifier mon dossier": "التحقق من ملفي",
    "Explorer les procédures": "تصفح المساطر",
    "Dossier administratif contrôlé pièce par pièce": "ملف إداري يتم التحقق منه وثيقة بوثيقة",
    "Comment ça marche": "كيف تعمل المنصة",
    "Choisissez votre démarche": "اختر المسطرة",
    "Recherchez-la par son nom ou par l'administration.": "ابحث عنها بالاسم أو حسب الإدارة.",
    "Précisez votre situation": "حدّد وضعيتك",
    "Quelques questions suffisent pour écarter les pièces inutiles.":
        "أسئلة قليلة تكفي لاستبعاد الوثائق غير الضرورية.",
    "Déposez vos documents": "أضف وثائقك",
    "Chaque fichier est lu et reconnu d'après son contenu.": "يُقرأ كل ملف ويُتعرف عليه من محتواه.",
    "Recevez votre bilan": "احصل على النتيجة",
    "Vous savez ce qui est prêt, ce qui manque et quoi faire.":
        "تعرف ما هو جاهز وما ينقص وما يجب فعله.",
    "Ce que nous garantissons": "ما نضمنه لك",
    "Uniquement ce que l'application fait réellement aujourd'hui.": "فقط ما تقوم به المنصة فعلا اليوم.",
    "Vos documents restent sur ce poste": "وثائقك تبقى على هذا الجهاز",
    "Ils sont analysés en mémoire par l'application, sans envoi à un service externe.":
        "تُحلَّل في ذاكرة التطبيق دون إرسالها إلى أي خدمة خارجية.",
    "Rien n'est conservé": "لا يتم الاحتفاظ بأي شيء",
    "Aucun fichier n'est enregistré. Tout disparaît à la fin de votre session.":
        "لا يُسجَّل أي ملف، ويُحذف كل شيء عند نهاية الجلسة.",
    "Chaque résultat est expliqué": "كل نتيجة مُعلَّلة",
    "Vous voyez le motif de chaque statut et la source de chaque procédure.":
        "ترى سبب كل نتيجة ومصدر كل مسطرة.",
    "Le doute n'est jamais caché": "لا نُخفي أي شك",
    "Une pièce illisible ou ambiguë n'est pas déclarée conforme.":
        "الوثيقة غير المقروءة أو الملتبسة لا تُعتبر مطابقة.",
    "Mode démonstration": "وضع العرض التجريبي",
    "Essayez l'application avec un dossier entièrement fictif, sans document personnel.":
        "جرّب المنصة بملف وهمي بالكامل، دون أي وثيقة شخصية.",
    "Dossier fictif": "ملف وهمي",
    "Charger ce dossier": "تحميل هذا الملف",
    "Identités et documents fictifs.": "هويات ووثائق وهمية.",
    "Dossier complet": "ملف كامل",
    "Trois pièces exigées, toutes conformes.": "ثلاث وثائق مطلوبة، كلها مطابقة.",
    "Dossier incomplet": "ملف ناقص",
    "Adresse différente de la CIN, mais certificat de résidence oublié.":
        "العنوان مختلف عن البطاقة الوطنية، لكن شهادة السكنى ناقصة.",
    "Pièce expirée": "وثيقة منتهية الصلاحية",
    "Pièce bientôt expirée": "وثيقة تنتهي قريبا",
    "La CIN expire dans 5 jours : encore valable, mais une alerte le signale.":
        "تنتهي صلاحية البطاقة الوطنية خلال 5 أيام: ما زالت صالحة، لكن تنبيها يشير إلى ذلك.",
    "La CIN a dépassé sa date d'expiration.": "انتهت صلاحية البطاقة الوطنية.",
    "Certificat trop ancien": "شهادة قديمة جدا",
    "Certificat de 140 jours pour un maximum fictif de 90.":
        "شهادة عمرها 140 يوما مقابل حد أقصى وهمي قدره 90 يوما.",
    "Document illisible": "وثيقة غير مقروءة",
    "Certificat numérisé en image : rien à lire, donc rien à valider.":
        "شهادة ممسوحة كصورة: لا نص للقراءة، إذن لا شيء للمصادقة.",
    "Identité incohérente": "هوية غير متطابقة",
    "Le certificat de résidence est au nom d'une autre personne.": "شهادة السكنى باسم شخص آخر.",
    "Pièce facultative absente": "وثيقة اختيارية غير موجودة",
    "Le plan du local manque, sans pénaliser le dossier.": "تصميم المحل غير موجود، دون أن يؤثر على الملف.",
    "Résident étranger": "مقيم أجنبي",
    "La carte de séjour remplace la CIN dans la liste des pièces.":
        "تعوض بطاقة الإقامة البطاقة الوطنية في لائحة الوثائق.",
    # Démarches
    "Quelle démarche préparez-vous ?": "ما هي المسطرة التي تحضّر لها؟",
    "Rechercher une démarche": "البحث عن مسطرة",
    "Ex. passeport, acte de naissance, permis de construire":
        "مثال: passeport، acte de naissance، جواز السفر",
    "Administration": "الإدارة",
    "Origine de la fiche": "مصدر البطاقة",
    "Catégorie": "الفئة",
    "Réinitialiser": "إعادة التعيين",
    "Toutes les administrations": "جميع الإدارات",
    "Toutes les origines": "جميع المصادر",
    "Toutes les catégories": "جميع الفئات",
    "Inclure les exemples pédagogiques": "إظهار الأمثلة التعليمية",
    "1 démarche trouvée": "مسطرة واحدة",
    "{n} démarches trouvées": "عدد المساطر: {n}",
    "Aucune démarche ne correspond. Essayez un mot plus court ou réinitialisez les filtres.":
        "لا توجد مسطرة مطابقة. جرّب كلمة أقصر أو أعد تعيين عوامل التصفية.",
    "Afficher plus de démarches": "عرض المزيد",
    "Voir la fiche": "عرض البطاقة",
    "Idarati.ma": "Idarati.ma",
    "Source documentaire": "مصدر وثائقي",
    "Fictive": "وهمية",
    "Procédure validée": "مسطرة مصادق عليها",
    "Procédure en cours de validation": "مسطرة في طور المصادقة",
    "Ses exigences restent à confirmer auprès de l'administration.":
        "يجب تأكيد متطلباتها لدى الإدارة.",
    "{n} pièces selon votre situation": "عدد الوثائق حسب وضعيتك: {n}",
    "{n} pièces demandées": "عدد الوثائق المطلوبة: {n}",
    "1 pièce demandée": "وثيقة واحدة مطلوبة",
    "(+ {n} à confirmer)": "(+ {n} تحتاج إلى تأكيد)",
    "Administration non précisée par la source": "الإدارة غير محددة في المصدر",
    "Les exigences de cette fiche n'ont pas encore été validées. Confirmez-les auprès de "
    "l'administration.": "لم تتم بعد المصادقة على متطلبات هذه البطاقة. تأكد منها لدى الإدارة.",
    "Pièces demandées": "الوثائق المطلوبة",
    "La source n'indique aucune pièce.": "لا يذكر المصدر أي وثيقة.",
    "Réserves sur la source": "ملاحظات حول المصدر",
    "En bref": "باختصار",
    "Bénéficiaires": "المستفيدون",
    "Frais": "الرسوم",
    "Délai indiqué": "الأجل المذكور",
    "Lieu de dépôt": "مكان الإيداع",
    "Source": "المصدر",
    "Date de consultation": "تاريخ الاطلاع",
    "Non précisé par la source": "غير محدد في المصدر",
    "Consulter la source officielle": "الاطلاع على المصدر الرسمي",
    "Données de démonstration": "بيانات تجريبية",
    "Document PDF fourni par M1": "وثيقة PDF من الوحدة M1",
    "Extraction du module M1": "استخراج الوحدة M1",
    "Source officielle": "مصدر رسمي",
    "Facultative": "اختيارية",
    "Obligatoire": "إلزامية",
    "Datée de {n} jours au maximum": "لا يتجاوز تاريخها {n} يوما",
    "Demandée dans tous les cas": "مطلوبة في جميع الحالات",
    "Demandée à toutes les personnes pour cette démarche.": "مطلوبة من الجميع في هذه المسطرة.",
    "Demandée si vous répondez « {answer} » à : {question}": "مطلوبة إذا أجبت «{answer}» عن: {question}",
    "Demandée car vous avez répondu « {answer} » à : {question}":
        "مطلوبة لأنك أجبت «{answer}» عن: {question}",
    " ou ": " أو ",
    "À confirmer auprès de l'administration : la source est incomplète ou ambiguë.":
        "يجب تأكيدها لدى الإدارة: المصدر ناقص أو غير واضح.",
    # Questionnaire
    "Votre situation": "وضعيتك",
    "Question {n} sur {total}": "السؤال {n} من {total}",
    "Votre réponse détermine si cette pièce vous est demandée : {names}.":
        "يحدد جوابك ما إذا كانت هذه الوثيقة مطلوبة منك: {names}.",
    "Votre réponse détermine les questions suivantes.": "يحدد جوابك الأسئلة الموالية.",
    "Votre réponse précise votre situation.": "يوضح جوابك وضعيتك.",
    "Précédent": "السابق",
    "Je ne sais pas": "لا أعرف",
    "Continuer": "متابعة",
    "Les pièces concernées resteront à clarifier.": "ستبقى الوثائق المعنية بحاجة إلى توضيح.",
    "Vos réponses": "أجوبتك",
    "Aucune question nécessaire": "لا حاجة إلى أسئلة",
    "Cette démarche demande les mêmes pièces à tout le monde.":
        "تتطلب هذه المسطرة الوثائق نفسها من الجميع.",
    "Sans réponse": "دون جواب",
    "Modifier": "تعديل",
    "Vous pouvez continuer, mais certaines pièces resteront à clarifier et votre dossier ne pourra "
    "pas être déclaré complet.":
        "يمكنك المتابعة، لكن بعض الوثائق ستبقى بحاجة إلى توضيح ولن يُعتبر ملفك كاملا.",
    "Votre identité (facultatif)": "هويتك (اختياري)",
    "Sert uniquement à repérer une pièce établie à un autre nom. Sans ces informations, vos "
    "documents sont comparés entre eux.":
        "تُستعمل فقط لاكتشاف وثيقة باسم شخص آخر. بدونها تُقارن وثائقك فيما بينها.",
    "Nom": "الاسم العائلي",
    "Prénom": "الاسم الشخصي",
    "Numéro de CIN ou de carte de séjour": "رقم البطاقة الوطنية أو بطاقة الإقامة",
    "Déposer mes documents": "إضافة وثائقي",
    "Vos pièces à fournir": "الوثائق المطلوبة منك",
    "Dépend de votre réponse au questionnaire.": "تتوقف على جوابك في الاستمارة.",
    "Aucune pièce n'est demandée dans cette situation.": "لا توجد وثيقة مطلوبة في هذه الحالة.",
    "Oui": "نعم",
    "Non": "لا",
    "Autre": "غير ذلك",
    "Marocaine": "مغربية",
    "Étrangère": "أجنبية",
    "Sans CNI": "بدون بطاقة وطنية",
    "Marocain, au Maroc ou à l'étranger": "مغربي، داخل المغرب أو خارجه",
    "Étranger résidant au Maroc": "أجنبي مقيم بالمغرب",
    "Déclaration": "تصريح",
    "Facture": "فاتورة",
    "Expiration": "انتهاء الصلاحية",
    "Adresse": "العنوان",
    "Autre motif ou plusieurs motifs": "سبب آخر أو عدة أسباب",
    # Dépôt
    "Vos documents": "وثائقك",
    "Glissez vos fichiers ici ou parcourez votre ordinateur": "اسحب ملفاتك إلى هنا أو تصفح جهازك",
    "Parcourir": "تصفح",
    "{formats}, {size} Mo maximum par fichier": "{formats}، {size} ميغابايت كحد أقصى لكل ملف",
    "Lecture incertaine": "قراءة غير مؤكدة",
    "Lu par reconnaissance optique, confiance {n} %. Vérifiez les informations lues.":
        "تمت القراءة بالتعرف الضوئي، بثقة {n} %. تحقق من المعلومات المقروءة.",
    "Informations lues : {values}.": "المعلومات المقروءة: {values}.",
    "Aucune date ni identité lue.": "لم تتم قراءة أي تاريخ أو هوية.",
    "Numéro": "الرقم",
    "Délivrance": "التسليم",
    "Certificat numérisé": "شهادة ممسوحة ضوئيا",
    "Scan net du certificat de résidence, lu par reconnaissance optique.":
        "مسح ضوئي واضح لشهادة السكنى، يُقرأ بالتعرف الضوئي.",
    "Limite de {n} fichiers atteinte.": "تم بلوغ الحد الأقصى: {n} ملفا.",
    "Analyse en cours...": "جارٍ التحليل...",
    "Aucun document pour le moment. Vous pouvez aussi lancer la vérification pour obtenir la liste "
    "de ce qui manque.": "لا توجد وثائق بعد. يمكنك أيضا بدء التحقق لمعرفة ما ينقص.",
    "Documents déposés ({n})": "الوثائق المضافة ({n})",
    "pièces avec un document": "وثائق لها ملف",
    "« Document reçu » ne veut pas dire « conforme » : le contrôle se fait à l'étape suivante.":
        "«تم استلام الوثيقة» لا تعني أنها مطابقة: يتم التحقق في المرحلة الموالية.",
    "Document reçu": "تم استلام الوثيقة",
    "En attente": "في الانتظار",
    "Reconnu": "تم التعرف عليها",
    "À vérifier": "تحتاج إلى مراجعة",
    "Non reconnu": "غير معروفة",
    "Vérifié par vous": "تحققت منها بنفسك",
    "À vérifier ou incohérents": "للمراجعة أو غير متطابقة",
    "{n} autre(s) vérifiée(s) par vous, hors contrôle automatique.": "{n} تحققت منها بنفسك، خارج التحقق الآلي.",
    "Dossier prêt, sous réserve de vos vérifications": "الملف جاهز، رهنا بما تحققت منه بنفسك",
    "{n} pièce(s) vérifiée(s) par vous, sans contrôle automatique. L'administration décide.":
        "{n} وثائق تحققت منها بنفسك دون تحقق آلي. القرار يعود إلى الإدارة.",
    "Des pièces restent à vérifier": "ما زالت هناك وثائق يجب التحقق منها",
    "Vos pièces sont déposées, mais MASTARA ne peut pas toutes les contrôler. Vérifiez celles qui sont signalées.":
        "وثائقك مودعة، لكن لا يمكن لمسطرة التحقق منها جميعا. تحقق من الوثائق المشار إليها.",
    "J'ai vérifié ce document moi-même : il correspond à « {name} ».": "تحققت من هذه الوثيقة بنفسي: وهي تطابق «{name}».",
    "MASTARA ne peut pas contrôler ce document. Il restera signalé comme vérifié par vous, jamais comme conforme.":
        "لا يمكن لمسطرة التحقق من هذه الوثيقة. ستبقى مشارا إليها كوثيقة تحققت منها بنفسك، وليس كوثيقة مطابقة.",
    "Aucun texte dans ce fichier. Si c'est une photo ou un plan, indiquez ci-dessous de quelle pièce il s'agit, "
    "puis vérifiez-la vous-même.":
        "لا يوجد نص في هذا الملف. إذا كان صورة أو تصميما، فحدد أسفله الوثيقة المعنية ثم تحقق منها بنفسك.",
    "Ce document n'est pas demandé pour cette démarche.": "هذه الوثيقة غير مطلوبة في هذه المسطرة.",
    "Il ne correspond pas à la pièce que vous avez choisie.": "لا تطابق الوثيقة التي اخترتها.",
    "Erreur de lecture": "خطأ في القراءة",
    "Doublon": "مكررة",
    "Reconnu grâce au contenu : {clues}.": "تم التعرف عليها من المحتوى: {clues}.",
    "Type non reconnu. Indiquez ci-dessous de quelle pièce il s'agit.":
        "نوع غير معروف. حدد أدناه ما هي هذه الوثيقة.",
    "Identique à « {name} » : ce fichier sera ignoré.": "مطابق للملف «{name}»: سيتم تجاهله.",
    "Pièce correspondante": "الوثيقة المقابلة",
    "Automatique : {name}": "تلقائي: {name}",
    "aucune pièce": "لا توجد وثيقة",
    "Autre document, hors dossier": "وثيقة أخرى خارج الملف",
    "Remplacer": "استبدال",
    "Nouveau fichier": "ملف جديد",
    "Supprimer": "حذف",
    "{n} Mo": "{n} ميغابايت",
    "{n} Ko": "{n} كيلوبايت",
    # Bilan
    "Votre bilan": "نتيجة التحقق",
    "complétude": "الاكتمال",
    "Taux de complétude : {value}": "نسبة الاكتمال: {value}",
    "Taux non calculable": "لا يمكن حساب النسبة",
    "Votre dossier est complet": "ملفك كامل",
    "Toutes les pièces obligatoires ont passé les contrôles.": "اجتازت جميع الوثائق الإلزامية عمليات التحقق.",
    "Votre dossier doit être corrigé": "ملفك يحتاج إلى تصحيح",
    "Certaines pièces obligatoires manquent ou ne passent pas les contrôles.":
        "بعض الوثائق الإلزامية ناقصة أو لم تجتز عمليات التحقق.",
    "Votre situation reste à préciser": "يجب توضيح وضعيتك",
    "Nous ne pouvons pas encore établir la liste sûre de vos pièces.":
        "لا يمكننا بعد تحديد لائحة مؤكدة لوثائقك.",
    "Il reste des pièces à clarifier": "ما زالت هناك وثائق تحتاج إلى توضيح",
    "Répondez aux questions restantes pour terminer la vérification.":
        "أجب عن الأسئلة المتبقية لإتمام التحقق.",
    "Pièces contrôlées conformes, liste à confirmer": "الوثائق المتحقق منها مطابقة، واللائحة تحتاج إلى تأكيد",
    "La source cite d'autres pièces de façon incomplète. Faites-les confirmer par l'administration.":
        "يذكر المصدر وثائق أخرى بشكل غير كامل. اطلب تأكيدها من الإدارة.",
    "Aucune pièce obligatoire dans votre situation": "لا توجد وثيقة إلزامية في وضعيتك",
    "Confirmez-le auprès de l'administration avant de vous déplacer.": "تأكد من ذلك لدى الإدارة قبل التنقل.",
    "Pièces obligatoires conformes : {valid} sur {total}.": "الوثائق الإلزامية المطابقة: {valid} من {total}.",
    "Conforme": "مطابقة",
    "Manquant": "ناقصة",
    "Expiré": "منتهية الصلاحية",
    "Non vérifiable": "لا يمكن التحقق منها",
    "Incohérent": "غير متطابقة",
    "Non fournie": "غير مقدمة",
    "À clarifier": "تحتاج إلى توضيح",
    "Conformes": "مطابقة",
    "Manquants": "ناقصة",
    "Expirés": "منتهية الصلاحية",
    "Non vérifiables ou incohérents": "غير قابلة للتحقق أو غير متطابقة",
    "Ce qu'il vous reste à faire": "ما تبقى عليك فعله",
    "À faire en priorité": "أولوية",
    "Bon à savoir": "معلومات مفيدة",
    "Aucune action nécessaire.": "لا يوجد إجراء مطلوب.",
    "Et maintenant ?": "والآن؟",
    "Corriger mon dossier": "تصحيح ملفي",
    "Modifier mon dossier": "تعديل ملفي",
    "Télécharger le rapport PDF": "تحميل التقرير PDF",
    "Exporter le résultat (JSON)": "تصدير النتيجة (JSON)",
    "Nouvelle vérification": "تحقق جديد",
    "Le rapport PDF est rédigé en français.": "التقرير PDF محرر باللغة الفرنسية.",
    "Détail par pièce": "تفاصيل كل وثيقة",
    "Pièce": "الوثيقة",
    "Statut": "الحالة",
    "Motif": "السبب",
    "Action recommandée": "الإجراء المقترح",
    "Rien à faire": "لا شيء",
    "Selon votre situation": "حسب وضعيتك",
    "Question sans réponse : {question}": "سؤال دون جواب: {question}",
    "Complétez le questionnaire.": "أكمل الاستمارة.",
    "Fichier : {name}": "الملف: {name}",
    "Aucune pièce contrôlée dans cette situation.": "لم يتم التحقق من أي وثيقة في هذه الحالة.",
    "Non demandé dans votre situation : {names}.": "غير مطلوب في وضعيتك: {names}.",
    "Pièces à confirmer ({n})": "وثائق تحتاج إلى تأكيد ({n})",
    "La source officielle cite aussi ces pièces, sans préciser clairement qui doit les fournir ou "
    "dans quel cas. Elles ne comptent pas dans le taux, mais votre dossier ne peut pas être déclaré "
    "complet avant leur confirmation par l'administration.":
        "يذكر المصدر الرسمي أيضا هذه الوثائق دون أن يحدد بوضوح من يجب أن يقدمها أو في أي حالة. لا "
        "تُحتسب في النسبة، لكن لا يمكن اعتبار ملفك كاملا قبل تأكيدها من طرف الإدارة.",
    "* Énoncé abrégé dans notre catalogue. Le texte intégral figure sur la page officielle.":
        "* نص مختصر في دليلنا. النص الكامل موجود في الصفحة الرسمية.",
    "Énoncé abrégé : le texte intégral figure sur la page officielle.":
        "نص مختصر: النص الكامل موجود في الصفحة الرسمية.",
    "À vérifier :": "للتحقق:",
    "Énoncé disponible :": "النص المتوفر:",
    "Lire la liste complète sur la page officielle": "قراءة اللائحة الكاملة في الصفحة الرسمية",
    "provisoire": "مؤقتة",
    "Obligatoires": "إلزامية",
    "Obligatoires dans votre situation": "إلزامية في وضعيتك",
    "Facultatives": "اختيارية",
    "Demandées à tout le monde pour cette démarche.": "مطلوبة من الجميع في هذه المسطرة.",
    "Demandées d'après vos réponses": "مطلوبة حسب أجوبتك",
    "Selon vos prochaines réponses": "حسب أجوبتك القادمة",
    "Leur absence ne pénalise pas votre dossier.": "غيابها لا يؤثر على ملفك.",
    "Répondez au questionnaire pour savoir si elles vous concernent.":
        "أجب عن الاستمارة لمعرفة ما إذا كانت تعنيك.",
    "Aucune pièce certaine à ce stade.": "لا توجد وثيقة مؤكدة في هذه المرحلة.",
    "Elles ne sont pas comptées dans le taux, mais empêchent de déclarer le dossier complet.":
        "لا تُحتسب في النسبة، لكنها تمنع اعتبار الملف كاملا.",
    "Voir tous les contrôles effectués": "عرض جميع عمليات التحقق",
    "satisfait": "مستوفى",
    "non satisfait": "غير مستوفى",
    "non vérifiable": "لا يمكن التحقق منه",
    "sans objet": "غير معني",
    "Points d'attention": "نقاط للانتباه",
    "Le dossier contient des documents fictifs de test.": "يحتوي الملف على وثائق وهمية للتجربة.",
    # Pages d'information
    "Par où commencer ?": "من أين أبدأ؟",
    "Choisissez une démarche, répondez aux questions, puis déposez vos documents. Vous pouvez "
    "revenir en arrière à tout moment sans perdre vos réponses.":
        "اختر مسطرة، وأجب عن الأسئلة، ثم أضف وثائقك. يمكنك الرجوع في أي وقت دون فقدان أجوبتك.",
    "Quels fichiers puis-je déposer ?": "ما هي الملفات المقبولة؟",
    "Formats acceptés : {formats}. {size} Mo au maximum par fichier, une pièce par fichier.":
        "الصيغ المقبولة: {formats}. {size} ميغابايت كحد أقصى لكل ملف، ووثيقة واحدة في كل ملف.",
    "Mon document n'est pas reconnu": "لم يتم التعرف على وثيقتي",
    "Choisissez vous-même la pièce correspondante sous le fichier. Si son contenu ne confirme pas "
    "votre choix, elle reste non vérifiable.":
        "اختر بنفسك الوثيقة المقابلة أسفل الملف. إذا لم يؤكد المحتوى اختيارك، تبقى غير قابلة للتحقق.",
    "Que signifie « non vérifiable » ?": "ماذا تعني «لا يمكن التحقق منها»؟",
    "L'application n'a pas pu lire ou confirmer une information, par exemple une date "
    "d'expiration. Contrôlez la pièce vous-même.":
        "لم تتمكن المنصة من قراءة معلومة أو تأكيدها، مثل تاريخ انتهاء الصلاحية. تحقق من الوثيقة بنفسك.",
    "Je ne connais pas la réponse à une question": "لا أعرف الجواب عن سؤال",
    "Choisissez « Je ne sais pas ». Les pièces concernées resteront à clarifier.":
        "اختر «لا أعرف». ستبقى الوثائق المعنية بحاجة إلى توضيح.",
    "Un prototype académique": "نموذج أكاديمي",
    "MASTARA AI est un projet d'innovation universitaire. Il n'a aucune affiliation avec une "
    "administration et ne délivre aucun document officiel.":
        "MASTARA AI مشروع ابتكار جامعي. لا يرتبط بأي إدارة ولا يسلم أي وثيقة رسمية.",
    "Son but": "الهدف",
    "Aider chacun à comprendre les pièces demandées et à repérer les oublis avant de se déplacer.":
        "مساعدة الجميع على فهم الوثائق المطلوبة واكتشاف ما ينقص قبل التنقل.",
    "Comment il décide": "كيف تتخذ المنصة قراراتها",
    "Par des règles explicites et vérifiables : mots présents dans le document, dates, identité et "
    "conditions de la procédure. Chaque motif est affiché.":
        "بقواعد واضحة وقابلة للتحقق: كلمات الوثيقة والتواريخ والهوية وشروط المسطرة. يُعرض كل سبب.",
    "Le rôle de l'IA": "دور الذكاء الاصطناعي",
    "Un modèle installé sur cet ordinateur comprend vos questions et rédige des réponses à partir du "
    "catalogue. Il ne décide jamais du résultat d'une pièce.":
        "نموذج مثبت على هذا الحاسوب يفهم أسئلتك ويحرر أجوبة انطلاقا من الدليل. لا يقرر أبدا نتيجة أي وثيقة.",
    "Traitement local": "معالجة محلية",
    "Vos documents sont lus en mémoire sur l'ordinateur qui exécute l'application. Ils ne sont "
    "envoyés à aucun service externe.":
        "تُقرأ وثائقك في ذاكرة الحاسوب الذي يشغل التطبيق، ولا تُرسل إلى أي خدمة خارجية.",
    "Aucune conservation": "دون احتفاظ",
    "L'application n'enregistre ni vos fichiers, ni vos réponses, ni vos résultats. Ils "
    "disparaissent quand vous fermez ou actualisez la page.":
        "لا يسجل التطبيق ملفاتك ولا أجوبتك ولا نتائجك. تختفي عند إغلاق الصفحة أو تحديثها.",
    "Vos téléchargements": "ملفاتك المحمّلة",
    "Le rapport PDF et l'export JSON contiennent des informations sur votre dossier. Ils restent là "
    "où vous les enregistrez.":
        "يحتوي تقرير PDF وملف JSON على معلومات عن ملفك، ويبقيان حيث تحفظهما.",
    "Une aide, pas une décision": "مساعدة وليست قرارا",
    "Seule l'administration compétente décide si un dossier est recevable.":
        "الإدارة المختصة وحدها تقرر قبول الملف.",
    "Des fiches à confirmer": "بطاقات تحتاج إلى تأكيد",
    "La plupart des procédures sont en cours de validation. Les traductions françaises d'Idarati "
    "sont indicatives.": "معظم المساطر في طور المصادقة. الترجمات الفرنسية في إدارتي استئناسية.",
    "Ce qui n'est pas contrôlé": "ما لا يتم التحقق منه",
    "L'authenticité, les signatures, les cachets et la ressemblance des photos ne sont pas "
    "vérifiés.": "لا يتم التحقق من صحة الوثائق ولا التوقيعات ولا الأختام ولا تطابق الصور.",
    "Les documents numérisés": "الوثائق الممسوحة ضوئيا",
    "Un scan ou une photo sans texte ne peut pas être lu par la version actuelle.":
        "لا يمكن للنسخة الحالية قراءة مسح ضوئي أو صورة دون نص.",
    "La reconnaissance optique fonctionne sur les images nettes et droites. Elle peut se tromper : "
    "vérifiez les informations lues.":
        "يعمل التعرف الضوئي على الصور الواضحة والمستقيمة. قد يخطئ: تحقق من المعلومات المقروءة.",
    "Le catalogue contient {n} fiches. Les textes administratifs sont repris tels quels, sans "
    "compléter les informations absentes.":
        "عدد البطاقات في الدليل: {n}. تُعرض النصوص الإدارية كما هي دون إكمال المعلومات الناقصة.",
    "Pages consultées": "الصفحات المطلع عليها",
    "Fichier de catalogue : {name}": "ملف الدليل: {name}",
    # Version en ligne
    "Version de test en ligne": "نسخة تجريبية على الإنترنت",
    "Utilisez uniquement des documents fictifs. Ne déposez aucun document personnel réel.":
        "استعمل وثائق وهمية فقط. لا ترفع أي وثيقة شخصية حقيقية.",
    "Vos fichiers sont analysés en mémoire sur le serveur de test, aux États-Unis. Utilisez uniquement des "
    "documents fictifs.": "تُحلَّل ملفاتك في الذاكرة على خادم الاختبار بالولايات المتحدة. استعمل وثائق وهمية فقط.",
    "Serveur de test partagé : ne déposez jamais une vraie pièce d'identité ni un document personnel.":
        "خادم اختبار مشترك: لا ترفع أبدا وثيقة هوية حقيقية أو وثيقة شخصية.",
    "Je confirme que je dépose uniquement des documents fictifs.": "أؤكد أنني أرفع وثائق وهمية فقط.",
    "Télécharger des documents fictifs (ZIP)": "تنزيل وثائق وهمية (ZIP)",
    "Lien officiel": "رابط رسمي",
    "Lien vers la fiche officielle": "رابط إلى البطاقة الرسمية",
    "Pièces non reproduites ici": "الوثائق غير منقولة هنا",
    "Pièces à consulter sur la fiche officielle": "الوثائق معروضة في البطاقة الرسمية",
    "Ouvrir la fiche officielle": "فتح البطاقة الرسمية",
    "Dans cette version de test, les démarches réelles renvoient à leur fiche officielle. Les exemples "
    "fictifs permettent d'essayer toute la vérification.":
        "في هذه النسخة التجريبية، تحيل المساطر الحقيقية إلى بطاقاتها الرسمية. تتيح الأمثلة الوهمية تجربة التحقق "
        "كاملا.",
    "Le catalogue contient {n} liens vers des fiches officielles. Leur contenu n'est pas reproduit, car il "
    "est protégé.": "يحتوي الدليل على {n} رابطا نحو بطاقات رسمية. لم يُنقل محتواها لأنه محمي.",
    "Recherche intelligente légère": "بحث ذكي خفيف",
    "Sans modèle génératif": "دون نموذج توليدي",
    "L'explication par modèle génératif existe seulement dans la version installée localement.":
        "التوضيح بالنموذج التوليدي متوفر فقط في النسخة المثبتة محليا.",
    "Il cherche dans notre liste de démarches, sans modèle génératif, et renvoie aux fiches officielles. La "
    "conversation disparaît avec votre session. N'indiquez pas de données personnelles.":
        "يبحث في قائمة المساطر دون نموذج توليدي ويحيل إلى البطاقات الرسمية. تختفي المحادثة مع نهاية الجلسة. لا "
        "تكتب معطيات شخصية.",
    "Une version réservée aux tests": "نسخة مخصصة للاختبار",
    "Où vos fichiers sont lus": "أين تُقرأ ملفاتك",
    "En mémoire, sur un serveur de Streamlit Community Cloud situé aux États-Unis. L'application ne les "
    "enregistre pas et ne les transmet à aucun autre service.":
        "في الذاكرة، على خادم Streamlit Community Cloud بالولايات المتحدة. لا يحفظها التطبيق ولا يرسلها إلى أي "
        "خدمة أخرى.",
    "Ce que voit l'hébergeur": "ما يراه المستضيف",
    "Streamlit connaît l'adresse électronique des personnes invitées et mesure la fréquentation de "
    "l'application.": "يعرف Streamlit البريد الإلكتروني للأشخاص المدعوين ويقيس عدد زيارات التطبيق.",
    "Séparation des utilisateurs": "الفصل بين المستعملين",
    "Chaque session est indépendante : vos réponses et fichiers ne sont pas visibles des autres testeurs.":
        "كل جلسة مستقلة: لا يرى المختبرون الآخرون أجوبتك ولا ملفاتك.",
    "Le rôle de l'IA en ligne": "دور الذكاء الاصطناعي على الإنترنت",
    "Cette version n'exécute aucun modèle génératif. L'assistant reconnaît vos demandes avec des règles et "
    "une comparaison de mots, en français, en arabe et en darija.":
        "لا تشغّل هذه النسخة أي نموذج توليدي. يتعرف المساعد على طلباتك بقواعد ومقارنة للكلمات، بالفرنسية والعربية "
        "والدارجة.",
    "Code source": "الشفرة المصدرية",
    "Il est disponible sur simple demande auprès de l'équipe du projet, avec les licences des composants "
    "utilisés.": "متوفرة بطلب من فريق المشروع، مع رخص المكونات المستعملة.",
    # Assistant
    "Assistant IA": "المساعد الذكي",
    "Mon dossier": "ملفي",
    "Assistant": "المساعد",
    "Vous": "أنت",
    "Comment voulez-vous commencer ?": "كيف تريد أن تبدأ؟",
    "Je connais ma démarche": "أعرف المسطرة",
    "Recherchez directement votre procédure administrative et découvrez les documents nécessaires.":
        "ابحث مباشرة عن المسطرة الإدارية واكتشف الوثائق اللازمة.",
    "Rechercher une procédure": "البحث عن مسطرة",
    "Laissez-vous guider par l'IA": "دع الذكاء الاصطناعي يرشدك",
    "Expliquez votre besoin avec vos propres mots. Notre assistant vous aide à trouver la démarche "
    "adaptée.": "اشرح حاجتك بكلماتك. يساعدك المساعد على إيجاد المسطرة المناسبة.",
    "Discuter avec l'assistant": "التحدث مع المساعد",
    "Nouvelle conversation": "محادثة جديدة",
    "Écrivez votre question": "اكتب سؤالك",
    "Revenir au catalogue": "العودة إلى الدليل",
    "Exemples de questions": "أمثلة للأسئلة",
    "Bonjour. Expliquez votre besoin avec vos propres mots, en français, en arabe ou en darija. Je "
    "cherche la démarche dans notre catalogue.":
        "مرحبا. اشرح حاجتك بكلماتك، بالفرنسية أو العربية أو الدارجة. سأبحث عن المسطرة في دليلنا.",
    "Recherche dans le catalogue...": "جارٍ البحث في الدليل...",
    "Rédaction en cours...": "جارٍ التحرير...",
    "Explication rédigée par {model}, sur cet ordinateur. Pièces recopiées de la fiche.":
        "توضيح حرره {model} على هذا الحاسوب. الوثائق منقولة من البطاقة.",
    "pièce citée sans être dans la fiche": "ذكر وثيقة غير موجودة في البطاقة",
    "liste de pièces, réservée à la fiche": "قائمة وثائق مخصصة للبطاقة",
    "L'explication de l'IA a été écartée ({reason}). La réponse vient de la fiche.":
        "تم استبعاد توضيح الذكاء الاصطناعي ({reason}). الجواب مأخوذ من البطاقة.",
    "Pourquoi cette démarche ? Expliquer avec l'IA": "لماذا هذه المسطرة؟ توضيح بالذكاء الاصطناعي",
    "réponse à la place de la personne": "جواب بدل الشخص المعني",
    "délai dépassé": "تجاوز الوقت المحدد",
    "affirmation absente de la fiche": "معلومة غير موجودة في البطاقة",
    "mot ou nom absent de la fiche": "كلمة أو اسم غير موجود في البطاقة",
    "Réponse construite à partir de la fiche, sans IA générative.":
        "جواب مبني على البطاقة، دون ذكاء اصطناعي توليدي.",
    "Information recopiée de la fiche.": "معلومة منقولة من البطاقة.",
    "IA locale active : {model}": "الذكاء الاصطناعي المحلي يعمل: {model}",
    "Recherche par le sens active": "البحث بالمعنى مفعّل",
    "Recherche par mots": "البحث بالكلمات",
    "Assistant génératif indisponible.": "المساعد التوليدي غير متوفر.",
    "Les questions guidées et la recherche dans le catalogue fonctionnent quand même.":
        "الأسئلة الموجهة والبحث في الدليل يعملان رغم ذلك.",
    "Ollama n'est pas démarré sur cette machine.": "برنامج Ollama غير مشغل على هذا الجهاز.",
    "L'assistant génératif est désactivé.": "تم تعطيل المساعد التوليدي.",
    "Comment fonctionne cet assistant ?": "كيف يعمل هذا المساعد؟",
    "Il cherche dans notre catalogue local, qui n'est pas une consultation en temps réel d'Idarati.ma. Le "
    "modèle et la conversation restent sur cet ordinateur et disparaissent avec votre session. N'indiquez "
    "pas de données personnelles : elles ne sont pas nécessaires.":
        "يبحث في دليلنا المحلي، وليس اطلاعا مباشرا على Idarati.ma. يبقى النموذج والمحادثة على هذا الحاسوب "
        "وتختفي المحادثة مع نهاية الجلسة. لا تكتب معطيات شخصية: ليست ضرورية.",
    "Mode démonstration : inclure les fiches fictives": "وضع العرض: إدراج البطاقات الوهمية",
    "Fiche consultée le {date}.": "تم الاطلاع على البطاقة بتاريخ {date}.",
    "Source :": "المصدر:",
    "À confirmer": "تحتاج إلى تأكيد",
    "La source est incomplète : à vérifier auprès de l'administration.":
        "المصدر غير كامل: يجب التحقق لدى الإدارة.",
    "Voir les pièces exigées": "عرض الوثائق المطلوبة",
    "Autres démarches proches ({n})": "مساطر أخرى قريبة ({n})",
    "J'ai compris : {answers}. Confirmez pour préremplir le questionnaire.":
        "فهمت: {answers}. أكّد لملء الاستمارة مسبقا.",
    "Confirmer et commencer la vérification": "التأكيد وبدء التحقق",
    "Commencer la vérification": "بدء التحقق",
    "Commencer sans ces réponses": "البدء دون هذه الأجوبة",
    "Certaines réponses viennent de votre conversation avec l'assistant. Vérifiez-les.":
        "بعض الأجوبة مأخوذة من محادثتك مع المساعد. تحقق منها.",
    "réponse vide": "جواب فارغ",
    "réponse trop longue": "جواب طويل جدا",
    "nombre absent de la fiche": "رقم غير موجود في البطاقة",
    "lien non vérifié": "رابط غير متحقق منه",
    "langue inattendue": "لغة غير متوقعة",
    "écriture inattendue": "كتابة غير متوقعة",
    "répétitions": "تكرار",
    # Informations extraites
    "Informations lues ({n})": "المعلومات المقروءة ({n})",
    "lue dans le document": "مقروءة في الوثيقة",
    "proposée par l'IA locale": "مقترحة من الذكاء الاصطناعي المحلي",
    "corrigée par vous": "صححتها أنت",
    "inconnue": "غير معروفة",
    "Page {n}": "الصفحة {n}",
    "page {n}": "الصفحة {n}",
    "JJ/MM/AAAA": "يوم/شهر/سنة",
    "Nom et prénom": "الاسم الكامل",
    "Numéro du document": "رقم الوثيقة",
    "Numéro d'identité": "رقم الهوية",
    "Date de naissance": "تاريخ الازدياد",
    "Date de délivrance": "تاريخ التسليم",
    "Date d'expiration": "تاريخ انتهاء الصلاحية",
    "Administration émettrice": "الإدارة المسلِّمة",
    "Une erreur ? Corrigez la valeur, ou videz le champ. Une valeur corrigée sert aux alertes mais ne suffit "
    "pas à valider une pièce.":
        "هل هناك خطأ؟ صحح القيمة أو أفرغ الخانة. القيمة المصححة تُستعمل في التنبيهات ولا تكفي للمصادقة على وثيقة.",
    "Enregistrer mes corrections": "حفظ تصحيحاتي",
    "Chercher les informations manquantes avec l'IA locale": "البحث عن المعلومات الناقصة بالذكاء الاصطناعي المحلي",
    "L'IA locale a trouvé {n} information(s), à vérifier.": "عدد المعلومات التي وجدها الذكاء الاصطناعي المحلي: {n}، يجب التحقق منها.",
    "Proposition de l'IA locale": "اقتراح الذكاء الاصطناعي المحلي",
    "D'après le sens du texte. Ce n'est pas une preuve : confirmez la pièce ci-dessous.":
        "حسب معنى النص. ليس دليلا: أكّد الوثيقة أدناه.",
    "Certitude forte : le titre du document correspond.": "يقين قوي: عنوان الوثيقة مطابق.",
    "Certitude moyenne : vérifiez le type.": "يقين متوسط: تحقق من النوع.",
    # Alertes et diagnostic
    "Dates d'expiration": "تواريخ انتهاء الصلاحية",
    "{n} j": "{n} يوما",
    "Expiration imminente": "انتهاء وشيك للصلاحية",
    "Expire bientôt": "تنتهي قريبا",
    "Encore valide": "ما زالت صالحة",
    "Date inconnue": "تاريخ غير معروف",
    "Ancien titre": "وثيقة قديمة",
    "Comprendre le résultat de chaque pièce": "فهم نتيجة كل وثيقة",
    "Expliquer plus simplement": "اشرح بشكل أبسط",
    "Reformulé par {model}, sur cet ordinateur. Le statut reste décidé par les règles.":
        "أعاد الصياغة {model} على هذا الحاسوب. تبقى الحالة محددة بالقواعد.",
    "La reformulation n'était pas fidèle : elle a été écartée.": "لم تكن إعادة الصياغة أمينة: تم استبعادها.",
    "Document attendu": "الوثيقة المنتظرة",
    "Document détecté": "الوثيقة المكتشفة",
    "Informations utilisées": "المعلومات المستعملة",
    "Règle appliquée": "القاعدة المطبقة",
    "Référence": "المرجع",
    "Aucune": "لا شيء",
    "Aucun document": "لا توجد وثيقة",
    "Non fournie (facultative)": "غير مقدمة (اختيارية)",
    "Informations extraites": "المعلومات المستخرجة",
    "Contrôles effectués": "عمليات التحقق",
    "Comparaison entre vos documents": "مقارنة بين وثائقك",
    "Seules les pièces de la même personne sont comparées. Une ressemblance n'est jamais une preuve "
    "d'identité.": "تُقارن فقط وثائق الشخص نفسه. التشابه ليس أبدا دليلا على الهوية.",
    "Concordant": "متطابق",
    "Différence admise": "اختلاف مقبول",
    "Variante à confirmer": "صيغة تحتاج إلى تأكيد",
    "Différence à vérifier": "اختلاف للتحقق",
    "Non comparable": "لا يمكن مقارنته",
    "Information": "المعلومة",
    "Résultat": "النتيجة",
    "Valeurs comparées": "القيم المقارنة",
    "Explication": "التوضيح",
    "Effacer mes données maintenant": "محو بياناتي الآن",
    # Contrôles du moteur
    "Lisibilité": "قابلية القراءة",
    "Type": "النوع",
    "Ancienneté": "تاريخ الإصدار",
    "Dates": "التواريخ",
    "Identité": "الهوية",
    "Présence": "وجود الوثيقة",
    "Ce rapport constitue une aide à la préparation de votre dossier et ne remplace pas la décision "
    "de l'administration compétente.":
        "يشكل هذا التقرير مساعدة على إعداد ملفك ولا يعوض قرار الإدارة المختصة.",
}

# Phrases composées par le moteur : motif français -> arabe, noms et dates conservés.
_ENGINE = [(re.compile(source), target) for source, target in [
    (r"Tous les contrôles applicables sont satisfaits\.", "تم استيفاء جميع عمليات التحقق."),
    (r"Aucun fichier déposé ne correspond à cette pièce\.", "لا يوجد ملف مقابل لهذه الوثيقة."),
    (r"Pièce facultative non fournie\.", "وثيقة اختيارية غير مقدمة."),
    (r"Pièce expirée depuis le ([\d/]+)\.", r"انتهت صلاحية الوثيقة بتاريخ \1."),
    (r"Valable jusqu'au ([\d/]+)\.", r"صالحة إلى غاية \1."),
    (r"La date d'expiration n'a pas pu être lue\.", "تعذرت قراءة تاريخ انتهاء الصلاحية."),
    (r"Aucune date d'expiration indiquée\.", "لا يوجد تاريخ انتهاء صلاحية."),
    (r"Ancien titre demandé : son expiration n'est pas contrôlée\.",
     "الوثيقة القديمة مطلوبة: لا يتم التحقق من انتهاء صلاحيتها."),
    (r"Aucune durée maximale n'est indiquée par la procédure\.", "لا تحدد المسطرة مدة قصوى."),
    (r"Date de délivrance non lue : la limite de (\d+) jours ne peut pas être contrôlée\.",
     r"تعذرت قراءة تاريخ التسليم: لا يمكن التحقق من حد \1 يوما."),
    (r"Délivrée le ([\d/]+), soit (-?\d+) jours? ; maximum (\d+) jours\.",
     r"سُلمت بتاريخ \1، أي منذ \2 يوما؛ الحد الأقصى \3 يوما."),
    (r"La date de délivrance \(([\d/]+)\) est dans le futur\.", r"تاريخ التسليم (\1) في المستقبل."),
    (r"La date de délivrance est postérieure à la date d'expiration\.",
     "تاريخ التسليم لاحق لتاريخ انتهاء الصلاحية."),
    (r"La date de l'acte n'a pas pu être lue\.", "تعذرت قراءة تاريخ العقد."),
    (r"Acte du ([\d/]+), dans l'année en cours\.", r"عقد بتاريخ \1، خلال السنة الجارية."),
    (r"Acte du ([\d/]+), alors que vous déclarez une vente en (\d+)\.",
     r"عقد بتاريخ \1، بينما تصرح ببيع خلال سنة \2."),
    (r"Le nom lu \(« (.+?) »\) diffère de celui de (.+?) \(« (.+?) »\)\.",
     r"الاسم المقروء («\1») يختلف عن اسم \2 («\3»)."),
    (r"Le numéro de pièce d'identité diffère de celui de (.+?)\.", r"رقم وثيقة الهوية يختلف عن رقم \1."),
    (r"Identité cohérente avec (.+?)\.", r"الهوية مطابقة مع \1."),
    (r"Identité impossible à comparer avec (.+?)\.", r"تعذرت مقارنة الهوية مع \1."),
    (r"Aucun nom ni numéro d'identité n'a pu être lu\.", "تعذرت قراءة الاسم ورقم الهوية."),
    (r"Aucune identité lue dans cette pièce\.", "لم تُقرأ أي هوية في هذه الوثيقة."),
    (r"Aucune identité de référence à laquelle comparer\.", "لا توجد هوية مرجعية للمقارنة."),
    (r"Pièce concernant une autre personne : le nom n'est pas comparé au vôtre\.",
     "وثيقة تخص شخصا آخر: لا يُقارن الاسم باسمك."),
    (r"votre profil", "بياناتك"),
    (r"votre titre d'identité", "وثيقة هويتك"),
    (r"Texte extrait avec succès\.", "تمت قراءة النص بنجاح."),
    (r"Reconnu comme « (.+?) » \(confiance élevée\)\.", r"تم التعرف عليها: «\1» (ثقة عالية)."),
    (r"Reconnu comme « (.+?) » \(confiance moyenne\)\.", r"تم التعرف عليها: «\1» (ثقة متوسطة)."),
    (r"Type choisi par vous et confirmé par des mentions du document\.",
     "نوع اخترته أنت وتؤكده عبارات في الوثيقة."),
    (r"Type choisi manuellement, mais le contenu ne le confirme pas \(détecté : (.+?)\)\.",
     r"نوع تم اختياره يدويا لكن المحتوى لا يؤكده (المكتشف: \1)."),
    (r"Une photo ne contient pas de texte à contrôler : une personne doit vérifier son format, son fond et sa "
     r"netteté\.", "لا تحتوي الصورة على نص يمكن التحقق منه: يجب أن يتحقق شخص من حجمها وخلفيتها ووضوحها."),
    (r"Ce fichier ne contient aucun texte lisible : une personne doit le vérifier\.",
     "لا يحتوي هذا الملف على أي نص مقروء: يجب أن يتحقق منه شخص."),
    (r"Le titre correspond, mais aucune information de ce document n'a pu être contrôlée : une personne doit le "
     r"vérifier\.", "العنوان مطابق، لكن تعذر التحقق من أي معلومة في هذه الوثيقة: يجب أن يتحقق منها شخص."),
    (r"Un titre qui correspond ne suffit pas : le contenu doit être contrôlé, sinon une personne le vérifie\.",
     "لا يكفي تطابق العنوان: يجب التحقق من المحتوى، وإلا يتحقق منه شخص."),
    (r"Correspondance possible comme justificatif d'identité\. Acceptation à confirmer auprès de l’administration\.", "وثيقة محتملة لإثبات الهوية. يرجى تأكيد قبولها لدى الإدارة."),
    (r"Correspondance possible comme preuve de résidence\. Acceptation à confirmer auprès de l’administration\.", "وثيقة محتملة لإثبات السكنى. يرجى تأكيد قبولها لدى الإدارة."),
    (r"^Pièce vérifiée par vous : « (.+?) »\. Présentez l'original à l'administration\.",
     r"وثيقة تحققت منها بنفسك: «\1». قدم الأصل إلى الإدارة."),
    (r"^Vérifiez vous-même « (.+?) » \((.+?)\) : .+ Confirmez ensuite la pièce à l'étape « Documents »\.",
     r"تحقق بنفسك من «\1» (\2)، ثم أكدها في مرحلة «الوثائق»."),
    (r"Type non reconnu", "نوع غير معروف"),
    (r"Autre\(s\) fichier\(s\) du même type non retenu\(s\) : (.+?)\.", r"ملفات أخرى من النوع نفسه لم تُعتمد: \1."),
    (r"Aucun texte exploitable : le document est probablement un scan ou une photo\.",
     "لا يوجد نص قابل للقراءة: الوثيقة على الأرجح مسح ضوئي أو صورة."),
    (r"Le fichier est vide\.", "الملف فارغ."),
    (r"Le fichier dépasse (\d+) Mo\.", r"يتجاوز الملف \1 ميغابايت."),
    (r"Le fichier n'est pas un PDF valide\.", "الملف ليس PDF صالحا."),
    (r"Le PDF est protégé par un mot de passe\.", "ملف PDF محمي بكلمة مرور."),
    (r"Le PDF ne contient aucune page\.", "ملف PDF لا يحتوي على أي صفحة."),
    (r"Le PDF est endommagé ou illisible \(\w+\)\.", "ملف PDF تالف أو غير مقروء."),
    # Recommandations
    (r"^Ajoutez la pièce « (.+?) »", r"أضف الوثيقة «\1»"),
    (r", délivrée depuis (\d+) jours au maximum", r"، على ألا يتجاوز تاريخ تسليمها \1 يوما"),
    (r" \(à demander auprès de : (.+?)\)", r" (تُطلب من: \1)"),
    (r"^Demandez un nouvel exemplaire de « (.+?) » : il doit dater de (\d+) jours au maximum\.",
     r"اطلب نسخة جديدة من «\1»: يجب ألا يتجاوز تاريخها \2 يوما."),
    (r"^Renouvelez « (.+?) » puis déposez le nouveau document : il n'est plus valable\.",
     r"جدّد «\1» ثم أضف الوثيقة الجديدة: لم تعد صالحة."),
    (r"^Vérifiez le titulaire de « (.+?) » \((.+?)\) : l'identité ne correspond pas au reste du "
     r"dossier\.", r"تحقق من صاحب «\1» (\2): الهوية لا تطابق باقي الملف."),
    (r"^Vérifiez les dates de « (.+?) » \((.+?)\) : elles se contredisent\.",
     r"تحقق من تواريخ «\1» (\2): إنها متناقضة."),
    (r"Cette pièce est également expirée\.", "هذه الوثيقة منتهية الصلاحية أيضا."),
    (r"^Déposez une version plus lisible de « (.+?) » : de préférence un PDF contenant du texte, non "
     r"protégé par mot de passe, ou une image nette et droite\.",
     r"أضف نسخة أوضح من «\1»: يُفضل ملف PDF يحتوي على نص وغير محمي بكلمة مرور، أو صورة واضحة ومستقيمة."),
    (r"Un fichier déposé n'a pas pu être lu : il s'agit peut-être de cette pièce\.",
     "تعذرت قراءة أحد الملفات المضافة: قد يكون هو هذه الوثيقة."),
    (r"Lu par reconnaissance optique \(confiance (\d+) %\)\.", r"تمت القراءة بالتعرف الضوئي (ثقة \1 %)."),
    (r"La reconnaissance optique est incertaine(?: \(confiance (\d+) %\))?\. Relisez ce document ou "
     r"déposez une image plus nette\.", "قراءة التعرف الضوئي غير مؤكدة. راجع الوثيقة أو أضف صورة أوضح."),
    (r"Ce fichier semble contenir plusieurs documents \(page ([\d, ]+)\)\. Déposez une pièce par "
     r"fichier\.", r"يبدو أن هذا الملف يحتوي على عدة وثائق (الصفحة \1). أضف وثيقة واحدة في كل ملف."),
    (r"Certaines pages numérisées n'ont pas pu être lues\.", "تعذرت قراءة بعض الصفحات الممسوحة."),
    (r"Aucun texte n'a pu être lu, même par reconnaissance optique\.",
     "تعذرت قراءة أي نص، حتى بالتعرف الضوئي."),
    (r"Ce format n'est pas pris en charge\.", "هذه الصيغة غير مدعومة."),
    (r"L'image est endommagée ou illisible\.", "الصورة تالفة أو غير مقروءة."),
    (r"L'image est trop grande[^.]*\.(?: Réduisez sa définition\.)?", "الصورة كبيرة جدا."),
    (r"La lecture a pris trop de temps\. Déposez une image plus simple\.", "استغرقت القراءة وقتا طويلا. أضف صورة أبسط."),
    (r"La lecture automatique a échoué\. Déposez un PDF contenant du texte\.",
     "فشلت القراءة الآلية. أضف ملف PDF يحتوي على نص."),
    (r"Le document dépasse 12 pages, ce que la lecture des scans n'accepte pas\.",
     "تتجاوز الوثيقة 12 صفحة، وهو ما لا تقبله قراءة المسح الضوئي."),
    (r"^Vérifiez que « (.+?) » est bien la pièce « (.+?) »\.", r"تأكد من أن «\1» هي فعلا الوثيقة «\2»."),
    (r"^Contrôlez vous-même « (.+?) » : .+ n'a pas pu être vérifiée automatiquement\.",
     r"تحقق بنفسك من «\1»: تعذر التحقق الآلي من بعض معلوماتها."),
    (r"^Répondez à la question « (.+?) » pour savoir si certaines pièces vous concernent\.",
     r"أجب عن السؤال «\1» لمعرفة ما إذا كانت بعض الوثائق تعنيك."),
    (r"^Retirez « (.+?) » : il fait double emploi avec « (.+?) »\.", r"احذف «\1»: إنه مكرر للملف «\2»."),
    (r"^Remplacez « (.+?) » ou indiquez de quelle pièce il s'agit : son contenu n'a pas pu être lu\.",
     r"استبدل «\1» أو حدد ما هي هذه الوثيقة: تعذرت قراءة محتواها."),
    (r"^Contactez l'administration compétente : la source de cette procédure ne décrit pas votre "
     r"situation\.", "اتصل بالإدارة المختصة: مصدر هذه المسطرة لا يصف وضعيتك."),
    (r"^Vos pièces obligatoires passent tous les contrôles\. Munissez-vous des originaux et confirmez "
     r"les exigences auprès de l'administration avant de vous déplacer\.",
     "اجتازت وثائقك الإلزامية جميع عمليات التحقق. أحضر الأصول وتأكد من المتطلبات لدى الإدارة قبل التنقل."),
    (r"^Les pièces contrôlées sont conformes, mais la source en cite d'autres de façon incomplète\.",
     "الوثائق المتحقق منها مطابقة، لكن المصدر يذكر وثائق أخرى بشكل غير كامل."),
    (r"^La source cite des pièces pour votre situation, mais de façon incomplète\.",
     "يذكر المصدر وثائق لوضعيتك لكن بشكل غير كامل."),
    (r"Faites confirmer la liste « Pièces à confirmer » par l'administration\.",
     "اطلب من الإدارة تأكيد لائحة «وثائق تحتاج إلى تأكيد»."),
    # Alertes, croisement et explications
    (r"« (.+?) » a expiré le ([\d/]+), il y a (\d+) jours?\.", r"انتهت صلاحية «\1» بتاريخ \2، منذ \3 يوما."),
    (r"« (.+?) » expire aujourd'hui \(le ([\d/]+)\)\.", r"تنتهي صلاحية «\1» اليوم (\2)."),
    (r"« (.+?) » expire demain \(le ([\d/]+)\)\.", r"تنتهي صلاحية «\1» غدا (\2)."),
    (r"« (.+?) » expire dans (\d+) jours \(le ([\d/]+)\)\.", r"تنتهي صلاحية «\1» خلال \2 يوما (\3)."),
    (r"Vérifiez si un renouvellement est nécessaire avant votre démarche : la pièce reste valable d'ici là\.",
     "تحقق مما إذا كان التجديد ضروريا قبل المسطرة: تبقى الوثيقة صالحة إلى ذلك الحين."),
    (r"« (.+?) » : la date d'expiration n'a pas pu être lue\. Contrôlez-la sur le document\.",
     r"«\1»: تعذرت قراءة تاريخ انتهاء الصلاحية. تحقق منه في الوثيقة."),
    (r"« (.+?) » : un ancien titre est demandé, son expiration n'est pas un obstacle\.",
     r"«\1»: الوثيقة القديمة مطلوبة، وانتهاء صلاحيتها ليس عائقا."),
    (r"Cette date a été corrigée ou proposée : vérifiez-la sur le document\.",
     "تم تصحيح هذا التاريخ أو اقتراحه: تحقق منه في الوثيقة."),
    (r"Ce contrôle repose sur une valeur corrigée par vous : elle reste à confirmer\.",
     "يعتمد هذا التحقق على قيمة صححتها أنت: تحتاج إلى تأكيد."),
    (r"Ce contrôle repose sur une valeur proposée par l'IA locale : elle reste à confirmer\.",
     "يعتمد هذا التحقق على قيمة اقترحها الذكاء الاصطناعي المحلي: تحتاج إلى تأكيد."),
    (r"Le nom lu \(« (.+?) »\) est une variante possible de celui de (.+?) \(« (.+?) »\), et le numéro "
     r"d'identité est identique\.", r"الاسم المقروء («\1») صيغة محتملة لاسم \2 («\3»)، ورقم الهوية مطابق."),
    (r"Le nom lu \(« (.+?) »\) est une variante possible de celui de (.+?) \(« (.+?) »\) : à confirmer\.",
     r"الاسم المقروء («\1») صيغة محتملة لاسم \2 («\3»): يحتاج إلى تأكيد."),
    (r"La date de naissance lue \(([\d/]+)\) diffère de celle de (.+?) \(([\d/]+)\)\.",
     r"تاريخ الازدياد المقروء (\1) يختلف عن تاريخ \2 (\3)."),
    (r"La date de naissance est postérieure à la date de délivrance\.", "تاريخ الازدياد لاحق لتاريخ التسليم."),
    (r"Type choisi par vous et cohérent avec le sens du texte, d'après l'IA locale\.",
     "نوع اخترته أنت ويتوافق مع معنى النص حسب الذكاء الاصطناعي المحلي."),
    (r"Type proposé par l'IA locale \(« (.+?) »\) : confirmez-le sous le fichier\.",
     r"نوع اقترحه الذكاء الاصطناعي المحلي («\1»): أكّده أسفل الملف."),
    (r"Même nom, sans tenir compte des accents, des espaces ni de l'ordre\.", "الاسم نفسه دون اعتبار الحركات والفراغات والترتيب."),
    (r"Orthographes ou transcriptions proches, et numéro d'identité identique\.", "كتابات متقاربة ورقم هوية مطابق."),
    (r"Orthographes ou transcriptions proches : à confirmer, une ressemblance ne prouve pas l'identité\.",
     "كتابات متقاربة: تحتاج إلى تأكيد، فالتشابه لا يثبت الهوية."),
    (r"Noms différents : incohérence possible si les deux pièces concernent la même personne\.",
     "أسماء مختلفة: قد يكون هناك تناقض إذا كانت الوثيقتان تخصان الشخص نفسه."),
    (r"Alphabets différents : comparaison automatique impossible\.", "أبجديتان مختلفتان: تعذرت المقارنة الآلية."),
    (r"Numéros identiques\.", "الأرقام متطابقة."), (r"Les numéros diffèrent\.", "الأرقام مختلفة."),
    (r"Dates identiques\.", "التواريخ متطابقة."), (r"Les dates de naissance diffèrent\.", "تواريخ الازدياد مختلفة."),
    (r"Adresses concordantes\.", "العناوين متطابقة."),
    (r"Adresses différentes, ce qui correspond à votre situation\.", "عناوين مختلفة، وهو ما يوافق وضعيتك."),
    (r"Adresses différentes\. Aucune règle de la procédure n'impose qu'elles soient identiques\.",
     "عناوين مختلفة. لا تفرض المسطرة أن تكون متطابقة."),
    (r"Le document ne doit pas être expiré à la date de la vérification\.", "يجب ألا تكون الوثيقة منتهية الصلاحية يوم التحقق."),
    (r"Les dates du document ne doivent pas se contredire\.", "يجب ألا تتناقض تواريخ الوثيقة."),
    (r"Le document doit être au nom de la personne concernée\.", "يجب أن تكون الوثيقة باسم الشخص المعني."),
    (r"Le contenu doit correspondre à la pièce demandée\.", "يجب أن يوافق المحتوى الوثيقة المطلوبة."),
    (r"Le texte du document doit être lisible\.", "يجب أن يكون نص الوثيقة مقروءا."),
    (r"Cette pièce est demandée par la procédure\.", "هذه الوثيقة مطلوبة في المسطرة."),
    (r"La procédure demande un document de (\d+) jours au maximum\.", r"تطلب المسطرة وثيقة لا يتجاوز تاريخها \1 يوما."),
    (r"Contrôlez ce document avant votre démarche\.", "تحقق من هذه الوثيقة قبل المسطرة."),
    (r"Aucune action nécessaire\.", "لا يوجد إجراء مطلوب."),
    (r"\(proposition de l'IA locale\)", "(اقتراح الذكاء الاصطناعي المحلي)"), (r"Document illisible", "وثيقة غير مقروءة"),
    (r"Un fichier déposé n'a pas pu être lu : il s'agit peut-être de cette pièce\.",
     "تعذرت قراءة أحد الملفات المضافة: قد يكون هو هذه الوثيقة."),
    # Notes et avertissements
    (r"Taux provisoire : une pièce reste à clarifier dans le questionnaire\.",
     "نسبة مؤقتة: ما زالت وثيقة واحدة تحتاج إلى توضيح في الاستمارة."),
    (r"Taux provisoire : (\d+) pièces restent à clarifier dans le questionnaire\.",
     r"نسبة مؤقتة: عدد الوثائق التي تحتاج إلى توضيح: \1."),
    (r"Taux non calculable : complétez le questionnaire pour déterminer vos pièces\.",
     "لا يمكن حساب النسبة: أكمل الاستمارة لتحديد وثائقك."),
    (r"Taux non calculable : la source ne précise pas les pièces de votre situation\.",
     "لا يمكن حساب النسبة: لا يحدد المصدر وثائق وضعيتك."),
    (r"Aucune pièce obligatoire dans votre situation\.", "لا توجد وثيقة إلزامية في وضعيتك."),
    (r"Doublon de « (.+?) », non pris en compte\.", r"نسخة مكررة من «\1»، لم تؤخذ بعين الاعتبار."),
    (r"Pièce non exigée dans votre situation\.", "وثيقة غير مطلوبة في وضعيتك."),
    (r": indiquez de quelle pièce il s'agit\.", ": حدد ما هي هذه الوثيقة."),
    (r"Pièce non demandée par cette procédure\.", "وثيقة غير مطلوبة في هذه المسطرة."),
    (r"Procédure de démonstration : ses exigences ne sont pas une réglementation vérifiée\.",
     "مسطرة تجريبية: متطلباتها ليست تنظيما تم التحقق منه."),
    (r"Procédure en cours de validation : exigences à confirmer auprès de l'administration\.",
     "مسطرة في طور المصادقة: يجب تأكيد المتطلبات لدى الإدارة."),
    (r"Le document source ne décrit pas le cas d'un étranger résidant hors du Maroc\.",
     "لا تصف الوثيقة المصدر حالة أجنبي مقيم خارج المغرب."),
    (r"Le formulaire de demande \(déclaration sur l'honneur, signature légalisée\) est à remplir en "
     r"plus de ces pièces\. Il n'est pas contrôlé ici\.",
     "يجب أيضا ملء استمارة الطلب (تصريح بالشرف، إمضاء مصادق عليه). لا يتم التحقق منها هنا."),
    (r"Traduction française indicative, vérifier la version arabe\.",
     "ترجمة فرنسية استئناسية، يرجى مراجعة النسخة العربية."),
    (r"\((?:titre)\)", "(العنوان)"), (r"\((?:en-tête)\)", "(أعلى الصفحة)"),
    (r"\((?:corps du texte)\)", "(النص)"),
]]
