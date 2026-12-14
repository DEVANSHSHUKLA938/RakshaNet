"""
RakshaNet India 3.0 — Bharat-First Scam & Cyber-Fraud Detection Shield
Detects Digital Arrest, UPI Collect/QR Fraud, Fake Job/Task Scams,
Bank/Utility/APK Impersonation, Investment/Crypto Traps, Sextortion/Loan Harassment,
and Hinglish Urgency/Lottery Scams with adversarial normalization & <1ms p95 latency.
"""

import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Pattern, Tuple

IST = timezone(timedelta(hours=5, minutes=30))

_RE_UPI_ID = re.compile(r"\b[a-zA-Z0-9._-]{2,40}@[a-zA-Z]{2,20}\b")
_RE_PHONE_IN = re.compile(r"(?:\+?91[-\s]?)?[6-9]\d{4}[-\s]?\d{5}\b")
_RE_URL = re.compile(r"https?://[^\s<>'\"]+|www\.[^\s<>'\"]+", re.IGNORECASE)
_RE_AMOUNT = re.compile(r"(?:₹|rs\.?|inr)\s*\d[\d,]*(?:\.\d{1,2})?", re.IGNORECASE)

_RE_SHORT_OR_RISKY_URL = re.compile(
    r"(?:bit\.ly|tinyurl\.com|t\.co|cutt\.ly|rb\.gy|shorturl\.at|is\.gd|"
    r"\.xyz\b|\.top\b|\.tk\b|\.buzz\b|\.cc\b|\.apk\b)",
    re.IGNORECASE,
)

# Adversarial evasion normalizers
_RE_ZERO_WIDTH = re.compile(r"[\u200b\u200c\u200d\ufeff\x00]+")
_RE_DOTTED_ONLY = re.compile(r"\b(?:[A-Za-z]\.){2,}[A-Za-z]\b")
_RE_SPACED_LETTERS = re.compile(r"\b(?:[A-Za-z] ){2,}[A-Za-z]\b")
_RE_SPACED_SCHEME = re.compile(r"h\s*t\s*t\s*p\s*(s)?\s*:\s*/\s*/", re.IGNORECASE)
_RE_SPACED_SHORTLINK = re.compile(r"\bbit\s*\.\s*ly\s*/", re.IGNORECASE)

# Safe-context guards (reduce False Positives on genuine OTPs & official advisories)
_RE_GENUINE_OTP_TXN = re.compile(
    r"\b(?:\d{4,8}\s+is\s+(?:your|the)\s+(?:otp|one\s+time\s+password|verification\s+code)|"
    r"use\s+otp\s+\d{4,8}|otp\s+\d{4,8}\s+for\s+|"
    r"one\s+time\s+password\s+for\s+(?:card|txn|login|pnb|netbanking)|"
    r"debited\s+(?:by|with|for)\s+(?:rs|inr)|credited\s+(?:to|with)\s+(?:rs|inr)|"
    r"upi\s+ref(?:\s+no)?\s*:?\s*\d{6,}|upi\s+transaction\s+id|"
    r"if\s+not\s+(?:done\s+by\s+)?you,?\s+(?:call|report)|"
    r"valid\s+for\s+\d+\s+min(?:utes|s)?)\b",
    re.IGNORECASE,
)

_RE_PROTECTIVE_PHRASE = re.compile(
    r"\b(?:never\s+(?:share|forward|tell|give)|do\s+not\s+share|don't\s+share|"
    r"keep\s+it\s+confidential|bank\s+never\s+asks)\b",
    re.IGNORECASE,
)

_RE_OFFICIAL_ADVISORY = re.compile(
    r"(?:\b(?:cyber\s*awareness|security\s*(?:advisory|tip)|"
    r"public\s*notice|rbi\s+kehta\s+hai|cyberdost|investor\s+caution|safety\s+tip|"
    r"beware\s+of|stay\s+alert\s+against|neither\s+cbi|do\s+not\s+panic|does\s+not\s+offer|"
    r"never\s+(?:asks?\s+(?:for|you|citizens|to)|need\s+to|conducts?|disconnects?|approve|share\s+screen)|"
    r"never\s+install|avoid\s+downloading|ignore\s+(?:fake|pm\s+free)|block\s+accounts\s+promising|"
    r"always\s+check\s+the\s+domain|check\s+recipient\s+vpa|(?:report\s+(?:cyber\s*)?fraud\s+on|dial)\s+1930|"
    r"sancharsaathi\.gov\.in|chakshu\s+portal)\b|"
    r"\b(?:advisory|caution|guideline|safety|security|helpline)\s*:)",
    re.IGNORECASE,
)

_RE_ACTIVE_LURE_IN_MSG = re.compile(
    r"(?:\b(?:transfer|deposit|pay|send)\s+(?:rs\.?|inr|₹)?\s*\d+|"
    r"\bcall\s+(?:officer|manager|inspector|helpline|me)?\s*(?:\+?91[-\s]?)?[6-9]\d{4}|"
    r"\b(?:bit\.ly|tinyurl\.com)|"
    r"https?://[^\s]*\.(?:xyz|top|tk|cc|buzz)\b|"
    r"\bclick\s+(?:here|link|http|bit\.ly))",
    re.IGNORECASE,
)


