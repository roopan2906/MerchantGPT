"""Versioned onboarding rule data.

Everything in this module is deterministic reference data — the LLM can never
modify it. Each entry mirrors a row in `onboarding_rules` / reference tables
and is loaded by the seed service with an explicit version + source.
"""
from __future__ import annotations

from datetime import date

RULE_VERSION = "1.0.0"
RULE_SOURCE = "MerchantGPT internal onboarding rules (demo configuration)"  # replace with the authoritative source before production use
GST_RULE_VERSION = "gst-guidance-1.0.0"
MCC_RULE_VERSION = "mcc-mapping-1.0.0"

# --------------------------------------------------------------------------- #
# Document requirement rules (Agent 2 — Document Requirement Advisor)
# --------------------------------------------------------------------------- #
# status: required | not_needed | conditional | optional | pending_confirmation
# applies_to: list of entity types, or ["*"] for all entities
DOC_RULES: list[dict] = [
    {
        "rule_key": "doc_req_personal_pan",
        "document_key": "personal_pan",
        "name": {"en": "Personal PAN", "ta": "தனிநபர் PAN", "hi": "व्यक्तिगत PAN"},
        "applies_to": ["individual", "sole_proprietorship", "partnership", "llp", "private_limited", "public_limited", "trust", "cooperative"],
        "status": {
            "individual": "required",
            "sole_proprietorship": "required",
            "partnership": "conditional",
            "llp": "conditional",
            "private_limited": "conditional",
            "public_limited": "conditional",
            "trust": "conditional",
            "cooperative": "conditional",
        },
        "reason": "Identity and tax identification of the owner / authorised signatory.",
        "explanation": {
            "en": "Your PAN identifies you for tax purposes. Payment partners use it to verify who owns the business account.",
            "ta": "உங்கள் PAN வரிநோக்கில் உங்களை அடையாளம் காட்டுகிறது. கட்டண இணையாளர்கள் கணக்கு உரிமையாளரை சரிபார்க்ப் பயன்படுத்துகின்றனர்.",
            "hi": "आपका PAN कर उद्देश्य के लिए आपकी पहचान बताता है। पेमेंट पार्टनर इससे खाते के मालिक की जाँच करते हैं।",
            "hinglish": "Aapka PAN tax ke liye aapki identity batata hai. Payment partners isse account owner verify karte hain.",
            "te": "మీ PAN పన్ను ఉద్దేశానికి మీ గుర్తింపును తెలియజేస్తుంది.", "kn": "ನಿಮ್ಮ PAN ತೆರಿಗೆ ಉದ್ದೇಶಕ್ಕೆ ನಿಮ್ಮ ಗುರುತನ್ನು ತೋರಿಸುತ್ತದೆ.",
        },
        "validation_requirements": ["format", "name_match"],
        "freshness": {"expiry_required": False},
    },
    {
        "rule_key": "doc_req_business_pan",
        "document_key": "business_pan",
        "name": {"en": "Business / Firm PAN", "ta": "வணிக PAN", "hi": "व्यवसाय PAN"},
        "applies_to": ["partnership", "llp", "private_limited", "public_limited", "trust", "cooperative"],
        "status": {"partnership": "required", "llp": "required", "private_limited": "required",
                   "public_limited": "required", "trust": "conditional", "cooperative": "conditional"},
        "reason": "The firm or company has its own PAN separate from the owners.",
        "explanation": {
            "en": "Registered entities have their own PAN (firm or company PAN). This is different from your personal PAN.",
            "ta": "பதிவுசெய்யப்பட்ட நிறுவனங்களுக்கு தனி PAN உள்ளது. இது உங்கள் தனிநபர் PAN-லிருந்து வேறு.",
            "hi": "पंजीकृत संस्थाओं का अपना PAN होता है। यह आपके व्यक्तिगत PAN से अलग है।",
            "hinglish": "Registered entity ka apna PAN hota hai. Yeh aapke personal PAN se alag hai.",
            "te": "నమోదిత సంస్థలకు వారి సొంత PAN ఉంటుంది.", "kn": "ನೋಂದಾಯಿತ ಸಂಸ್ಥೆಗಳಿಗೆ ಸ್ವಂತ PAN ಇರುತ್ತದೆ.",
        },
        "validation_requirements": ["format", "entity_consistency"],
        "freshness": {"expiry_required": False},
    },
    {
        "rule_key": "doc_req_aadhaar",
        "document_key": "aadhaar",
        "name": {"en": "Aadhaar (identity / address proof)", "ta": "ஆதார் (அடையாள முகவரி)", "hi": "आधार (पहचान/पता)"},
        "applies_to": ["*"],
        "status": {"*": "conditional"},
        "reason": "Commonly used identity/address proof — only when required by the configured workflow.",
        "explanation": {
            "en": "Aadhaar can be used as identity or address proof if you choose to provide it. Your Aadhaar number is always masked to the last four digits in this app.",
            "ta": "நீங்கள் விரும்பினால் ஆதார் அடையாள அல்லது முகவரிச் சான்றாகப் பயன்படலாம். உங்கள் ஆதார் எண் எப்போதும் கடைசி நான்கு இலக்கங்கள் மட்டுமே காட்டப்படும்.",
            "hi": "आप चाहें तो आधार को पहचान या पते के प्रमाण के रूप में दे सकते हैं। इस ऐप में आपका आधार नंबर हमेशा अंतिम चार अंकों तक मास्क रहता है।",
            "hinglish": "Aap chahein toh Aadhaar identity ya address proof de sakte hain. Is app mein aadhaar number hamesha last four digits tak masked rehta hai.",
            "te": "మీరు కోరుకుంటే ఆధార్‌ను గుర్తింపు/చిరునామా రుజువుగా ఇవ్వవచ్చు. మీ ఆధార్ నంబర్ ఎల్లప్పుడూ చివరి నాలుగు అంకెలకు మాత్రమే మాస్క్ చేయబడుతుంది.",
            "kn": "ನೀವು ಬಯಸಿದರೆ ಆಧಾರ್ ಗುರುತು/ವಿಳಾಸ ಪುರಾವೆಯಾಗಿ ನೀಡಬಹುದು. ಈ ಆ್ಯಪ್‌ನಲ್ಲಿ ಆಧಾರ್ ಸಂಖ್ಯೆ ಯಾವಾಗಲೂ ಕೊನೆಯ ನಾಲ್ಕು ಅಂಕಿಗಳಿಗೆ ಮಾತ್ರ ಮರೆಮಾಡಲ್ಪಡುತ್ತದೆ.",
        },
        "validation_requirements": ["format", "masking"],
        "freshness": {"expiry_required": False},
    },
    {
        "rule_key": "doc_req_address_proof",
        "document_key": "address_proof",
        "name": {"en": "Proof of Business Address", "ta": "வணிக முகவரிச் சான்று", "hi": "व्यवसाय पते का प्रमाण"},
        "applies_to": ["*"],
        "status": {"*": "required"},
        "reason": "The business operating address must be verifiable.",
        "explanation": {
            "en": "Provide one of: electricity bill, rent agreement, shop & establishment certificate, or a recent bank statement showing the address.",
            "ta": "மின் கட்டணம், வாடகை ஒப்பந்தம், கடை & நிறுவனச் சான்றிதழ் அல்லது முகவரி கொண்ட சமீபத்திய வங்கிஅறிக்கை ஆகியவற்றில் ஒன்றை வழங்கவும்.",
            "hi": "बिजली बिल, किराया अनुबंध, शॉप एंड एस्टेब्लिशमेंट प्रमाणपत्र या हाल का बैंक स्टेटमेंट में से कोई एक दें।",
            "hinglish": "Electricity bill, rent agreement, shop & establishment certificate ya recent bank statement mein se ek dein.",
            "te": "విద్యుత్ బిల్లు, అద్దె ఒప్పందం, దుకాణ & సంస్థ ధృవీకరణ పత్రం లేదా ఇటీవలి బ్యాంక్ స్టేట్‌మెంట్‌లో ఒకటి ఇవ్వండి.",
            "kn": "ವಿದ್ಯುತ್ ಬಿಲ್, ಬಾಡಿಗೆ ಒಪ್ಪಂದ, ಅಂಗಡಿ & ಸ್ಥಾಪನೆ ಪ್ರಮಾಣಪತ್ರ ಅಥವಾ ಇತ್ತೀಚಿನ ಬ್ಯಾಂಕ್ ಸ್ಟೇಟ್‌ಮೆಂಟ್‌ನಲ್ಲಿ ಒಂದನ್ನು ನೀಡಿ.",
        },
        "validation_requirements": ["document_type", "readable"],
        "freshness": {"expiry_required": False, "max_age_months": 3, "note": "bills/statements should be recent"},
    },
    {
        "rule_key": "doc_req_bank_proof",
        "document_key": "bank_proof",
        "name": {"en": "Bank Proof (cancelled cheque / passbook / statement)", "ta": "வங்கிச் சான்று", "hi": "बैंक प्रमाण"},
        "applies_to": ["*"],
        "status": {"*": "required"},
        "reason": "Confirms the bank account that will receive settlements.",
        "explanation": {
            "en": "Upload a cancelled cheque, bank passbook first page, or a bank statement so we can read your account details and IFSC.",
            "ta": "ரத்து செய்யப்பட்ட செக், பாஸ்புக் முதல் பக்கம் அல்லது வங்கி அறிக்கையைப் பதிவேற்றவும்.",
            "hi": "रद्द चेक, पासबुक का पहला पृष्ठ या बैंक स्टेटमेंट अपलोड करें।",
            "hinglish": "Cancelled cheque, passbook ka pehla page ya bank statement upload karein.",
            "te": "రద్దు చెక్, పాస్‌బుక్ మొదటి పేజీ లేదా బ్యాంక్ స్టేట్‌మెంట్ అప్‌లోడ్ చేయండి.",
            "kn": "ರದ್ದು ಚೆಕ್, ಪಾಸ್‌ಬುಕ್ ಮೊದಲ ಪುಟ ಅಥವಾ ಬ್ಯಾಂಕ್ ಸ್ಟೇಟ್‌ಮೆಂಟ್ ಅಪ್‌ಲೋಡ್ ಮಾಡಿ.",
        },
        "validation_requirements": ["account_holder_name", "ifsc_format"],
        "freshness": {"expiry_required": False, "max_age_months": 3},
    },
    {
        "rule_key": "doc_req_bank_account_details",
        "document_key": "bank_account_details",
        "name": {"en": "Bank Account Details", "ta": "வங்கிக் கணக்கு விவரங்கள்", "hi": "बैंक खाता विवरण"},
        "applies_to": ["*"],
        "status": {"*": "required"},
        "reason": "Settlement account number and IFSC must be captured accurately.",
        "explanation": {
            "en": "We need your account number and IFSC code exactly as printed on your passbook or cheque.",
            "ta": "உங்கள் கணக்கு எண் மற்றும் IFSC குறியீட்டை பாஸ்புக்/செக்கில் உள்ளபடி தேவை.",
            "hi": "आपका खाता नंबर और IFSC कोड पासबुक/चेक के अनुसार चाहिए।",
            "hinglish": "Account number aur IFSC code jaise passbook/cheque par hai wahi chahiye.",
            "te": "మీ ఖాతా నంబర్ మరియు IFSC కోడ్ పాస్‌బుక్/చెక్‌లో ఉన్నట్లుగా కావాలి.",
            "kn": "ನಿಮ್ಮ ಖಾತೆ ಸಂಖ್ಯೆ ಮತ್ತು IFSC ಕೋಡ್ ಪಾಸ್‌ಬುಕ್/ಚೆಕ್‌ನಲ್ಲಿರುವಂತೆ ಬೇಕು.",
        },
        "validation_requirements": ["account_number", "ifsc_format"],
        "freshness": {"expiry_required": False},
    },
    {
        "rule_key": "doc_req_gst_certificate",
        "document_key": "gst_certificate",
        "name": {"en": "GST Registration Certificate", "ta": "GST பதிவுச் சான்றிதழ்", "hi": "GST पंजीकरण प्रमाणपत्र"},
        "applies_to": ["*"],
        "status": {"*": "pending_confirmation"},
        "reason": "Needed only if the business is GST-registered or the applicable rules require registration.",
        "explanation": {
            "en": "Only upload this if your business has a GSTIN. Whether GST registration applies depends on your state, supply type and turnover — please confirm with an authorized GST professional or official GST guidance.",
            "ta": "உங்கள் வணிகத்திற்கு GSTIN இருந்தால் மட்டுமே இதைப் பதிவேற்றவும். GST பதிவு தேவையா என்பது மாநிலம், விநியோக வகை மற்றும் வருவாயைப் பொறுத்தது — அங்கீகரிக்கப்பட்ட GST நிபுணர் அல்லது அதிகாரப்பூர்வ GST வழிகாட்டுதலைக் கொண்டு உறுதிப்படுத்திக் கொள்ளவும்.",
            "hi": "केवल तब अपलोड करें जब आपके व्यवसाय का GSTIN हो। GST पंजीकरण राज्य, आपूर्ति प्रकार और टर्नओवर पर निर्भर है — कृपया किसी अधिकृत GST पेशेवर या आधिकारिक GST मार्गदर्शन से पुष्टि करें।",
            "hinglish": "Sirf tab upload karein jab aapke business ka GSTIN ho. GST registration state, supply type aur turnover par depend karti hai — authorized GST professional ya official GST guidance se confirm karein.",
            "te": "మీ వ్యాపారానికి GSTIN ఉంటే మాత్రమే దీన్ని అప్‌లోడ్ చేయండి. GST నమోదు రాష్ట్రం, సరఫరా రకం మరియు టర్నోవర్‌పై ఆధారపడి ఉంటుంది — అధీకృత GST నిపుణుడిని లేదా అధికారిక GST మార్గదర్శనంతో నిర్ధారించుకోండి.",
            "kn": "ನಿಮ್ಮ ವ್ಯಾಪಾರಕ್ಕೆ GSTIN ಇದ್ದರೆ ಮಾತ್ರ ಇದನ್ನು ಅಪ್‌ಲೋಡ್ ಮಾಡಿ. GST ನೋಂದಣಿ ರಾಜ್ಯ, ಪೂರೈಕೆ ಪ್ರಕಾರ ಮತ್ತು ಟರ್ನೋವರ್‌ನ ಮೇಲೆ ಅವಲಂಬಿತವಾಗಿದೆ — ದಯವಿಟ್ಟು ಅಧಿಕೃತ GST ವೃತ್ತಿಪರರು ಅಥವಾ ಅಧಿಕೃತ GST ಮಾರ್ಗದರ್ಶನದೊಂದಿಗೆ ದೃಢೀಕರಿಸಿ.",
        },
        "validation_requirements": ["gstin_format"],
        "freshness": {"expiry_required": False},
    },
    {
        "rule_key": "doc_req_partnership_deed",
        "document_key": "partnership_deed",
        "name": {"en": "Partnership Deed", "ta": "கூட்டாண்மை ஒப்பந்தம்", "hi": "पार्टनरशिप डीड"},
        "applies_to": ["partnership"],
        "status": {"partnership": "required", "*": "not_needed"},
        "reason": "Proves the firm's partners, firm name and constitution.",
        "explanation": {
            "en": "The partnership deed shows the firm name and who the partners are. Upload the registered or signed deed.",
            "ta": "கூட்டாண்மை ஒப்பந்தம் நிறுவனப் பெயர் மற்றும் கூட்டாளிகளைக் காட்டுகிறது. பதிவு செய்யப்பட்ட அல்லது கையெழுத்திட்ட ஒப்பந்தத்தைப் பதிவேற்றவும்.",
            "hi": "पार्टनरशिप डीड फर्म का नाम और पार्टनर दिखाती है। पंजीकृत या हस्ताक्षरित डीड अपलोड करें।",
            "hinglish": "Partnership deed firm ka naam aur partners dikhata hai. Registered ya signed deed upload karein.",
            "te": "భాగస్వామ్య ఒప్పందం సంస్థ పేరు మరియు భాగస్వాములను చూపుతుంది.",
            "kn": "ಪಾರ್ಟ್‌ನರ್‌ಶಿಪ್ ಡೀಡ್ ಫರ್ಮ್ ಹೆಸರು ಮತ್ತು ಭಾಗಸ್ವಾಮಿಗಳನ್ನು ತೋರಿಸುತ್ತದೆ.",
        },
        "validation_requirements": ["document_type", "parties_present"],
        "freshness": {"expiry_required": False},
    },
    {
        "rule_key": "doc_req_llp_deed",
        "document_key": "llp_deed",
        "name": {"en": "LLP Agreement / Incorporation Document", "ta": "LLP ஒப்பந்தம்", "hi": "LLP अनुबंध"},
        "applies_to": ["llp"],
        "status": {"llp": "required", "*": "not_needed"},
        "reason": "Proves LLP registration and designated partners.",
        "explanation": {
            "en": "Upload the LLP incorporation certificate or LLP agreement as issued by the registry.",
            "ta": "பதிவாளர் வழங்கிய LLP இணைப்புச் சான்றிதழ் அல்லது LLP ஒப்பந்தத்தைப் பதிவேற்றவும்.",
            "hi": "रजिस्ट्री द्वारा जारी LLP प्रमाणपत्र या LLP अनुबंध अपलोड करें।",
            "hinglish": "Registry ki taraf se issue hua LLP certificate ya LLP agreement upload karein.",
            "te": "రిజిస్ట్రీ జారీ చేసిన LLP ధృవీకరణ పత్రం లేదా ఒప్పందాన్ని అప్‌లోడ్ చేయండి.",
            "kn": "ರಿಜಿಸ್ಟ್ರಿ ನೀಡಿದ LLP ಪ್ರಮಾಣಪತ್ರ ಅಥವಾ ಒಪ್ಪಂದವನ್ನು ಅಪ್‌ಲೋಡ್ ಮಾಡಿ.",
        },
        "validation_requirements": ["document_type"],
        "freshness": {"expiry_required": False},
    },
    {
        "rule_key": "doc_req_incorporation_certificate",
        "document_key": "incorporation_certificate",
        "name": {"en": "Certificate of Incorporation", "ta": "நிறுவனச் சான்றிதழ்", "hi": "निगमन प्रमाणपत्र"},
        "applies_to": ["private_limited", "public_limited"],
        "status": {"private_limited": "required", "public_limited": "required", "*": "not_needed"},
        "reason": "Proves the company legally exists.",
        "explanation": {
            "en": "The Certificate of Incorporation is issued by the company registry when your company is formed.",
            "ta": "நிறுவனம் உருவாக்கப்படும்போது நிறுவனப் பதிவாளர் நிறுவனச் சான்றிதழை வழங்குகிறார்.",
            "hi": "कंपनी बनने पर कंपनी रजिस्ट्री निगमन प्रमाणपत्र देती है।",
            "hinglish": "Company banne par company registry Certificate of Incorporation deti hai.",
            "te": "కంపెనీ ఏర్పడినప్పుడు రిజిస్ట్రీ నిగమన ధృవీకరణ పత్రాన్ని ఇస్తుంది.",
            "kn": "ಕಂಪನಿ ರಚನೆಯಾದಾಗ ರಿಜಿಸ್ಟ್ರಿ ನಿಗಮನ ಪ್ರಮಾಣಪತ್ರ ನೀಡುತ್ತದೆ.",
        },
        "validation_requirements": ["document_type", "entity_consistency"],
        "freshness": {"expiry_required": False},
    },
    {
        "rule_key": "doc_req_director_kyc",
        "document_key": "director_kyc",
        "name": {"en": "Director / Partner KYC (PAN + ID proof)", "ta": "இயக்குநர் KYC", "hi": "निदेशक/पार्टनर KYC"},
        "applies_to": ["private_limited", "public_limited", "llp", "partnership"],
        "status": {"private_limited": "required", "public_limited": "required",
                   "llp": "conditional", "partnership": "conditional"},
        "reason": "Authorised signatories must be identified.",
        "explanation": {
            "en": "Provide PAN (and ID proof where required) for directors or partners who will operate the account.",
            "ta": "கணக்கை இயக்கும் இயக்குநர்கள்/கூட்டாளிகளுக்கு PAN (தேவைப்பட்டால் அடையாளச் சான்று) வழங்கவும்.",
            "hi": "खाता चलाने वाले निदेशकों/पार्टनरों का PAN (और ज़रूरत पर ID प्रमाण) दें।",
            "hinglish": "Account chalane wale directors/partners ka PAN (aur zaroorat par ID proof) dein.",
            "te": "ఖాతా నడిపే డైరెక్టర్ల/భాగస్వాముల PAN (అవసరమైతే ID) ఇవ్వండి.",
            "kn": "ಖಾತೆ ನಡೆಸುವ ನಿರ್ದೇಶಕರ/ಪಾರ್ಟ್‌ನರ್‌ಗಳ PAN (ಅಗತ್ಯವಿದ್ದರೆ ID) ನೀಡಿ.",
        },
        "validation_requirements": ["format"],
        "freshness": {"expiry_required": False},
    },
    {
        "rule_key": "doc_req_shop_establishment",
        "document_key": "shop_establishment_certificate",
        "name": {"en": "Shop & Establishment Certificate", "ta": "கடை & நிறுவனச் சான்றிதழ்", "hi": "शॉप एंड एस्टेब्लिशमेंट प्रमाणपत्र"},
        "applies_to": ["*"],
        "status": {"*": "conditional"},
        "reason": "Common municipal licence used as business address/identity proof.",
        "explanation": {
            "en": "If your shop or office has a municipal Shop & Establishment licence, it can serve as business address proof.",
            "ta": "உங்கள் கடை/அலுவலகத்திற்கு நகராட்சி உரிமம் இருந்தால், அது வணிக முகவரிச் சான்றாகப் பயன்படும்.",
            "hi": "आपकी दुकान/ऑफिस का नगरपालिका लाइसेंस हो तो वह व्यवसाय पते के प्रमाण के रूप में उपयोगी है।",
            "hinglish": "Aapki duncyan/office ka municipal license ho toh woh business address proof ke kaam aata hai.",
            "te": "మీ దుకాణానికి మున్సిపాలిటీ లైసెన్స్ ఉంటే, అది వ్యాపార చిరునామా రుజువుగా ఉపయోగపడుతుంది.",
            "kn": "ನಿಮ್ಮ ಅಂಗಡಿ/ಕಚೇರಿಗೆ ಪೌರ ಪಾಲಿಕೆ ಲೈಸೆನ್ಸ್ ಇದ್ದರೆ, ಅದು ವ್ಯಾಪಾರ ವಿಳಾಸ ಪುರಾವೆಯಾಗಿ ಉಪಯೋಗವಾಗುತ್ತದೆ.",
        },
        "validation_requirements": ["document_type"],
        "freshness": {"expiry_required": True, "note": "licence validity should be checked"},
    },
    {
        "rule_key": "doc_req_udyam",
        "document_key": "udyam_registration",
        "name": {"en": "Udyam / MSME Registration", "ta": "Udyam பதிவு", "hi": "उद्यम पंजीकरण"},
        "applies_to": ["*"],
        "status": {"*": "optional"},
        "reason": "Optional registration that may unlock benefits; not a universal onboarding requirement.",
        "explanation": {
            "en": "Udyam registration is optional. It may help with certain benefits but is not required for every payment onboarding.",
            "ta": "Udyam பதிவு விருப்பமானது. சில நன்மைகளுக்கு உதவலாம், ஆனால் ஒவ்வொரு கட்டண ஆன்‌போர்டிங்கிற்கும் அவசியமில்லை.",
            "hi": "उद्यम पंजीकरण वैकल्पिक है। यह कुछ लाभों में मदद कर सकता है, पर हर पेमेंट ऑनबोर्डिंग के लिए ज़रूरी नहीं।",
            "hinglish": "Udyam registration optional hai. Kuch benefits mein help karta hai, par har payment onboarding ke liye zaroori nahi.",
            "te": "Udyam నమోదు ఐచ్ఛికం. కొన్ని ప్రయోజనాలకు సహాయపడుతుంది, కానీ ప్రతి చెల్లింపు ఆన్‌బోర్డింగ్‌కు తప్పనిసరి కాదు.",
            "kn": "Udyam ನೋಂದಣಿ ಐಚ್ಛಿಕ. ಕೆಲ ಲಾಭಗಳಿಗೆ ಸಹಾಯ ಮಾಡಬಹುದು, ಆದರೆ ಪ್ರತಿ ಪೇಮೆಂಟ್ ಆನ್‌ಬೋರ್ಡಿಂಗ್‌ಗೆ ಅಗತ್ಯವಿಲ್ಲ.",
        },
        "validation_requirements": [],
        "freshness": {"expiry_required": False},
    },
    {
        "rule_key": "doc_req_bank_statement",
        "document_key": "bank_statement",
        "name": {"en": "Recent Bank Statement", "ta": "சமீபத்திய வங்கி அறிக்கை", "hi": "हाल का बैंक स्टेटमेंट"},
        "applies_to": ["*"],
        "status": {"*": "optional"},
        "reason": "Sometimes requested for higher-volume businesses to understand cash flow.",
        "explanation": {
            "en": "A recent bank statement is optional for most small merchants but may be asked for later if transaction volume is high.",
            "ta": "சமீபத்திய வங்கி அறிக்கை பெரும்பாலான சிறு வணிகர்களுக்கு விருப்பமானது; பரிவர்த்தனை அதிகமானால் பின்னர் கேட்கப்படலாம்.",
            "hi": "हाल का बैंक स्टेटमेंट अधिकांश छोटे व्यापारियों के लिए वैकल्पिक है, पर अधिक लेनदेन पर बाद में माँगा जा सकता है।",
            "hinglish": "Recent bank statement zyadatar small merchants ke liye optional hai, par zyada transactions par baad mein maangi ja sakti hai.",
            "te": "ఇటీవలి బ్యాంక్ స్టేట్‌మెంట్ చాలా చిన్న వ్యాపారులకు ఐచ్ఛికం; లావాదేవీలు ఎక్కువైతే తర్వాత అడగవచ్చు.",
            "kn": "ಇತ್ತೀಚಿನ ಬ್ಯಾಂಕ್ ಸ್ಟೇಟ್‌ಮೆಂಟ್ ಬಹುತೇಕ ಸಣ್ಣ ವ್ಯಾಪಾರಿಗಳಿಗೆ ಐಚ್ಛಿಕ; ವಹಿವಾಟು ಹೆಚ್ಚಿದರೆ ನಂತರ ಕೇಳಬಹುದು.",
        },
        "validation_requirements": ["account_holder_name"],
        "freshness": {"expiry_required": False, "max_age_months": 3},
    },
]

