"""Textes arabes propres à l'espace citoyen ; le reste vient de M3.

À faire relire par un locuteur natif avant tout usage public, comme ceux de M3.
"""
from __future__ import annotations

from typing import Any

from modules.m3_verification import i18n as m3

AR = {
    "Tableau de bord": "لوحة القيادة", "Procédures": "المساطر", "Mon dossier": "ملفي",
    "Assistant IA": "المساعد الذكي", "Mon profil": "معلوماتي الشخصية", "Aide": "المساعدة",
    "Espace": "الفضاء", "Citoyen": "المواطن", "Administrateur": "الإدارة",
    "Bonjour {name}": "مرحبا {name}", "Bonjour": "مرحبا",
    "Retrouvez vos dossiers et ce qu'il reste à faire avant de vous déplacer.":
        "تجدون هنا ملفاتكم وما تبقى القيام به قبل التنقل.",
    "Dossiers ouverts": "الملفات المفتوحة", "Dossiers vérifiés": "ملفات تم التحقق منها",
    "Pièces à régler": "وثائق تحتاج إلى معالجة", "Démarches disponibles": "المساطر المتوفرة",
    "dans cette session": "في هذه الجلسة",
    "obligatoires, manquantes ou non conformes": "إلزامية، ناقصة أو غير مطابقة",
    "fiches consultables": "بطاقات متاحة للاطلاع", "bilan disponible": "النتيجة متوفرة",
    "Connectez-vous pour retrouver vos démarches et vos dossiers.": "سجلوا الدخول للعثور على مساطركم وملفاتكم.",
    "Votre session a expiré. Reconnectez-vous avec le même compte pour retrouver vos dossiers.":
        "انتهت مدة الجلسة. أعيدوا تسجيل الدخول بالحساب نفسه لاسترجاع ملفاتكم.",
    "Connexion": "تسجيل الدخول", "Créer un compte": "إنشاء حساب", "Adresse électronique": "البريد الإلكتروني",
    "Mot de passe": "كلمة المرور", "Se connecter": "دخول", "Nom complet": "الاسم الكامل",
    "Mot de passe (12 caractères minimum)": "كلمة المرور (12 حرفا على الأقل)", "Créer mon compte": "إنشاء حسابي",
    "Utilisez uniquement des documents fictifs.": "استعملوا وثائق خيالية فقط.",
    "Identifiants incorrects.": "بيانات الدخول غير صحيحة.", "Espace citoyen": "فضاء المواطن",
    "Se déconnecter": "تسجيل الخروج",
    "Résumés enregistrés dans votre compte. Aucun fichier n'est conservé.":
        "ملخصات محفوظة في حسابكم. لا يتم الاحتفاظ بأي ملف.",
    "Vos dossiers et vos fichiers restent dans cette session et disparaissent à la déconnexion. Enregistrez un "
    "résumé depuis le bilan pour le garder.":
        "تبقى ملفاتكم ووثائقكم في هذه الجلسة وتختفي عند تسجيل الخروج. احفظوا ملخصا من صفحة النتيجة للاحتفاظ به.",
    "Garder un résumé dans votre compte : date, démarche, taux et nombre de pièces conformes. Aucun fichier n'est "
    "conservé.": "الاحتفاظ بملخص في حسابكم: التاريخ والمسطرة والنسبة وعدد الوثائق المطابقة. لا يتم حفظ أي ملف.",
    "Enregistrer le résumé": "حفظ الملخص", "Résumé enregistré": "تم حفظ الملخص",
    "Résumé enregistré dans votre historique.": "تم حفظ الملخص في سجلكم.",
    "Effacer aussi l'historique enregistré dans mon compte": "مسح السجل المحفوظ في حسابي أيضا",
    "Votre compte conserve votre nom, votre adresse électronique et les résumés que vous choisissez d'enregistrer. "
    "Le texte ci-dessous concerne vos documents.":
        "يحتفظ حسابكم باسمكم وبريدكم الإلكتروني والملخصات التي تختارون حفظها. النص أدناه يخص وثائقكم.",
    "Démarches officielles": "المساطر الرسمية",
    "validées et publiées": "تمت المصادقة عليها ونشرها", "Aucune démarche publiée": "لا توجد أي مسطرة منشورة",
    "Les fiches apparaissent ici dès qu'un administrateur les a validées.":
        "تظهر البطاقات هنا فور مصادقة الإدارة عليها.",
    "Démarches en attente de validation ({n})": "مساطر في انتظار المصادقة ({n})",
    "Leurs pièces ne sont pas encore confirmées. Consultez la page officielle avant de vous déplacer.":
        "لم يتم تأكيد وثائقها بعد. يرجى الاطلاع على الصفحة الرسمية قبل التنقل.",
    "Fiche en révision": "بطاقة قيد المراجعة",
    "L'administration a retiré cette fiche pour la corriger. Votre dossier est conservé.":
        "سحبت الإدارة هذه البطاقة لتصحيحها. ملفكم محفوظ.",
    "Relevées sur Idarati.ma, avec leurs pièces et leur source.": "مأخوذة من بوابة إدارتي مع وثائقها ومصدرها.",
    "Fiche officielle d'Idarati.ma, contrôlée le {date} : le contenu relevé est identique à la page publiée.":
        "بطاقة رسمية من بوابة إدارتي، تمت مراجعتها بتاريخ {date}: المحتوى مطابق للصفحة المنشورة.",
    "Le portail ne précise pas {n} ligne(s) de cette fiche. Elles sont signalées ci-dessous, à confirmer auprès de "
    "l'administration.": "لا توضح البوابة {n} من أسطر هذه البطاقة. هي مبينة أدناه ويجب تأكيدها لدى الإدارة.",
    "Non communiqué par le portail : {names}.": "معلومات غير متوفرة في البوابة: {names}.",
    "Mes dossiers": "ملفاتي", "Historique des vérifications": "سجل عمليات التحقق",
    "Aucun dossier pour le moment": "لا يوجد أي ملف حاليا",
    "Choisissez une démarche pour connaître vos pièces et vérifier vos documents.":
        "اختاروا مسطرة لمعرفة الوثائق المطلوبة والتحقق من وثائقكم.",
    "Choisir une démarche": "اختيار مسطرة", "Décrire mon besoin": "وصف حاجتي",
    "Reprendre": "متابعة", "Rapport PDF": "تقرير PDF", "Retirer": "حذف", "Date": "التاريخ",
    "Démarche": "المسطرة", "Résultat": "النتيجة", "Complétude": "نسبة الاكتمال",
    "Pas encore vérifié": "لم يتم التحقق بعد", "Étape : {step}": "المرحلة: {step}",
    "{n} conforme(s)": "مطابقة: {n}", "{n} manquante(s)": "ناقصة: {n}",
    "{n} expirée(s)": "منتهية الصلاحية: {n}", "{n} à vérifier": "تحتاج إلى مراجعة: {n}",
    "Complet": "مكتمل", "À compléter": "غير مكتمل",
    "Vos dossiers restent dans cette session et disparaissent à sa fermeture.":
        "تبقى ملفاتكم في هذه الجلسة وتختفي عند إغلاقها.",
    "Votre identité sert à repérer une pièce établie à un autre nom. Elle préremplit vos nouveaux dossiers.":
        "تساعد هويتكم على رصد وثيقة صادرة باسم آخر، وتملأ ملفاتكم الجديدة تلقائيا.",
    "Enregistrer": "حفظ", "Profil enregistré.": "تم حفظ المعلومات.",
    "Mes données": "معطياتي", "Effacer toutes mes données": "مسح جميع معطياتي",
    "Vos données ont été effacées.": "تم مسح معطياتكم.",
    "Supprime votre profil, vos dossiers, vos fichiers et la conversation de cette session.":
        "يحذف معلوماتكم وملفاتكم ووثائقكم والمحادثة من هذه الجلسة.",
    "Indiquez au moins un nom, un prénom ou un numéro.": "أدخلوا على الأقل اسما أو رقما.",
    "Le numéro ne doit contenir que des lettres et des chiffres.": "يجب أن يحتوي الرقم على حروف وأرقام فقط.",
    "Prototype académique, sans affiliation avec une administration.": "نموذج أكاديمي لا ينتمي إلى أي إدارة.",
    "Démarche en cours de validation : confirmez ses exigences auprès de l'administration.":
        "المسطرة قيد المصادقة: يرجى تأكيد المتطلبات لدى الإدارة.",
    "Une erreur inattendue est survenue. Vos dossiers ouverts sont conservés. Réessayez ; si l'erreur revient, "
    "changez de page.": "حدث خطأ غير متوقع. ملفاتكم المفتوحة محفوظة. حاولوا مرة أخرى، وإذا تكرر الخطأ فغيروا الصفحة.",
    "Réessayer": "إعادة المحاولة",
    "La base est momentanément occupée. Réessayez dans quelques secondes.":
        "قاعدة البيانات مشغولة مؤقتا. حاولوا مرة أخرى بعد بضع ثوان.",
    "Base de données indisponible.": "قاعدة البيانات غير متوفرة.",
    "Mode démonstration : identités et documents fictifs.": "وضع العرض: هويات ووثائق خيالية.",
}


for _text, _arabic in AR.items():  # les composants de M3 affichent aussi certains de ces textes
    m3.AR.setdefault(_text, _arabic)


def tr(text: str, **values: Any) -> str:
    if m3.language() == "ar" and text in AR:
        return AR[text].format(**values) if values else AR[text]
    return m3.t(text, **values)