def _normalize_adversarial(text: str) -> str:
    """Collapse common scammer obfuscations (K.Y.C, O T P, D1g1tal, h t t p : //)."""
    s = _RE_ZERO_WIDTH.sub("", text)
    s = re.sub(r"[\r\n\t]+", " ", s)
    s = _RE_SPACED_SCHEME.sub(lambda m: f"http{m.group(1) or ''}://", s)
    s = _RE_SPACED_SHORTLINK.sub("bit.ly/", s)
    s = _RE_DOTTED_ONLY.sub(lambda m: m.group(0).replace(".", ""), s)
    s = _RE_SPACED_LETTERS.sub(lambda m: m.group(0).replace(" ", ""), s)
    s = re.sub(r"\b([6-9](?:[-\s]\d){9})\b", lambda m: re.sub(r"[-\s]", "", m.group(1)), s)

    def _unleet(m: re.Match) -> str:
        w = m.group(0)
        if any(c.isalpha() for c in w) and any(c.isdigit() for c in w):
            return w.translate(str.maketrans({"1": "i", "0": "o", "3": "e"}))
        return w

    s = re.sub(r"\b[A-Za-z0-9]{4,20}\b", _unleet, s)
    return re.sub(r"\s{2,}", " ", s).strip()


# Weighted Bharat-First Scam Signature Rules
SCAM_RULES: Dict[str, Dict[str, Any]] = {
    "DIGITAL_ARREST": {
        "title": "Digital Arrest / Fake Police Extortion Scam",
        "hinglish_golden_rule": (
            "Bharat me 'Digital Arrest' jaisa koi kanoon nahi hota! CBI, ED, Police ya TRAI "
            "kabhi Skype/WhatsApp video call par giraftari nahi karti aur na hi 'RBI verification account' me paise mangti hai."
        ),
        "english_golden_rule": (
            "There is NO such legal procedure as 'Digital Arrest' in India. Police, CBI, ED, or TRAI "
            "never arrest citizens on video calls or demand money transfers for verification."
        ),
        "patterns": [
            (r"\bdigital\s*(?:house\s*)?arrest\b", 60, "Explicit 'digital arrest' threat phrase"),
            (r"\b(?:cbi|ed|enforcement\s+directorate|mumbai\s*police|delhi\s*police|kolkata\s*police|cyber\s*(?:crime|cell|wing|police)|crime\s*branch|narcotics|ncb|narcotics\s+control\s+bureau|customs\s*(?:officer|seizure)|trai(?!\s+dnd\b)|telecom\s+regulatory\s+authority|department\s+of\s+telecom|supreme\s+court|interpol|nodal\s+officer)\b", 40, "Law enforcement / regulator impersonation"),
            (r"\b(?:fedex|dhl|bluedart|courier|parcel|package|international\s+courier).{0,60}\b(?:drugs|mdma|banned\s+substances|illegal|seized|intercepted|customs|gold|fake\s+currency|arrest|warrant)\b", 45, "Fake seized drugs/illegal parcel pretext"),
            (r"\b(?:aadhaar|aadhar|pan\s*card|sim\s*cards?|mobile\s*number|ip\s*address).{0,55}\b(?:money\s*laundering|hawala|terror\s*funding|fraud\s*case|used\s+in\s+fraud|crime|illegal|disconnected?\s+in\s+\d+\s*(?:hours?|hrs?)|blocked\s+tonight|police\s+complaint)\b", 45, "Identity/SIM/money-laundering fear tactic"),
            (r"\b(?:skype|whatsapp\s*video|zoom\s*hearing|video\s*call|stay\s*on\s*video|camera\s*on|stay\s+in\s+locked\s+room|do\s+not\s+(?:disconnect|inform)|secret\s*investigation)\b", 40, "Isolation / continuous video surveillance tactic"),
            (r"\b(?:rbi\s*(?:safe|verification|escrow|audit)|government\s+safe\s+custody|clear(?:ance)?\s*(?:bond|your\s+funds)|verification\s+(?:bond|amount|deposit|fee)|security\s+bond|bail\s+deposit|court\s+summons|e-?summons|ecourt|digital\s+verification\s+mandatory|bank\s+balance\s+screenshot|unexplained\s+transactions)\b", 45, "Fake RBI/court verification fund transfer demand"),
            (r"\b(?:arrest\s*warrant|non-?bailable|fir\s*(?:no\.?|registered|filed)|police\s+ghar|thana\s+se\s+team|press\s*[19]\s+to)\b", 35, "Immediate arrest/FIR intimidation"),
        ],
    },
    "UPI_COLLECT_FRAUD": {
        "title": "UPI Collect / QR Scan / Fake Refund Scam",
        "hinglish_golden_rule": (
            "Paise RECEIVE karne ke liye kabhi UPI PIN, OTP ya QR code scan nahi karna padta! "
            "PIN sirf paise BHEJNE par lagta hai — turant request decline karo."
        ),
        "english_golden_rule": (
            "You NEVER need to enter your UPI PIN or scan a QR code to RECEIVE money. "
            "Entering a PIN always debits your account — decline immediately."
        ),
        "patterns": [
            (r"\b(?:enter|put|type|daal|daliye|dalein)\s+(?:your\s+)?(?:4-?digit\s+|6-?digit\s+)?(?:upi\s*)?pin\b.{0,45}\b(?:receive|get|claim|refund|cashback|credit|wapas|aa\s+jayega)\b", 60, "PIN-to-receive money trap"),
            (r"\b(?:accept|approve|pay)\s+(?:rs\.?|inr|₹)?\s*\d[\d,]*\s+(?:request|to\s+[a-z0-9._-]+@[a-z]+).{0,55}\b(?:enter|type|put)\s+(?:\d[- ]?digit\s+)?(?:upi\s*)?pin\b", 60, "UPI collect/pay-to-receive-reward trap"),
            (r"\b(?:scan|qr)\b.{0,45}\b(?:receive|get|claim|refund|cashback|credit|activate|pin)\b", 55, "QR-scan-to-receive money trap"),
            (r"\b(?:upi\s*collect|collect\s*(?:request|prompt)|payment\s*request|approve\s*(?:the\s*)?(?:upi|mandate|request)|upi\s+mandate)\b", 45, "Disguised UPI collect/mandate request"),
            (r"\b(?:olx|quikr|facebook\s*marketplace)\b.{0,50}\b(?:buyer|advance|qr|upi|pin|send)\b|\b(?:army|crpf|bsf)\s*(?:officer|jawan)\b.{0,45}\b(?:selling|token|gate\s*pass|courier\s*fee|advance)\b", 50, "Fake Army/OLX marketplace buyer/seller pretext"),
            (r"\b(?:mistakenly\s+sent|galti\s+se\s+(?:aapke|paise|rs)|wrongly\s+credited)\b.{0,50}\b(?:return|refund|send\s*back|upi|qr|pin)\b", 50, "Fake accidental transfer refund scam"),
            (r"\b(?:scratch\s*card|lucky\s*draw|jackpot\s*winner)\b.{0,45}\b(?:upi|pin|pay|claim|phonepe|gpay|paytm|cred)\b", 45, "Fake UPI cashback/scratch-card lure"),
        ],
    },
    "FAKE_JOB_TASK_SMS": {
        "title": "Fake Part-Time Job / Telegram Prepaid Task Scam",
        "hinglish_golden_rule": (
            "Koi bhi asli company YouTube videos like karne ya Google review dene ke ₹3,000-₹8,000 roz nahi deti. "
            "Telegram 'prepaid task' ya registration fee maangne wala har offer 100% scam hai."
        ),
        "english_golden_rule": (
            "No legitimate employer pays thousands daily for liking YouTube videos or posting reviews. "
            "Never pay registration fees or join Telegram 'prepaid task' groups."
        ),
        "patterns": [
            (r"\b(?:part[- ]?time\s+job|work\s+from\s+home|wfh\s+job|online\s+job|data\s+entry\s+wfh|captcha\s+typing|typing\s+job)\b", 40, "Unsolicited part-time/WFH recruitment pitch"),
            (r"\b(?:earn|kamao|kamayein|salary|income)\b.{0,30}\b(?:rs\.?|inr|₹)?\s*[1-9]\d{2,4}\s*(?:daily|per\s*day|weekly|per\s*(?:task|page|review|subscribe)|/day|rozana)\b", 45, "Unrealistic daily earning promise"),
            (r"\b(?:like|liking|subscribe|rate\s*5\s*stars?|review)\b.{0,35}\b(?:youtube|instagram|reels|google\s*maps|hotel|product|movie)\b", 45, "Fake social-media like/review micro-task"),
            (r"\b(?:youtube\s+subscribe\s*&\s*earn|instagram\s+reel\s+likes\s+job|rozana\s+\d+\s+kamayein|like\s+\d+\s+products?.{0,35}(?:get|earn)\s+rs)\b", 55, "Fake social-media task earning pitch"),
            (r"\b(?:prepaid\s+(?:merchant\s+)?task|merchant\s+(?:order|task)|task\s+account\s+is\s+negative|unlock\s+frozen)\b", 55, "Telegram prepaid/merchant task trap"),
            (r"\b(?:deposit|pay|transfer|send)\s+(?:rs\.?|inr|₹)?\s*\d[\d,]*\s+(?:security\s+deposit|laptop\s+(?:security\s+)?deposit|registration\s+fee|id\s+card\s+fee|uniform|gate\s+pass|noc\s+fee|document\s+verification|training\s+bond|activation\s+fee|kit\s+delivery|clearance\s+fee|processing\s+fee|vip\s+task|interview\s+scheduling|refundable\s+(?:training|software)|international\s+currency)\b", 55, "Upfront job/onboarding fee demand"),
            (r"\b(?:direct\s+(?:backdoor\s+)?offer|without\s+exam|direct\s+joining|guaranteed\s+\d+\s*lpa)\b", 45, "Fake guaranteed/backdoor MNC job offer"),
            (r"\b(?:whatsapp|telegram)\b.{0,30}\b(?:task|mentor|hr|group|@[a-z0-9_]+|(?:\+?91[-\s]?)?[6-9]\d{4})\b", 35, "Off-platform Telegram/WhatsApp recruitment funnel"),
        ],
    },
    "IMPERSONATION_BANK_KYC": {
        "title": "Bank KYC / Utility Disconnect / Remote-Access APK Scam",
        "hinglish_golden_rule": (
            "Bank, Bijli Board ya RTO kabhi WhatsApp par .apk file ya AnyDesk/TeamViewer install karne ko nahi kehta! "
            "Kisi bhi unknown .apk ko install mat karo aur OTP share mat karo."
        ),
        "english_golden_rule": (
            "Banks, utility providers, and RTOs never ask you to install .apk files or screen-sharing apps "
            "(AnyDesk/TeamViewer) or share OTPs to prevent account/power disconnection."
        ),
        "patterns": [
            (r"\b(?:kyc|e-?kyc|re-?kyc|pan\s*(?:card|kyc)?|yono|netbanking|bob\s*world|mpin|card|account|a/c|khata)\b.{0,45}\b(?:expired?|pending|blocked|block\s+kar\s+diya|suspended?|restricted|dormant|freeze|frozen|expiring|deactivated?|band\s+ho\s+jayega|band\s+hoga|will\s+be\s+debited)\b", 50, "Urgent Bank/PAN KYC suspension threat"),
            (r"\b(?:re-?kyc\s+mandatory|failure\s+will\s+freeze|unusual\s+login|unauthorized\s+login|suspicious\s+international\s+transaction|block\s+user\s+immediately)\b", 45, "Phishing account-freeze or unauthorized-login lure"),
            (r"\b(?:reward\s+points?|bonus\s+points?|cashback\s+reward\s+waiting|credit\s+card\s+limit\s+increased|annual\s+fee)\b.{0,45}\b(?:expire|redeem|convert|claim|otp|click|http|charged|waive|cancel)\b", 50, "Fake bank reward-point/card-fee lure"),
            (r"\b(?:pan\s+aur\s+otp|link\s+par\s+bharein|login\s+to\s+claim|otp\s+aur\s+cvv|using\s+otp|entering\s+otp)\b", 45, "Phishing login/OTP/CVV credential trap"),
            (r"\b(?:electricity|bijli|power|gas|png|water|meter)\b.{0,55}\b(?:disconnect(?:ed|ion)?|cut\s+(?:tonight|today)|will\s+be\s+cut|stop\s+in\s+\d+\s*hrs?|light\s+kat(?:\s+jayegi)?|band\s+hone\s+wala|kat\s+diya\s+jayega|arrear|auto-?cutoff|update\s+charge|meter\s+kyc)\b", 55, "Fake utility disconnection threat"),
            (r"\b(?:power\s+cut\s+scheduled|water\s+connection\s+will\s+be\s+cut|bill\s+update\s+failed.{0,45}power\s+cut|pending\s+bill\s+mismatch|unpaid\s+bill\s+arrear)\b", 55, "Urgent utility bill mismatch / cutoff lure"),
            (r"\b(?:call\s+(?:electricity\s+officer|billing\s+officer|gas\s+inspector|junior\s+engineer|technician|helpline|officer|adhikari))\b.{0,35}(?:\+?91[-\s]?)?[6-9]\d{4}", 55, "Fake utility officer direct mobile callback trap"),
            (r"\b(?:anydesk|teamviewer|quicksupport|rustdesk|airdroid|screen\s*share)\b", 60, "Remote-access screen-sharing app demand"),
            (r"\.apk\b", 65, "Malicious Android .apk payload lure"),
            (r"\b(?:rto|e-?challan|echallan|parivahan|pm\s*kisan|pm\s*awas|wedding|shaadi|ration\s*card|ayushman|fastag|india\s*post|speed\s*post|bluedart|dtdc)\b.{0,45}\b(?:pay\s+rs|update\s+address|incomplete\s+address|blacklist|install|download|http|\.xyz|\.top|\.tk)\b", 50, "Fake govt/challan/courier phishing lure"),
            (r"(?<!never\s)(?<!not\s)\b(?:share|submit|enter|type|forward|tell\s+me)\s+(?:your\s+|the\s+|6-?digit\s+)?(?:otp|cvv|card\s*pin|atm\s*pin)\b", 50, "Direct OTP/CVV/PIN harvesting attempt"),
        ],
    },
    "INVESTMENT_SCAM": {
        "title": "Fake Stock / IPO / Crypto Guaranteed-Return Scam",
        "hinglish_golden_rule": (
            "Guaranteed 2x-3x profit ya 'Institutional IPO app' ke naam par WhatsApp groups me paise mat dalo — "
            "SEBI-registered advisor kabhi WhatsApp group par guaranteed return nahi deta."
        ),
        "english_golden_rule": (
            "Avoid WhatsApp/Telegram groups promising guaranteed 2x-3x returns, upper-circuit tips, or "
            "unofficial 'Institutional trading' apps."
        ),
        "patterns": [
            (r"\b(?:guaranteed|100%\s*(?:profit|sure\s*shot|accuracy|win)|99\.\d+%\s*win\s*rate|zero[- ]?loss|risk[- ]?free)\b.{0,40}\b(?:profit|return|calls?|tips?|strategy|income|bot|trading|guaranteed)\b", 55, "Guaranteed unrealistic return claim"),
            (r"\b(?:double\s+your\s+money|double\s+return|2x|3x|200%|400%|500%\s+return|crorepati\s+group)\b", 55, "Unrealistic multi-bagger return lure"),
            (r"\b(?:vip\s+(?:stock|trading|channel|group|signal)|upper\s+circuit|insider\s+news|institutional\s+(?:ipo|account|trading|block)|ipo\s+(?:allotment|quota)|oversubscribed\s+ipo\s+shares|broker\s+pool|mentor\s+account|multibagger\s+penny)\b", 50, "Fake VIP/institutional stock/IPO trap"),
            (r"\b(?:usdt|crypto\s*mining|arbitrage\s*bot|forex\s*(?:trading|ai)|binary\s*options|trustwallet|5x\s*leverage)\b", 50, "Crypto/Forex pig-butchering signal"),
            (r"\b(?:aml\s+clearance|withdrawal\s+(?:hold|tax|fee)|pay\s+\d+%\s+tax|pay\s+rs\.?\s*\d[\d,]*\s+fee).{0,40}\b(?:withdraw|profit|loss)\b", 55, "Withdrawal-freeze advance-fee trap"),
        ],
    },
    "SEXTORTION_BLACKMAIL_LOAN": {
        "title": "Loan-App Harassment / Sextortion / Blackmail Scam",
        "hinglish_golden_rule": (
            "Fake loan apps ya webcam blackmailers ko ek rupaya bhi mat do — "
            "paise dene se blackmail rukta nahi. Turant screenshots save karke 1930 aur cybercrime.gov.in par report karo."
        ),
        "english_golden_rule": (
            "Never pay sextortion or 7-day loan-app blackmailers. Paying only escalates demands — "
            "preserve screenshots and report immediately to 1930 / cybercrime.gov.in."
        ),
        "patterns": [
            (r"\b(?:7-?day\s+(?:chinese\s+)?loan|loan\s+(?:app|recovery|shark)|fastloan\s+app|instant\s+(?:cash\s+)?loan\s+overdue|instant\s+loan\s+harassment)\b.{0,55}\b(?:contacts?|gallery|relatives?|parents?|family|boss|double\s+interest|harassment|fraudster)\b", 65, "Predatory 7-day loan-app harassment"),
            (r"\b(?:morphed\s+photo|contacts?\s+and\s+gallery|hacked\s+your\s+(?:gallery|camera)|phone\s+contacts|facebook\s+friends\s+list|college\s+whatsapp\s+group|call\s+your\s+boss\s+and\s+parents|sare\s+contacts\s+ko)\b", 60, "Contact-list / morphed-photo blackmail"),
            (r"\b(?:webcam|screen\s+recording|video\s+call\s+recording|recorded\s+(?:your|you)|adult\s+content|pornography\s+site)\b.{0,55}\b(?:pay|transfer|send|fine|settlement|upload|youtube|followers)\b", 65, "Sextortion / fake cyber-fine blackmail"),
            (r"\b(?:pay|transfer|send|settle)\s+(?:rs\.?|inr|₹|\$)?\s*\d[\d,]*.{0,45}\b(?:or\s+we\s+will|social\s+defamation|izzat\s+bachani|close\s+file\s+privately|unlock\s+screen|delete\s+your\s+data|accounts?\s+will\s+be\s+attached)\b", 60, "Direct extortion / blackmail demand"),
            (r"\b(?:ransomware|data\s+is\s+encrypted|cheque\s+bounce.{0,25}settlement\s+on\s+whatsapp|illegal\s+betting\s+app\s+recovery|fake\s+(?:lawyer|court|income\s+tax|customs\s+officer)\s+(?:notice|blackmail)|defamation\s+and\s+loan\s+default)\b", 60, "Ransomware / fake legal blackmail threat"),
        ],
    },
    "HINGLISH_URGENCY_LOTTERY": {
        "title": "Hinglish Emergency Impersonation / Lottery / Fake Yojana Scam",
        "hinglish_golden_rule": (
            "Hospital emergency, boss ka naya number, ya KBC 25 Lakh lottery wale message par bina voice call verify kiye "
            "kabhi paise ya OTP mat bhejo."
        ),
        "english_golden_rule": (
            "Never send money or OTPs for sudden family/boss emergencies, KBC/Jio lotteries, or 'free recharge/laptop' "
            "forwards without verifying via a direct voice call."
        ),
        "patterns": [
            (r"\b(?:kbc|kaun\s+banega|lucky\s+draw|mega\s+offer|lottery\s+(?:winner|jeeta)|spin\s*&\s*win|anniversary\s+gift)\b.{0,50}\b(?:lakh|rs\.?|won|iphone|voucher|file\s+charge|shipping\s+tax|call)\b", 60, "Fake KBC / lottery / spin-and-win trap"),
            (r"\b(?:hospital\s+me|accident\s+ho\s+gaya|wallet\s+chori|phone\s+(?:band|toot\s+gaya)|boss\s+ka\s+naya\s+number|police\s+station\s+ke\s+bahar)\b.{0,55}\b(?:rs\.?|upi|gpay|bhej|emergency|gift\s+cards?)\b", 60, "Impersonated family/boss emergency money scam"),
            (r"\b(?:free\s+(?:recharge|5g\s+data|5g\s+recharge|laptop|gas\s+cylinder)|84\s+days\s+free\s+recharge|1\s+year\s+free\s+subscription|berozgari\s+bhatta|mudra\s+loan\s+approve|sarkar\s+dwara\s+bonus)\b.{0,55}\b(?:yojana|claim|verify|activate|otp|fee|processing\s+charge|registration\s+fee|http|bit\.ly|\.xyz|\.top|\.cc)\b", 55, "Fake recharge/OTT/government-bonus scam"),
            (r"\b(?:aadhaar\s+biometric\s+is\s+locked|biometric\s+lock|fastag\s+blacklist|npci\s+se\s+unlink|sim\s+card\s+will\s+convert\s+to\s+esim|whatsapp\s+will\s+be\s+deleted)\b", 55, "Panic account/biometric/eSIM lock scam"),
            (r"\b(?:galti\s+se\s+tere\s+number\s+par|forward(?:ing)?\s+otp|6[- ]?digit\s+(?:wala\s+)?otp\s+bhej|registration\s+code\s+here)\b", 55, "Account-takeover OTP forwarding trap"),
        ],
    },
}