# --------------------------------------------------------------------------- #
# GST guidance configuration (indicative only — never a definitive exemption)
# --------------------------------------------------------------------------- #
GST_GUIDANCE_CONFIG: dict = {
    "version": GST_RULE_VERSION,
    "source": "Configurable reference thresholds based on commonly cited GST turnover limits (indicative)",
    "disclaimer": "Please confirm this requirement with an authorized GST professional or official GST guidance.",
    "default_thresholds": {
        "goods": 4_000_000,   # ₹40 lakh (commonly referenced for suppliers of goods)
        "services": 2_000_000,  # ₹20 lakh (commonly referenced for suppliers of services)
    },
    "special_category_thresholds": {
        "goods": 1_000_000,   # ₹10 lakh (commonly referenced for special-category states)
        "services": 1_000_000,
    },
    "special_category_states": sorted({
        "Arunachal Pradesh", "Assam", "Manipur", "Meghalaya", "Mizoram", "Nagaland",
        "Sikkim", "Tripura", "Himachal Pradesh", "Uttarakhand", "Jammu and Kashmir",
    }),
    "exceptions_note": (
        "Thresholds depend on state, nature of supply (goods vs services), composition scheme availability "
        "and other exceptions. A single number never determines whether registration is required."
    ),
}

# --------------------------------------------------------------------------- #
# MCC recommendation mapping (category_key -> candidate)
# --------------------------------------------------------------------------- #
MCC_CATALOG: dict[str, dict] = {
    "5411": {"description": "Grocery Stores & Supermarkets"},
    "5462": {"description": "Bakeries"},
    "5499": {"description": "Candy, Nut & Confectionery Stores"},
    "5812": {"description": "Restaurants & Eating Places"},
    "5814": {"description": "Fast Food Restaurants"},
    "5651": {"description": "Family & Children's Clothing Stores"},
    "5661": {"description": "Shoe Stores"},
    "5944": {"description": "Jewellery Stores"},
    "5977": {"description": "Cosmetics & Beauty Stores"},
    "5251": {"description": "Hardware Stores"},
    "5712": {"description": "Furniture Stores"},
    "5732": {"description": "Electronics Stores"},
    "5942": {"description": "Book Stores"},
    "5943": {"description": "Stationery & Office Supplies"},
    "5912": {"description": "Drug Stores & Pharmacies"},
    "7230": {"description": "Beauty Shops & Barber Shops"},
    "7299": {"description": "Personal Services (misc.)"},
    "7997": {"description": "Membership Clubs & Fitness"},
    "8211": {"description": "Schools & Educational Services"},
    "8220": {"description": "Colleges & Universities"},
    "8299": {"description": "Educational Services (misc.)"},
    "8911": {"description": "Architectural & Engineering Services"},
    "8931": {"description": "Accounting & Auditing Services"},
    "8999": {"description": "Professional Services (misc.)"},
    "8111": {"description": "Legal Services"},
    "7372": {"description": "Computer Programming Services"},
    "7311": {"description": "Advertising Services"},
    "7394": {"description": "Interior Design Services"},
    "7399": {"description": "Business Services (misc.)"},
    "7361": {"description": "Employment Agencies"},
    "7221": {"description": "Photographic Studios"},
    "8011": {"description": "Doctors & Medical Services"},
    "8049": {"description": "Chiropractors & Physiotherapists"},
    "8071": {"description": "Medical Laboratories"},
    "8099": {"description": "Health & Medical Services (misc.)"},
    "4121": {"description": "Taxicabs & Rideshare"},
    "4214": {"description": "Motor Freight & Logistics"},
    "4215": {"description": "Courier Services"},
    "4722": {"description": "Travel Agencies & Tour Operators"},
    "7512": {"description": "Automobile Rental"},
    "7011": {"description": "Lodging – Hotels & Motels"},
    "7211": {"description": "Laundry & Dry Cleaning"},
    "7629": {"description": "Appliance Repair Shops"},
    "7349": {"description": "Cleaning & Maintenance Services"},
    "6531": {"description": "Real Estate Agents"},
    "5231": {"description": "Paint Stores"},
    "5986": {"description": "Plumbing & Heating Supplies"},
    "5984": {"description": "Bottled Water Supplies"},
    "5999": {"description": "Retail Stores (misc.)"},
    "5947": {"description": "Gift & Card Shops"},
    "5945": {"description": "Toy Stores"},
    "5995": {"description": "Pet Shops"},
    "5992": {"description": "Florists"},
    "4814": {"description": "Telecommunication Services"},
    "6211": {"description": "Securities & Investment"},
    "6411": {"description": "Insurance Services"},
    "5933": {"description": "Stationers & Handicraft"},
    "2099": {"description": "Food Manufacturing (misc.)"},
    "2299": {"description": "Textile Manufacturing"},
    "1799": {"description": "Metal Fabrication"},
    "1731": {"description": "Electrical Services"},
    "1521": {"description": "General Building Contractors"},
    "2759": {"description": "Printing Services"},
    "0199": {"description": "Agricultural Services"},
    "5252": {"description": "Fertilizer & Agricultural Supplies"},
    "1531": {"description": "Real Estate Builders"},
    "8241": {"description": "Vocational & Training Schools"},
}

