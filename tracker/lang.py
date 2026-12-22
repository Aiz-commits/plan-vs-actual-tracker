"""English / French: one choice at the top left of every page. The code stays in English; French is looked up here."""
import streamlit as st

LANGUAGES = {"English": "en", "Français": "fr"}

WORDS = {
    # pages and measures
    "Overview": "Vue d'ensemble", "Company": "Entreprise", "Forecast": "Prévision", "Your own data": "Vos données",
    "Measure": "Mesure", "Metric": "Mesure", "Period": "Période", "Result": "Résultat", "Type": "Type", "Amount": "Montant",
    "Revenue": "Chiffre d'affaires", "Azure growth": "Croissance d'Azure", "Gross margin": "Marge brute",
    "Operating expenses": "Charges d'exploitation", "Net interest income": "Marge nette d'intérêts",
    "Adjusted expense": "Charges ajustées", "Adjusted EPS": "BPA ajusté", "Capital spending": "Investissements",
    "EPS": "BPA", "Gross margin %": "Marge brute %", "Budget": "Budget",
    # results
    "Big miss": "Gros écart", "Small miss": "Petit écart", "On plan": "Dans le plan", "Big beat": "Bien mieux",
    "No result yet": "Pas encore de résultat",
    # tables and charts
    "Original plan": "Plan d'origine", "Actual": "Réel", "Gap": "Écart", "Gap %": "Écart %", "Reason given": "Raison donnée",
    "Plan source": "Source du plan", "Actual source": "Source du réel", "None given": "Aucun", "Reported": "Publié",
    "Estimate": "Estimation", "Worst case": "Pire cas", "Base case": "Cas de base", "Best case": "Meilleur cas",
    "Plan from": "Plan de", "Plan to": "Plan à", "Company plan": "Plan de l'entreprise", "Open": "Ouvrir",
    "No reason recorded yet.": "Pas encore de raison notée.", "Download as Excel": "Télécharger en Excel",
    # Excel
    "Summary": "Résumé", "Plan vs actual": "Plan et réel", "Budget vs actual": "Budget et réel", "Guidance": "Plans publiés",
    "Plan (low)": "Plan (bas)", "Plan (high)": "Plan (haut)", "Range (±)": "Marge (±)",
    "Company plan (low)": "Plan de l'entreprise (bas)", "Company plan (high)": "Plan de l'entreprise (haut)",
    "Plans with a result": "Plans avec un résultat", "Latest main result": "Dernier résultat principal",
    "Forecast, this year": "Prévision, cette année", "Year in progress": "Année en cours", "Not reported yet": "Pas encore publié",
    # reasons (data/variance_reasons.csv) and notes on the forecast page
    "A $4.5 billion charge for H20 chip stock and purchase commitments, after the US began requiring a licence to export H20 to China in April 2025. Without it, Nvidia put its non-GAAP gross margin at 71.3%.":
        "Une charge de 4,5 milliards $ sur le stock et les commandes de puces H20, après que les États-Unis ont exigé en avril 2025 une licence pour exporter le H20 vers la Chine. Sans elle, Nvidia estime sa marge brute non-GAAP à 71,3 %.",
    "Nvidia did not say why spending came in below its own plan. It only explained why costs rose from the year before: computing costs, pay and more employees.":
        "Nvidia n'a pas dit pourquoi ses dépenses sont restées sous son plan. Elle explique seulement la hausse par rapport à l'année d'avant : coûts de calcul, salaires et plus d'employés.",
    "Data center growth from the launch of Rubin, standalone Vera CPUs and Blackwell Ultra. It also shipped $2.4 billion of data center products to China, while its plan had assumed no data center compute revenue from China.":
        "Croissance des centres de données avec le lancement de Rubin, des processeurs Vera vendus seuls et de Blackwell Ultra. Nvidia a aussi livré 2,4 milliards $ de produits pour centres de données en Chine, alors que son plan n'y prévoyait aucun revenu de calcul.",
    "Core infrastructure grew faster than Microsoft expected, mainly from its largest customers.":
        "L'infrastructure de base a grandi plus vite que prévu par Microsoft, surtout grâce à ses plus gros clients.",
    "More efficient use of its processors and earlier delivery of new capacity, which customers used quickly. GitHub Copilot use was also higher than expected.":
        "Une meilleure utilisation de ses processeurs et de nouvelles capacités livrées plus tôt, vite utilisées par les clients. GitHub Copilot a aussi été plus utilisé que prévu.",
    "Strong demand for Foundry (its AI platform) and better use of existing processors, which freed capacity for customers.":
        "Forte demande pour Foundry (sa plateforme d'IA) et meilleure utilisation des processeurs existants, ce qui a libéré de la capacité pour les clients.",
    "Nvidia's current quarter has 14 weeks instead of 13. The forecast does not add the extra week, so the real figures could be higher.":
        "Le trimestre en cours de Nvidia compte 14 semaines au lieu de 13. La prévision n'ajoute pas cette semaine : les vrais chiffres pourraient être plus élevés.",
    "The company says its plan is on track. This forecast is higher because spending has grown faster than last year. It assumes no further acquisitions.":
        "L'entreprise dit que son plan est en bonne voie. Cette prévision est plus haute car les dépenses augmentent plus vite que l'an dernier. Elle ne suppose aucune nouvelle acquisition.",
    "The company recently raised the bottom of its range to $6.07, so it expects a stronger last quarter than this forecast does.":
        "L'entreprise a récemment relevé le bas de sa fourchette à 6,07 $ : elle attend donc un dernier trimestre plus fort que cette prévision.",
}


def default_language(locale):
    """French for French and Arabic browsers (common in Morocco), English for everyone else."""
    return "Français" if (locale or "").lower()[:2] in ("fr", "ar") else "English"


def choose_language():
    choice = st.segmented_control("Language / Langue", list(LANGUAGES), default=default_language(st.context.locale),
                                  required=True, key="language", label_visibility="collapsed", bind="query-params")
    st.session_state["lang"] = LANGUAGES.get(choice, "en")


def french():
    return st.session_state.get("lang", "en") == "fr"


def t(en, fr=None):
    """The French text when French is chosen: the one given here, else the one in WORDS."""
    return (fr if fr is not None else WORDS.get(en, en)) if french() else en


def num(text):
    """'1.5' -> '1,5' in French."""
    return text.replace(".", ",") if french() else text