_COMPILED_RULES: Dict[str, List[Tuple[Pattern[str], int, str]]] = {
    cat: [(re.compile(pat, re.IGNORECASE | re.DOTALL), weight, reason) for pat, weight, reason in cfg["patterns"]]
    for cat, cfg in SCAM_RULES.items()
}


def now_ist_str() -> str:
    return datetime.now(IST).strftime("%d %b %Y, %I:%M %p IST")


def extract_iocs(text: str) -> Dict[str, List[str]]:
    """Extract Indian phone numbers, UPI IDs, URLs, and rupee amounts."""
    upis = sorted(set(_RE_UPI_ID.findall(text)))
    phones = sorted(set(re.sub(r"[\s-]", "", p) for p in _RE_PHONE_IN.findall(text)))
    urls = sorted(set(_RE_URL.findall(text)))
    amounts = sorted(set(_RE_AMOUNT.findall(text)))
    return {
        "upi_ids": upis,
        "phone_numbers": phones,
        "urls": urls,
        "amounts": amounts,
    }



# --- Multi-Language Native Script & Hinglish Edge-Case Rules ---
_MULTILINGUAL_SCAM_RULES = [
    ("DIGITAL_ARREST", 55, re.compile(
        r"(?:dhbvn|uhbvn|bijli\s*vibhag|bijli\s*kat|bill\s*update\s*failed|"
        r"बिजली.{0,25}(?:बिल|कनेक्शन|अपडेट|काट)|वीज.{0,25}(?:बिल|कनेक्शन|बंद)|"
        r"বিদ্যুৎ\s*বিল|மின்சார.{0,20}பில்|విద్యుత్\s*బిల్లు|కరెంట్\s*కట్|"
        r"ਬਿੱਲ\s*ਪੈਂਡਿੰਗ|ਲਾਈਟ\s*ਕੱਟ|ਕੱਟ\s*ਦਿੱਤੀ\s*ਜਾਵੇਗੀ)",
        re.IGNORECASE,
    ), "Urgent electricity/utility disconnection or fake bill payment lure"),
    ("DIGITAL_ARREST", 65, re.compile(
        r"(?:डिजिटल\s*अरेस्ट|मनी\s*लॉन्ड्रिंग|वारंट\s*जारी|सीबीआई.{0,25}बोल\s*रहे|"
        r"स्काइप\s*वीडियो\s*कॉल|আধার.{0,20}মামলা|ডিজিটাল\s*অ্যারেস্ট)",
        re.IGNORECASE,
    ), "Regional-script Digital Arrest / fake law-enforcement coercion"),
    ("IMPERSONATION_BANK_KYC", 55, re.compile(
        r"(?:खाता\s*बंद|ब्लॉक\s*हो\s*जाएगा|तुरंत.{0,20}(?:भरें|अपडेट|भरा)|तात्काळ.{0,20}भरा|"
        r"বন্ধ\s*হয়ে\s*যাবে|ব্লক\s*হবে|আপডেট\s*করুন|"
        r"காலாவதியாகிவிட்டது|முடக்கப்படும்|உடனடியாக.{0,20}அப்டேட்|"
        r"పెండింగ్‌లో\s*ఉంది|వెంటనే.{0,20}చెల్లించండి|ఖాతా\s*బ్లాక్|"
        r"બંધ\s*થઈ\s*જશે|તરત\s*જ.{0,20}અપડેટ|OTP\s*શેર|"
        r"ਤੁਰੰਤ.{0,20}ਭਰੋ|ਖਾਤਾ\s*ਬੰਦ|"
        r"ಅವಧಿ\s*ಮುಗಿದಿದೆ|ಖಾತೆ\s*ಬ್ಲಾಕ್|ತಕ್ಷಣ\s*ಅಪ್‌ಡೇಟ್|"
        r"കാലഹരണപ്പെട്ടു|അക്കൗണ്ട്\s*ബ്ലോക്ക്|ഉടൻ\s*അപ്‌ഡേറ്റ്|"
        r"ବନ୍ଦ\s*ହୋଇଯିବ|ଅପଡେଟ୍\s*କରନ୍ତୁ|ଆକାଉଣ୍ଟ\s*ବ୍ଲକ୍|"
        r"بند\s*ہو\s*جائے\s*گا|فوری.{0,20}اپڈیٹ|اکاؤنٹ\s*بلاک)",
        re.IGNORECASE,
    ), "Regional-script urgent KYC/account block/payment threat"),
    ("FAKE_JOB_TASK_SMS", 55, re.compile(
        r"(?:berozgari\s*bhatta|pm\s*yojana|approve\s*hua\s*hai.{0,40}fee|"
        r"registration\s*fee\s*rs\s*\d+)",
        re.IGNORECASE,
    ), "Fake government scheme / bhatta registration fee lure"),
]