# --------------------------------------------------------------------------- #
# Validation patterns (regex + structural checks)
# --------------------------------------------------------------------------- #
VALIDATION_PATTERNS: dict[str, dict] = {
    "pan_format": {
        "pattern": r"^[A-Z]{5}[0-9]{4}[A-Z]$",
        "description": "PAN: 5 letters, 4 digits, 1 letter (e.g. ABCDE1234F)",
        "version": RULE_VERSION,
    },
    "ifsc_format": {
        "pattern": r"^[A-Z]{4}0[A-Z0-9]{6}$",
        "description": "IFSC: 4 bank letters, '0', 6-character branch code (11 chars total)",
        "version": RULE_VERSION,
    },
    "gstin_format": {
        "pattern": r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1}$",
        "description": "GSTIN: 15 characters — state code, PAN, entity number, Z, checksum",
        "version": RULE_VERSION,
    },
    "aadhaar_format": {
        "pattern": r"^[2-9][0-9]{11}$",
        "description": "Aadhaar: 12 digits, first digit 2-9 (never stored or displayed in full)",
        "version": RULE_VERSION,
    },
    "phone_format": {
        "pattern": r"^[6-9][0-9]{9}$",
        "description": "Indian mobile number: 10 digits starting 6-9",
        "version": RULE_VERSION,
    },
    "email_format": {
        "pattern": r"^[^@\s]+@[^@\s]+\.[^@\s]{2,}$",
        "description": "Basic email structure",
        "version": RULE_VERSION,
    },
}

