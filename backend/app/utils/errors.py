"""Centralised error taxonomy, friendly explanations and exception handling.

Every technical failure is mapped to a merchant-friendly explanation in the
selected language plus a recommended action (see section 19 of the spec).
"""
from __future__ import annotations

from enum import Enum


class ErrorCategory(str, Enum):
    INVALID_BUSINESS_INFO = "invalid_business_information"
    MISSING_FIELD = "missing_required_field"
    INVALID_DOCUMENT = "invalid_document"
    IDENTITY_MISMATCH = "identity_mismatch"
    BANK_DETAILS = "bank_details_issue"
    AUTH_FAILURE = "authentication_failure"
    RATE_LIMIT = "rate_limit"
    SERVICE_UNAVAILABLE = "service_unavailable"
    UNKNOWN = "unknown_error"
    # App-level categories
    OCR_FAILURE = "ocr_failure"
    TRANSLATION_FAILURE = "translation_failure"
    AI_FAILURE = "ai_api_failure"
    LOW_CONFIDENCE = "low_confidence_extraction"
    NAME_MISMATCH = "name_mismatch"
    NETWORK_ERROR = "network_error"


RETRYABLE_CATEGORIES = {
    ErrorCategory.RATE_LIMIT,
    ErrorCategory.SERVICE_UNAVAILABLE,
    ErrorCategory.NETWORK_ERROR,
    ErrorCategory.AI_FAILURE,
}