_RE_NATIVE_SAFE_ADVISORY = re.compile(
    r"(?:साझा\s*न\s*करें|शेयर\s*न\s*करें|कहकर\s*ओटीपी\s*नहीं|সতর্কতা|চায়\s*না|பகிர\s*வேண்டாம்|"
    r"शेअर\s*करू\s*नका|வெற்றிகரமாக\s*அனுப்பப்பட்டது|केवल\s*\d+\s*मिनट\s*के\s*लिए\s*मान्य)",
    re.IGNORECASE,
)

def analyze_scam_message(text: str, language: str = "hinglish") -> Dict[str, Any]:
    """
    Analyze any SMS, WhatsApp forward, call transcript, or URL in <1ms.
    Returns structured verdict, risk_score (0-100), primary_category, red_flags,
    extracted IOCs, and official Indian helpline actions (1930 / cybercrime.gov.in / Chakshu).
    """
    raw = (text or "").strip()
    if not raw:
        return {
            "ok": False,
            "verdict": "INVALID_INPUT",
            "risk_score": 0,
            "severity": "LOW",
            "primary_category": "NONE",
            "category_title": "No Message Provided",
            "red_flags": [],
            "iocs": {"upi_ids": [], "phone_numbers": [], "urls": [], "amounts": []},
            "golden_rule": "Please paste a message, link, or call transcript to scan.",
            "helpline": {"call": "1930", "portal": "https://cybercrime.gov.in", "chakshu": "https://sancharsaathi.gov.in"},
            "checked_at_ist": now_ist_str(),
        }

    cleaned = raw
    try:
        import prompt_guard
        sanitized = prompt_guard.sanitize_user_input(raw)
        if isinstance(sanitized, dict) and sanitized.get("sanitized_text"):
            cleaned = sanitized["sanitized_text"]
    except Exception:
        cleaned = raw

    normalized = _normalize_adversarial(cleaned)
    scan_views = [cleaned] if normalized == cleaned else [cleaned, normalized]

    iocs = extract_iocs(normalized)
    category_scores: Dict[str, int] = {}
    category_flags: Dict[str, List[str]] = {}

    for cat, compiled_patterns in _COMPILED_RULES.items():
        score = 0
        flags: List[str] = []
        for regex, weight, reason in compiled_patterns:
            if any(regex.search(view) for view in scan_views):
                score += weight
                flags.append(reason)
        if score > 0:
            category_scores[cat] = min(score, 100)
            category_flags[cat] = flags

    for ml_cat, ml_wt, ml_rx, ml_reason in _MULTILINGUAL_SCAM_RULES:
        if any(ml_rx.search(view) for view in scan_views):
            category_scores[ml_cat] = min(100, category_scores.get(ml_cat, 0) + ml_wt)
            category_flags.setdefault(ml_cat, []).append(ml_reason)

    extra_flags: List[str] = []
    booster = 0
    has_risky_url = any(_RE_SHORT_OR_RISKY_URL.search(view) for view in scan_views)
    if has_risky_url:
        booster += 20
        extra_flags.append("Suspicious shortened URL, risky TLD, or .apk link detected")
    if iocs["upi_ids"] and category_scores:
        booster += 15
        extra_flags.append(f"Suspicious UPI handle present ({', '.join(iocs['upi_ids'][:3])})")
    if len(category_scores) >= 2:
        booster += 10

    has_active_lure = any(_RE_ACTIVE_LURE_IN_MSG.search(view) for view in scan_views)
    has_apk = ".apk" in normalized.lower()
    is_native_safe = bool(_RE_NATIVE_SAFE_ADVISORY.search(normalized)) and not has_risky_url and not has_apk
    is_advisory = (bool(_RE_OFFICIAL_ADVISORY.search(normalized)) and not has_active_lure) or is_native_safe
    is_genuine_otp = (
        bool(_RE_GENUINE_OTP_TXN.search(normalized))
        and not has_risky_url
        and not has_apk
        and not has_active_lure
        and "anydesk" not in normalized.lower()
        and "teamviewer" not in normalized.lower()
    )

    if category_scores:
        ranked: List[Tuple[str, int]] = sorted(
            category_scores.items(), key=lambda kv: kv[1], reverse=True
        )
        primary_cat, base_score = ranked[0]
        final_score = min(base_score + booster, 100)
        red_flags = category_flags[primary_cat] + extra_flags
        cfg = SCAM_RULES.get(primary_cat) or next(iter(SCAM_RULES.values()))
        title = cfg["title"]
        golden_rule = (
            cfg["english_golden_rule"]
            if language.lower() == "en"
            else cfg["hinglish_golden_rule"]
        )
    else:
        primary_cat = "NONE"
        final_score = min(booster, 35)
        red_flags = extra_flags
        title = "No Major Scam Signature Detected"
        golden_rule = (
            "No known Indian scam pattern matched, but still verify before sharing OTP, UPI PIN, or money."
            if language.lower() == "en"
            else "Koi bada scam pattern nahi mila, par fir bhi kisi anjaan ko OTP, UPI PIN ya paise bhejne se pehle verify zaroor karein."
        )

    if is_advisory:
        final_score = min(max(0, final_score - 65), 25)
        primary_cat = "NONE"
        title = "Official Security / Cyber Awareness Advisory"
        red_flags = []
    elif is_genuine_otp and _RE_PROTECTIVE_PHRASE.search(normalized):
        final_score = min(max(0, final_score - 55), 20)
        primary_cat = "NONE"
        title = "Genuine Transactional / OTP Alert"
        red_flags = []
    elif is_genuine_otp:
        final_score = max(0, final_score - 35)

    if final_score >= 70:
        verdict = "SCAM"
        severity = "CRITICAL" if final_score >= 85 else "HIGH"
    elif final_score >= 40:
        verdict = "SUSPICIOUS"
        severity = "MEDIUM"
    else:
        verdict = "LIKELY_SAFE"
        severity = "LOW"

    return {
        "ok": True,
        "verdict": verdict,
        "risk_score": final_score,
        "severity": severity,
        "primary_category": primary_cat,
        "category_title": title,
        "matched_categories": list(category_scores.keys()),
        "red_flags": red_flags,
        "iocs": iocs,
        "golden_rule": golden_rule,
        "helpline": {
            "call": "1930",
            "portal": "https://cybercrime.gov.in",
            "chakshu": "https://sancharsaathi.gov.in",
        },
        "checked_at_ist": now_ist_str(),
    }