# --------------------------------------------------------------------------- #
# Name matching thresholds
# --------------------------------------------------------------------------- #
NAME_MATCH_CONFIG: dict = {
    "version": "name-match-1.0.0",
    "match_threshold": 0.92,
    "possible_match_threshold": 0.75,
    "manual_review_threshold": 0.55,
    # below manual_review_threshold → mismatch ONLY when token overlap is also weak
    "token_weight": 0.6,
    "sequence_weight": 0.4,
    "initials_weight": 0.35,
    "common_honorifics": [
        "mr", "mrs", "ms", "shri", "sri", "smt", "dr", "kumar", "kumari", "bai", "begum", "sahib",
    ],
}

# --------------------------------------------------------------------------- #
# Merchant education centre content (simple, non-advisory explanations)
# --------------------------------------------------------------------------- #
EDUCATION_TOPICS: list[dict] = [
    {
        "topic_key": "what_is_pan",
        "title": {"en": "What is PAN?", "ta": "PAN என்றால் என்ன?", "hi": "PAN क्या है?",
                  "hinglish": "PAN kya hota hai?", "te": "PAN అంటే ఏమిటి?", "kn": "PAN ಎಂದರೇನು?"},
        "body": {
            "en": "PAN (Permanent Account Number) is a 10-character ID issued by the Income Tax Department. It is used to track financial transactions. Every person and registered business in India has a PAN. Format: five letters, four digits, one letter.",
            "ta": "PAN (நிலையான கணக்கு எண்) வருமான வரித்துறை வழங்கும் 10 எழுத்து/எண் அடையாளம். நிதிப் பரிவர்த்தனைகளைக் கண்காணிக்ப் பயன்படுகிறது.",
            "hi": "PAN (स्थायी खाता संख्या) आयकर विभाग द्वारा जारी 10 अक्षरों की पहचान है। यह वित्तीय लेनदेन को ट्रैक करने में मदद करता है।",
            "hinglish": "PAN yaani Permanent Account Number Income Tax Department deti hai. Isse financial transactions track hote hain.",
            "te": "PAN (శాశ్వత ఖాతా సంఖ్య) ఆదాయపన్ను శాఖ ఇచ్చే 10 అక్షరాల గుర్తింపు. ఆర్థిక లావాదేవీలను ట్రాక్ చేయడానికి ఉపయోగపడుతుంది.",
            "kn": "PAN (ಶಾಶ್ವತ ಖಾತೆ ಸಂಖ್ಯೆ) ಆದಾಯ ತೆರಿಗೆ ಇಲಾಖೆ ನೀಡುವ 10 ಅಕ್ಷರಗಳ ಗುರುತು. ಹಣಕಾಸು ವಹಿವಾಟುಗಳನ್ನು ಟ್ರ್ಯಾಕ್ ಮಾಡಲು ಸಹಾಯ.",
        },
        "links": [{"label": "Income Tax Department – PAN", "url": "https://www.incometax.gov.in/iec/foportal/help/individual/return-filing-how-to-fil/persistent-account-number-pan"}],
    },
    {
        "topic_key": "what_is_gst",
        "title": {"en": "What is GST?", "ta": "GST என்றால் என்ன?", "hi": "GST क्या है?",
                  "hinglish": "GST samjhiye na?", "te": "GST అంటే ఏమిటి?", "kn": "GST ಎಂದರೇನು?"},
        "body": {
            "en": "GST (Goods and Services Tax) is India's indirect tax on most goods and services. Businesses above certain turnover limits must register. The limits differ by state and by whether you mainly supply goods or services, so always confirm with an authorized GST professional or official GST guidance.",
            "ta": "GST (சரக்கு மற்றும் சேவை வரி) பெரும்பாலான பொருள்/சேவைகளுக்கான இந்தியாவின் மறைமுக வரி. குறிப்பிட்ட வருவாய் எல்லைக்கு மேல் பதிவு தேவை. எல்லை மாநிலம் மற்றும் விநியோக வகையைப் பொறுத்து மாறும் — அங்கீகரிக்கப்பட்ட GST நிபுணரைக் கேளுங்கள்.",
            "hi": "GST (वस्तु एवं सेवा कर) अधिकांश वस्तुओं और सेवाओं पर लगने वाला अप्रत्यक्ष कर है। निश्चित टर्नओवर सीमा से ऊपर पंजीकरण ज़रूरी है। सीमा राज्य और आपूर्ति के प्रकार पर निर्भर है — कृपया अधिकृत GST पेशेवर से पुष्टि करें।",
            "hinglish": "GST matlab Goods and Services Tax. Turnover ki limit se upar register karna padta hai. Limit state aur goods/services par depend karti hai — authorized GST professional se confirm karein.",
            "te": "GST (వస్తువులు మరియు సేవల పన్ను) భారతదేశ పరోక్ష పన్ను. నిర్దిష్ట టర్నోవర్ పరిమితి పైన నమోదు అవసరం. పరిమితి రాష్ట్రం మరియు సరఫరా రకంపై ఆధారపడి ఉంటుంది — అధీకృత GST నిపుణుడిని అడగండి.",
            "kn": "GST ಅಂದರೆ ಸರಕು ಮತ್ತು ಸೇವಾ ತೆರಿಗೆ. ನಿಶ್ಚಿತ ಟರ್ನೋವರ್ ಮಿತಿಯ ಮೇಲೆ ನೋಂದಣಿ ಅಗತ್ಯ. ಮಿತಿ ರಾಜ್ಯ ಮತ್ತು ಪೂರೈಕೆ ಪ್ರಕಾರ ಬದಲಾಗುತ್ತದೆ — ಅಧಿಕೃತ GST ವೃತ್ತಿಪರರನ್ನು ಕೇಳಿ.",
        },
        "links": [{"label": "GST Portal", "url": "https://www.gst.gov.in/"}],
    },
    {
        "topic_key": "what_is_ifsc",
        "title": {"en": "What is IFSC?", "ta": "IFSC என்றால் என்ன?", "hi": "IFSC क्या है?",
                  "hinglish": "IFSC kya hai?", "te": "IFSC అంటే ఏమిటి?", "kn": "IFSC ಎಂದರೇನು?"},
        "body": {
            "en": "IFSC is an 11-character code that identifies your bank branch. Example: SBIN0001234. The first four characters are the bank name, the fifth is always zero, and the last six identify the branch. It is printed on your cheque leaf and passbook.",
            "ta": "IFSC என்பது உங்கள் வங்கிக் கிளையை அடையாளம் காட்டும் 11 எழுத்துக் குறியீடு. செக் மற்றும் பாஸ்புக்கில் அச்சிடப்பட்டிருக்கும்.",
            "hi": "IFSC आपकी बैंक शाखा को पहचानने वाला 11 अक्षरों का कोड है। यह चेक और पासबुक पर छपा होता है।",
            "hinglish": "IFSC 11 characters ka code hai jo bank branch identify karta hai. Cheque aur passbook par printed hota hai.",
            "te": "IFSC మీ బ్యాంక్ శాఖను గుర్తించే 11 అక్షరాల కోడ్. ఇది చెక్ మరియు పాస్‌బుక్‌లో ముద్రించబడి ఉంటుంది.",
            "kn": "IFSC ನಿಮ್ಮ ಬ್ಯಾಂಕ್ ಶಾಖೆಯನ್ನು ಗುರುತಿಸುವ 11 ಅಕ್ಷರಗಳ ಕೋಡ್. ಇದು ಚೆಕ್ ಮತ್ತು ಪಾಸ್‌ಬುಕ್‌ನಲ್ಲಿ ಮುದ್ರಿತವಾಗಿರುತ್ತದೆ.",
        },
        "links": [{"label": "RBI – IFSC", "url": "https://www.rbi.org.in/Scripts/IFSCMICR.aspx"}],
    },
    {
        "topic_key": "cancelled_cheque",
        "title": {"en": "Why a cancelled cheque?", "ta": "ரத்து செக் ஏன்?", "hi": "रद्द चेक क्यों?",
                  "hinglish": "Cancelled cheque kyun?", "te": "రద్దు చెక్ ఎందుకు?", "kn": "ರದ್ದು ಚೆಕ್ ಏಕೆ?"},
        "body": {
            "en": "A cancelled cheque shows your bank name, account number and IFSC without allowing anyone to withdraw money. Write 'CANCELLED' across it and upload a clear photo. It is one common way to verify your settlement account.",
            "ta": "ரத்து செக், யாரும் பணம் எடுக்க முடியாமல் உங்கள் வங்கிப் பெயர், கணக்கு எண், IFSC-ஐக் காட்டுகிறது. 'CANCELLED' என்று எழுதிப் பதிவேற்றவும்.",
            "hi": "रद्द चेक पर बैंक का नाम, खाता नंबर और IFSC दिखता है और कोई पैसा नहीं निकाल सकता। उस पर 'CANCELLED' लिखकर अपलोड करें।",
            "hinglish": "Cancelled cheque par bank ka naam, account number aur IFSC dikhta hai aur koi paisa nahi nikaal sakta. Us par 'CANCELLED' likhkar upload karein.",
            "te": "రద్దు చెక్‌పై బ్యాంక్ పేరు, ఖాతా నంబర్ మరియు IFSC కనిపిస్తాయి, ఎవరూ డబ్బు తీసుకోలేరు. 'CANCELLED' రాసి అప్‌లోడ్ చేయండి.",
            "kn": "ರದ್ದು ಚೆಕ್‌ನಲ್ಲಿ ಬ್ಯಾಂಕ್ ಹೆಸರು, ಖಾತೆ ಸಂಖ್ಯೆ ಮತ್ತು IFSC ಕಾಣುತ್ತದೆ ಮತ್ತು ಯಾರೂ ಹಣ ತೆಗೆಯಲಾಗದು. 'CANCELLED' ಬರೆದು ಅಪ್‌ಲೋಡ್ ಮಾಡಿ.",
        },
        "links": [],
    },
    {
        "topic_key": "why_name_match",
        "title": {"en": "Why must document names match?", "ta": "ஆவணப் பெயர்கள் ஏன் பொருந்த வேண்டும்?", "hi": "दस्तावेज़ों के नाम क्यों मेल खाने चाहिए?",
                  "hinglish": "Documents mein naam match kyun chahiye?", "te": "పత్రాల పేర్లు ఎందుకు సరిపోలాలి?", "kn": "ದಾಖಲೆಗಳ ಹೆಸರುಗಳು ಏಕೆ ಹೊಂದಿಕೊಳ್ಳಬೇಕು?"},
        "body": {
            "en": "Payment partners check that the person on your PAN and the person who owns the bank account are the same. Small differences (initials, spelling) are usually fine — our tool shows a similarity score and asks you to confirm rather than rejecting automatically.",
            "ta": "PAN-ல் உள்ள நபரும் வங்கிக் கணக்கு உரிமையாளரும் ஒருவரே என்பதை சரிபார்க்கிறார்கள். சிறிய வேறுபாடுகள் வழக்கமாக ஏற்கப்படும் — கருவி ஒப்பீட்டுப் புள்ளியைக் காட்டி உங்கள் உறுதிப்பாட்டைக் கேட்கும்.",
            "hi": "पेमेंट पार्टनर जाँचते हैं कि PAN और बैंक खाते का मालिक एक ही व्यक्ति है। छोटे अंतर (प्रारंभिक अक्षर, वर्तनी) आमतौर पर ठीक हैं — टूल समानता स्कोर दिखाकर आपसे पुष्टि माँगता है।",
            "hinglish": "Payment partners check karte hain ki PAN aur bank account ka owner ek hi insaan hai. Chhote differences usually theek hain — tool similarity score dikhakar aapki confirmation leta hai.",
            "te": "చెల్లింపు భాగస్వాములు PAN మరియు బ్యాంక్ ఖాతా యజమాని ఒకే వ్యక్తి అని తనిఖీ చేస్తారు. చిన్న వ్యత్యాసాలు సాధారణంగా ఫర్వాలేదు — సాధనం సారూప్య స్కోర్ చూపి మీ నిర్ధారణ అడుగుతుంది.",
            "kn": "ಪೇಮೆಂಟ್ ಪಾರ್ಟ್‌ನರ್‌ಗಳು PAN ಮತ್ತು ಬ್ಯಾಂಕ್ ಖಾತೆಯ ಮಾಲೀಕ ಒಬ್ಬರೇ ಎಂದು ಪರಿಶೀಲಿಸುತ್ತಾರೆ. ಸಣ್ಣ ವ್ಯತ್ಯಾಸಗಳು ಸಾಮಾನ್ಯವಾಗಿ ಸರಿ. ಸಾಧನ ಸಾಮ್ಯತಾ ಅಂಕ ತೋರಿಸಿ ನಿಮ್ಮ ದೃಢೀಕರಣ ಕೇಳುತ್ತದೆ.",
        },
        "links": [],
    },
    {
        "topic_key": "what_is_mcc",
        "title": {"en": "What is a Merchant Category Code?", "ta": "வணிகர் வகைக் குறியீடு என்றால்?", "hi": "मर्चेंट कैटेगरी कोड क्या है?",
                  "hinglish": "MCC kya hota hai?", "te": "మర్చెంట్ కేటగరీ కోడ్ అంటే ఏమిటి?", "kn": "ಮರ್ಚೆಂಟ್ ವರ್ಗ ಸಂಕೇತ ಎಂದರೇನು?"},
        "body": {
            "en": "A Merchant Category Code (MCC) is a four-digit number that describes what kind of business you run. It is used for reporting and fees. Our tool suggests a likely MCC based on your business type, but it is a recommendation for review — never an official assignment.",
            "ta": "MCC (வணிகர் வகைக் குறியீடு) நீங்கள் நடத்தும் வணிக வகையை விவரிக்கும் 4 இலக்க எண். எங்கள் கருவி பரிந்துரை மட்டுமே — அதிகாரப்பூர்வ ஒதுக்கீடு அல்ல.",
            "hi": "MCC चार अंकों का कोड है जो आपके व्यवसाय के प्रकार को बताता है। हमारा टूल केवल एक सुझाव है — आधिकारिक नियुक्ति नहीं।",
            "hinglish": "MCC aur batata hai ki aapka business kis type ka hai. Hamara tool sirf suggestion hai — official assignment nahi.",
            "te": "MCC మీ వ్యాపార రకాన్ని వివరించే నాలుగు అంకెల కోడ్. మా సాధనం సూచన మాత్రమే — అధికారిక కేటాయింపు కాదు.",
            "kn": "MCC ನಿಮ್ಮ ವ್ಯಾಪಾರದ ಪ್ರಕಾರವನ್ನು ತಿಳಿಸುವ ನಾಲ್ಕು ಅಂಕಿಗಳ ಸಂಕೇತ. ನಮ್ಮ ಸಾಧನ ಕೇವಲ ಸೂಚನೆ — ಅಧಿಕೃತ ನಿಯೋಜನೆ ಅಲ್ಲ.",
        },
        "links": [],
    },
    {
        "topic_key": "what_is_kyc",
        "title": {"en": "What is KYC?", "ta": "KYC என்றால் என்ன?", "hi": "KYC क्या है?",
                  "hinglish": "KYC kya hai?", "te": "KYC అంటే ఏమిటి?", "kn": "KYC ಎಂದರೇನು?"},
        "body": {
            "en": "KYC means 'Know Your Customer'. Before enabling payments, a payment provider must verify who you are, where your business operates and where money settles. That is why PAN, address proof and bank details are requested.",
            "ta": "KYC என்பது 'உங்கள் வாடிக்கையாளரை அறிக'. பணம் செலுத்தல் இயக்குவதற்கு முன் நீங்கள் யார், வணிகம் எங்கு இயங்குகிறது என்பதை சரிபார்க்க வேண்டும்.",
            "hi": "KYC यानी 'अपने ग्राहक को जानें'। पेमेंट सक्षम करने से पहले प्रदाता को आपकी पहचान और व्यवसाय का सत्यापन करना होता है।",
            "hinglish": "KYC matlab 'Know Your Customer'. Payments enable karne se pehle provider aapki identity aur business verify karta hai.",
            "te": "KYC అంటే 'మీ వినియోగదారుని తెలుసుకోండి'. చెల్లింపులు ప్రారంభించే ముందు సేవా ప్రదాత మీ గుర్తింపును ధృవీకరిస్తుంది.",
            "kn": "KYC ಅಂದರೆ 'ನಿಮ್ಮ ಗ್ರಾಹಕರನ್ನು ತಿಳಿಯಿರಿ'. ಪಾವತಿ ಸಕ್ರಿಯಗೊಳಿಸುವ ಮೊದಲು ಪ್ರದಾತ ನಿಮ್ಮ ಗುರುತನ್ನು ಪರಿಶೀಲಿಸುತ್ತಾರೆ.",
        },
        "links": [],
    },
    {
        "topic_key": "onboarding_process",
        "title": {"en": "What happens during payment gateway onboarding?", "ta": "கட்டண வாயில் ஆன்‌போர்டிங்கில் என்ன நடக்கிறது?", "hi": "पेमेंट गेटवे ऑनबोर्डिंग में क्या होता है?",
                  "hinglish": "Payment gateway onboarding mein kya hota hai?", "te": "చెల్లింపు గేట్‌వే ఆన్‌బోర్డింగ్‌లో ఏమి జరుగుతుంది?", "kn": "ಪೇಮೆಂಟ್ ಗೇಟ್‌ವೇ ಆನ್‌ಬೋರ್ಡಿಂಗ್‌ನಲ್ಲಿ ಏನಾಗುತ್ತದೆ?"},
        "body": {
            "en": "You describe your business, documents are checked for format and consistency, names are matched across documents, and your details are reviewed. If anything mismatches, you get clear instructions to fix it. Only after everything checks out does the provider enable payments.",
            "ta": "நீங்கள் வணிகத்தை விவரிப்பீர்கள், ஆவணங்கள் சரிபார்க்கப்படும், பெயர்கள் ஒப்பிடப்படும், பின்னர் விவரங்கள் மதிப்பாய்வு செய்யப்படும். பிழை இருந்தால் தெளிவான அறிவுரை தரப்படும்.",
            "hi": "आप अपना व्यवसाय बताते हैं, दस्तावेज़ों की जाँच होती है, नाम मिलाए जाते हैं, फिर विवरण की समीक्षा होती है। ग़लती होने पर स्पष्ट निर्देश मिलते हैं।",
            "hinglish": "Aap business batate hain, documents check hote hain, naam match hote hain, phir details review hoti hain. Galti par clear instruction milte hain.",
            "te": "మీరు వ్యాపారాన్ని వివరిస్టారు, పత్రాలు తనిఖీ చేయబడతాయి, పేర్లు సరిపోల్చబడతాయి, తర్వాత వివరాలు సమీక్షించబడతాయి. తప్పు ఉంటే స్పష్టమైన సూచనలు ఇవ్వబడతాయి.",
            "kn": "ನೀವು ವ್ಯಾಪಾರವನ್ನು ವಿವರಿಸುತ್ತೀರಿ, ದಾಖಲೆಗಳ ಪರಿಶೀಲನೆಯಾಗುತ್ತದೆ, ಹೆಸರುಗಳು ಹೊಂದಿಕೆಯಾಗುತ್ತವೆ, ನಂತರ ವಿವರಗಳ ಪರಿಶೀಲನೆ ನಡೆಯುತ್ತದೆ. ತಪ್ಪಿದರೆ ಸ್ಪಷ್ಟ ಸೂಚನೆ ಸಿಗುತ್ತದೆ.",
        },
        "links": [],
    },
    {
        "topic_key": "why_bank_statement",
        "title": {"en": "Why is a bank statement needed?", "ta": "வங்கி அறிக்கை ஏன் தேவை?", "hi": "बैंक स्टेटमेंट क्यों चाहिए?",
                  "hinglish": "Bank statement kyun chahiye?", "te": "బ్యాంక్ స్టేట్‌మెంట్ ఎందుకు అవసరం?", "kn": "ಬ್ಯಾಂಕ್ ಸ್ಟೇಟ್‌ಮೆಂಟ್ ಏಕೆ ಬೇಕು?"},
        "body": {
            "en": "A recent statement helps the provider understand your transaction patterns and confirm the account is active. For most small merchants it is optional during onboarding, but may be requested later for higher volumes.",
            "ta": "சமீபத்திய அறிக்கை பரிவர்த்தனை முறைகளைப் புரிந்துகொள்ள உதவுகிறது. பெரும்பாலான சிறு வணிகர்களுக்கு இது விருப்பமானது.",
            "hi": "हाल का स्टेटमेंट लेनदेन के पैटर्न समझने और खाता सक्रिय है या नहीं जाँचने में मदद करता है। अधिकांश छोटे व्यापारियों के लिए यह वैकल्पिक है।",
            "hinglish": "Recent statement transaction pattern samajhne aur account active hai ya nahi check karne mein help karta hai. Zyadatar small merchants ke liye yeh optional hai.",
            "te": "ఇటీవలి స్టేట్‌మెంట్ లావాదేవీ నమూనాలను అర్థం చేసుకోవడానికి సహాయపడుతుంది. చాలా చిన్న వ్యాపారులకు ఇది ఐచ్ఛికం.",
            "kn": "ಇತ್ತೀಚಿನ ಸ್ಟೇಟ್‌ಮೆಂಟ್ ವಹಿವಾಟಿನ ಮಾದರಿಯನ್ನು ಅರ್ಥಮಾಡಿಕೊಳ್ಳಲು ಸಹಾಯ. ಬಹುತೇಕ ಸಣ್ಣ ವ್ಯಾಪಾರಿಗಳಿಗೆ ಇದು ಐಚ್ಛಿಕ.",
        },
        "links": [],
    },
    {
        "topic_key": "test_mode",
        "title": {"en": "What is Test Mode?", "ta": "சோதனைப் பயன்முறை என்றால்?", "hi": "टेस्ट मोड क्या है?", "hinglish": "Test mode kya hai?", "te": "పరీక్ష మోడ్ అంటే ఏమిటి?", "kn": "ಪರೀಕ್ಷಾ ಕ್ರಮ ಎಂದರೇನು?"},
        "body": {
            "en": "This app runs in TEST MODE: submissions are simulated locally and do not create any real merchant account with any payment provider. No real money and no real onboarding moves from this app.",
            "ta": "இந்த ஆப் TEST MODE-ல் இயங்குகிறது: சமர்ப்பிப்புகள் உள்ளூரில் உருவகப்படுத்தப்படுகின்றன; எந்த நிஜ வணிகக் கணக்கும் உருவாக்கப்படாது.",
            "hi": "यह ऐप TEST MODE में चलता है: सबमिशन सिम्युलेट होते हैं और कोई असली मर्चेंट खाता नहीं बनता।",
            "hinglish": "Ye app TEST MODE mein chalta hai: submissions simulate hote hain aur koi real merchant account nahi banta.",
            "te": "ఈ యాప్ TEST MODE‌లో నడుస్తుంది: సమర్పణలు అనుకరించబడతాయి; నిజమైన మర్చెంట్ ఖాతా ఏర్పడదు.",
            "kn": "ಈ ಆ್ಯಪ್ TEST MODE‌ನಲ್ಲಿ ಕೆಲಸ ಮಾಡುತ್ತದೆ: ಸಲ್ಲಿಕೆಗಳು ಅನುಕರಿಸಲ್ಪಡುತ್ತವೆ; ನೈಜ ಮರ್ಚೆಂಟ್ ಖಾತೆ ರಚನೆಯಾಗದು.",
        },
        "links": [],
    },
]