class AppError(Exception):
    """Application error carrying an HTTP status, category and safe message."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int = 400,
        category: ErrorCategory = ErrorCategory.UNKNOWN,
        detail: dict | None = None,
        suggested_fix: str | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.category = category
        self.detail = detail or {}
        self.suggested_fix = suggested_fix


# --------------------------------------------------------------------------- #
# Merchant-friendly error explanations (English base + supported languages)
# --------------------------------------------------------------------------- #
# keys: category -> language -> {"technical": str, "friendly": str, "action": str}
FRIENDLY_ERRORS: dict[str, dict[str, dict[str, str]]] = {
    "identity_mismatch": {
        "en": {
            "technical": "Account holder name mismatch.",
            "friendly": "The name on your bank account does not match the name on your PAN card.",
            "action": "Check both documents. If both are correct, upload a matching document or ask your bank to update the name.",
        },
        "ta": {
            "technical": "கணக்கு வைத்திருப்போர் பெயர் பொருந்தவில்லை.",
            "friendly": "உங்கள் வங்கி கணக்கில் உள்ள பெயரும் PAN கார்டில் உள்ள பெயரும் வேறுபடுகிறது. தயவுசெய்து சரிபார்க்கவும்.",
            "action": "இரு ஆவணங்களையும் சரிபார்க்கவும். இரண்டும் சரியாக இருந்தால், பொருந்தும் ஆவணத்தைப் பதிவேற்றவும்.",
        },
        "hi": {
            "technical": "खाताधारक के नाम में मेल नहीं है.",
            "friendly": "आपके बैंक खाते का नाम और PAN कार्ड का नाम अलग दिखाई दे रहा है। कृपया जांच करें।",
            "action": "दोनों दस्तावेज़ जांचें। दोनों सही हैं तो मेल खाता दस्तावेज़ अपलोड करें या बैंक से नाम सुधारवाएँ।",
        },
        "hinglish": {
            "technical": "Account holder name match nahi ho raha.",
            "friendly": "Bank account aur PAN card par naam match nahi ho raha. Please ek baar check karein.",
            "action": "Dono documents check karein. Dono sahi hain toh match wala document upload karein ya bank se naam update karwayein.",
        },
        "te": {
            "technical": "ఖాతాదారుని పేరు సరిపోలడం లేదు.",
            "friendly": "మీ బ్యాంక్ ఖాతాలోని పేరు, PAN కార్డ్‌లోని పేరు వేరుగా ఉన్నాయి. దయచేసి తనిఖీ చేయండి.",
            "action": "రెండు పత్రాలను తనిఖీ చేయండి. రెండూ సరైనవైతే, సరిపోలే పత్రాన్ని అప్‌లోడ్ చేయండి.",
        },
        "kn": {
            "technical": "ಖಾತೆದಾರರ ಹೆಸರು ಹೊಂದಿಕೆಯಾಗುತ್ತಿಲ್ಲ.",
            "friendly": "ನಿಮ್ಮ ಬ್ಯಾಂಕ್ ಖಾತೆಯ ಹೆಸರು ಮತ್ತು PAN ಕಾರ್ಡ್‌ನ ಹೆಸರು ಬೇರೆಯಾಗಿ ಕಾಣುತ್ತಿದೆ. ದಯವಿಟ್ಟು ಪರಿಶೀಲಿಸಿ.",
            "action": "ಎರಡೂ ದಾಖಲೆಗಳನ್ನು ಪರಿಶೀಲಿಸಿ. ಎರಡೂ ಸರಿಯಾದರೆ, ಹೊಂದಿಕೆಯಾಗುವ ದಾಖಲೆಯನ್ನು ಅಪ್‌ಲೋಡ್ ಮಾಡಿ.",
        },
    },
    "missing_required_field": {
        "en": {
            "technical": "Missing required field.",
            "friendly": "Some information needed for onboarding is missing.",
            "action": "Fill in the highlighted fields in your business profile.",
        },
        "ta": {
            "technical": "தேவையான தகவல் இல்லை.",
            "friendly": "ஆன்‌போர்டிங்கிற்குத் தேவையான சில தகவல்கள் இல்லை.",
            "action": "உங்கள் வணிகச் சுயவிவரத்தில் குறிக்கப்பட்ட புலங்களை நிரப்பவும்.",
        },
        "hi": {
            "technical": "आवश्यक फ़ील्ड ग़ायब है.",
            "friendly": "ऑनबोर्डिंग के लिए कुछ ज़रूरी जानकारी मौजूद नहीं है।",
            "action": "अपनी बिज़नेस प्रोफ़ाइल में हाइलाइट किए गए फ़ील्ड भरें।",
        },
        "hinglish": {
            "technical": "Zaroori field missing hai.",
            "friendly": "Onboarding ke liye kuch zaroori information abhi nahi hai.",
            "action": "Apni business profile mein highlight hue fields bhar dein.",
        },
        "te": {
            "technical": "అవసరమైన ఫీల్డ్ లేదు.",
            "friendly": "ఆన్‌బోర్డింగ్‌కు కొన్ని ముఖ్యమైన సమాచారం లేదు.",
            "action": "మీ వ్యాపార ప్రొఫైల్‌లో హైలైట్ చేసిన ఫీల్డ్‌లను పూరించండి.",
        },
        "kn": {
            "technical": "ಅಗತ್ಯವಾದ ಕ್ಷೇತ್ರ ಇಲ್ಲ.",
            "friendly": "ಆನ್‌ಬೋರ್ಡಿಂಗ್‌ಗೆ ಬೇಕಾದ ಕೆಲ ಮಾಹಿತಿ ಇಲ್ಲ.",
            "action": "ನಿಮ್ಮ ವ್ಯಾಪಾರ ಪ್ರೊಫೈಲ್‌ನಲ್ಲಿ ಹೈಲೈಟ್ ಆದ ಕ್ಷೇತ್ರಗಳನ್ನು ತುಂಬಿ.",
        },
    },
    "invalid_document": {
        "en": {
            "technical": "Document failed a validation rule.",
            "friendly": "We could not accept this document as uploaded.",
            "action": "Check that the image is clear, complete and matches the expected document type, then upload again.",
        },
        "ta": {
            "technical": "ஆவணம் சரிபார்ப்பில் தோல்வி.",
            "friendly": "பதிவேற்றிய ஆவணத்தை ஏற்க முடியவில்லை.",
            "action": "படம் தெளிவாகவும் முழுமையாகவும் இருக்கிறதா என்று சரிபார்த்து மீண்டும் பதிவேற்றவும்.",
        },
        "hi": {
            "technical": "दस्तावेज़ सत्यापन में असफल।",
            "friendly": "हम अपलोड किए गए दस्तावेज़ को स्वीकार नहीं कर सके।",
            "action": "जाँचें कि छवि स्पष्ट और पूरी है और सही दस्तावेज़ प्रकार की है, फिर दोबारा अपलोड करें।",
        },
        "hinglish": {
            "technical": "Document validation fail ho gaya.",
            "friendly": "Aapka uploaded document accept nahi ho paya.",
            "action": "Check karein ki image clear aur complete hai aur sahi document type ki hai, phir dobara upload karein.",
        },
        "te": {
            "technical": "పత్రం ధృవీకరణలో విఫలమైంది.",
            "friendly": "అప్‌లోడ్ చేసిన పత్రాన్ని అంగీకరించలేకపోయాము.",
            "action": "చిత్రం స్పష్టంగా, పూర్తిగా మరియు సరైన పత్ర రకంగా ఉందో తనిఖీ చేసి, మళ్లీ అప్‌లోడ్ చేయండి.",
        },
        "kn": {
            "technical": "ದಾಖಲೆ ಪರಿಶೀಲನೆ ವಿಫಲವಾಗಿದೆ.",
            "friendly": "ನೀವು ಅಪ್‌ಲೋಡ್ ಮಾಡಿದ ದಾಖಲೆಯನ್ನು ಸ್ವೀಕರಿಸಲಾಗಲಿಲ್ಲ.",
            "action": "ಚಿತ್ರ ಸ್ಪಷ್ಟವಾಗಿದೆ ಮತ್ತು ಪೂರ್ಣವಾಗಿದೆಯೇ, ಸರಿಯಾದ ದಾಖಲೆಯ ಪ್ರಕಾರವಿದೆಯೇ ಎಂದು ಪರಿಶೀಲಿಸಿ, ನಂತರ ಮತ್ತೆ ಅಪ್‌ಲೋಡ್ ಮಾಡಿ.",
        },
    },
    "bank_details_issue": {
        "en": {
            "technical": "Bank details issue.",
            "friendly": "There is a problem with the bank information provided (e.g. invalid IFSC).",
            "action": "Re-check the IFSC code and account number on your bank passbook or cheque.",
        },
        "ta": {
            "technical": "வங்கி விவரங்களில் பிரச்சினை.",
            "friendly": "வழங்கப்பட்ட வங்கி தகவலில் பிரச்சினை உள்ளது (எ.கா. தவறான IFSC).",
            "action": "பாஸ்புக் அல்லது செக்கில் IFSC மற்றும் கணக்கு எண்ணை மீண்டும் சரிபார்க்கவும்.",
        },
        "hi": {
            "technical": "बैंक विवरण में समस्या।",
            "friendly": "दिए गए बैंक जानकारी में कोई समस्या है (जैसे ग़लत IFSC)।",
            "action": "पासबुक या चेक पर IFSC और खाता नंबर दोबारा जाँचें।",
        },
        "hinglish": {
            "technical": "Bank details mein problem hai.",
            "friendly": "Di gayi bank information mein kuch gadbad hai (jaise galat IFSC).",
            "action": "Passbook ya cheque par IFSC aur account number dobara check karein.",
        },
        "te": {
            "technical": "బ్యాంక్ వివరాల సమస్య.",
            "friendly": "ఇచ్చిన బ్యాంక్ సమాచారంలో సమస్య ఉంది (ఉదా. తప్పు IFSC).",
            "action": "పాస్‌బుక్ లేదా చెక్‌లో IFSC మరియు ఖాతా నంబర్‌ను మళ్లీ తనిఖీ చేయండి.",
        },
        "kn": {
            "technical": "ಬ್ಯಾಂಕ್ ವಿವರಗಳ ಸಮಸ್ಯೆ.",
            "friendly": "ನೀಡಿದ ಬ್ಯಾಂಕ್ ಮಾಹಿತಿಯಲ್ಲಿ ಸಮಸ್ಯೆ ಇದೆ (ಉದಾ. ತಪ್ಪು IFSC).",
            "action": "ಪಾಸ್‌ಬುಕ್ ಅಥವಾ ಚೆಕ್‌ನಲ್ಲಿ IFSC ಮತ್ತು ಖಾತೆ ಸಂಖ್ಯೆಯನ್ನು ಮತ್ತೆ ಪರಿಶೀಲಿಸಿ.",
        },
    },
    "service_unavailable": {
        "en": {
            "technical": "Service temporarily unavailable.",
            "friendly": "A service we depend on is not responding right now.",
            "action": "Please wait a moment and try again. Your progress is saved.",
        },
        "ta": {
            "technical": "சேவை தற்காலிகமாகக் கிடைக்கவில்லை.",
            "friendly": "நாங்கள் நம்பும் சேவை தற்போது பதிலளிக்கவில்லை.",
            "action": "சிறிது நேரம் காத்திருந்து மீண்டும் முயற்சிக்கவும். உங்கள் முன்னேற்றம் சேமிக்கப்பட்டுள்ளது.",
        },
        "hi": {
            "technical": "सेवा अस्थायी रूप से अनुपलब्ध है।",
            "friendly": "हमारी एक सेवा अभी जवाब नहीं दे रही है।",
            "action": "कृपया एक क्षण रुकें और दोबारा कोशिश करें। आपकी प्रगति सुरक्षित है।",
        },
        "hinglish": {
            "technical": "Service abhi available nahi hai.",
            "friendly": "Ek service abhi response nahi de rahi.",
            "action": "Thoda ruk kar dobara try karein. Aapka progress save hai.",
        },
        "te": {
            "technical": "సేవ తాత్కాలికంగా అందుబాటులో లేదు.",
            "friendly": "మేము ఆధారపడే సేవ ప్రస్తుతం స్పందించడం లేదు.",
            "action": "కాసేపు వేచి ఉండి మళ్లీ ప్రయత్నించండి. మీ పురోగతి సురక్షితంగా ఉంది.",
        },
        "kn": {
            "technical": "ಸೇವೆ ತಾತ್ಕಾಲಿಕವಾಗಿ ಲಭ್ಯವಿಲ್ಲ.",
            "friendly": "ನಾವು ಅವಲಂಬಿಸಿರುವ ಸೇವೆ ಈಗ ಪ್ರತಿಕ್ರಿಯಿಸುತ್ತಿಲ್ಲ.",
            "action": "ಸ್ವಲ್ಪ ಕಾಯಿರಿ ಮತ್ತು ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ. ನಿಮ್ಮ ಪ್ರಗತಿ ಉಳಿದಿದೆ.",
        },
    },
    "ocr_failure": {
        "en": {
            "technical": "OCR could not read this document.",
            "friendly": "We could not read the text in this image automatically.",
            "action": "Upload a sharper photo of the document, or enter the details manually for review.",
        },
        "ta": {
            "technical": "OCR இந்த ஆவணத்தைப் படிக்க முடியவில்லை.",
            "friendly": "இந்தப் படத்தின் உரையை தானாகப் படிக்க முடியவில்லை.",
            "action": "ஆவணத்தின் தெளிவான புகைப்படத்தைப் பதிவேற்றவும் அல்லது விவரங்களை கைமுறையாக உள்ளிடவும்.",
        },
        "hi": {
            "technical": "OCR इस दस्तावेज़ को नहीं पढ़ सका।",
            "friendly": "हम इस छवि का टेक्स्ट स्वचालित रूप से नहीं पढ़ सके।",
            "action": "दस्तावेज़ की साफ़ तस्वीर अपलोड करें, या विवरण खुद भरकर जाँचें।",
        },
        "hinglish": {
            "technical": "OCR document read nahi kar paya.",
            "friendly": "Is image ka text automatically read nahi hua.",
            "action": "Document ki clear photo upload karein, ya details manually enter karke confirm karein.",
        },
        "te": {
            "technical": "ఈ పత్రాన్ని OCR చదవలేకపోయింది.",
            "friendly": "ఈ చిత్రంలోని వచనాన్ని స్వయంచాలకంగా చదవలేకపోయాము.",
            "action": "పత్రం యొక్క స్పష్టమైన ఫోటోను అప్‌లోడ్ చేయండి లేదా వివరాలను మాన్యువల్‌గా నమోదు చేయండి.",
        },
        "kn": {
            "technical": "OCR ಈ ದಾಖಲೆಯನ್ನು ಓದಲಾಗಲಿಲ್ಲ.",
            "friendly": "ಈ ಚಿತ್ರದ ಪಠ್ಯವನ್ನು ಸ್ವಯಂಚಾಲಿತವಾಗಿ ಓದಲಾಗಲಲ್ಲ.",
            "action": "ದಾಖಲೆಯ ಸ್ಪಷ್ಟ ಫೋಟೋವನ್ನು ಅಪ್‌ಲೋಡ್ ಮಾಡಿ, ಅಥವಾ ವಿವರಗಳನ್ನು ಕೈಯಾರೆ ನಮೂದಿಸಿ.",
        },
    },
}


def friendly_error(category: ErrorCategory | str, language: str = "en") -> dict[str, str]:
    """Return {technical, friendly, action, category} for a given error category."""
    key = category.value if isinstance(category, ErrorCategory) else str(category)
    entry = FRIENDLY_ERRORS.get(key, {})
    localized = entry.get(language) or entry.get("en") or {
        "technical": key,
        "friendly": "Something went wrong while processing your request.",
        "action": "Please try again. If the problem continues, check the Issue Centre.",
    }
    return {
        "category": key,
        "technical": localized.get("technical", key),
        "friendly": localized.get("friendly", ""),
        "action": localized.get("action", ""),
        "severity": "error",
        "resolution_status": "open",
    }