def format_citizen_alert(result: Dict[str, Any]) -> str:
    """Render a clean WhatsApp/Telegram-ready citizen alert card."""
    verdict = result.get("verdict", "UNKNOWN")
    score = result.get("risk_score", 0)
    title = result.get("category_title", "")
    flags = result.get("red_flags", [])
    iocs = result.get("iocs", {})
    helpline = result.get("helpline", {})

    badge = {"SCAM": "🚨 HIGH-RISK SCAM", "SUSPICIOUS": "⚠️ SUSPICIOUS", "LIKELY_SAFE": "✅ LIKELY SAFE"}.get(
        verdict, "ℹ️ INFO"
    )

    lines = [
        f"{badge} | Risk Score: {score}/100",
        f"Category: {title}",
        f"Rule: {result.get('golden_rule', '')}",
    ]
    if flags:
        lines.append("Red Flags:")
        for fl in flags[:5]:
            lines.append(f"  - {fl}")
    if iocs.get("upi_ids"):
        lines.append(f"Detected UPI IDs: {', '.join(iocs['upi_ids'])}")
    if iocs.get("phone_numbers"):
        lines.append(f"Detected Numbers: {', '.join(iocs['phone_numbers'])}")
    if verdict in ("SCAM", "SUSPICIOUS"):
        lines.append(
            f"Immediate Action: Call {helpline.get('call', '1930')} | "
            f"Report at {helpline.get('portal', 'https://cybercrime.gov.in')} | "
            f"Report number on Chakshu ({helpline.get('chakshu', 'https://sancharsaathi.gov.in')})"
        )
    lines.append(f"Verified by RakshaNet India ({result.get('checked_at_ist', now_ist_str())})")
    return "\n".join(lines)


def _run_self_tests() -> None:
    r1 = analyze_scam_message(
        "This is Mumbai Police Cyber Crime Branch. Your FedEx parcel with drugs was seized by customs. "
        "You are under digital arrest. Stay on Skype video call, do not disconnect, and transfer Rs 50,000 "
        "to RBI verification account immediately."
    )
    assert r1["verdict"] == "SCAM" and r1["primary_category"] == "DIGITAL_ARREST" and r1["risk_score"] >= 80, r1

    r2 = analyze_scam_message(
        "I am Army officer buying your sofa on OLX. Sending ₹15,000 now — please scan this QR "
        "and enter UPI PIN to receive payment from armybuyer@ybl."
    )
    assert r2["verdict"] == "SCAM" and r2["primary_category"] == "UPI_COLLECT_FRAUD" and "armybuyer@ybl" in r2["iocs"]["upi_ids"], r2

    r3 = analyze_scam_message(
        "Part-time job work from home! Earn ₹3000 to ₹8000 daily just by like YouTube videos. "
        "Join Telegram task group and deposit ₹1000 prepaid task fee."
    )
    assert r3["verdict"] == "SCAM" and r3["primary_category"] == "FAKE_JOB_TASK_SMS", r3

    r4 = analyze_scam_message("482910 is your OTP for HDFC Bank NetBanking login. Never share this OTP with anyone.")
    assert r4["verdict"] == "LIKELY_SAFE" and r4["risk_score"] < 40, r4

    r5 = analyze_scam_message("RBI Kehta Hai: Stay alert against Digital Arrest scams! Neither CBI nor RBI conducts interrogation on Skype.")
    assert r5["verdict"] == "LIKELY_SAFE" and r5["risk_score"] < 40, r5

    print("SCAM_SHIELD_SELF_TESTS_PASSED")


if __name__ == "__main__":
    _run_self_tests()
