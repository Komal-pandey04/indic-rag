"""Static language resources: romanized-Hindi (Hinglish) words, informal abbreviations, stopwords."""

# Romanized Hindi words that are NOT ordinary English words (so they are strong Hinglish signals).
HINGLISH_STRONG = set("""
hai hain ho hu hun tha thi hoga hogi honge hota hoti hote
kya kyaa kia kyun kyu kyon kaise kaisa kaisi kese kaun kon kab kahan kaha kitna kitni kitne ktna
ka ki ke ko se mein mai main_ aur ya lekin magar toh bhi hi nahi nahin na
ye yeh wo woh is_ us_ iska iski iske uska uski uske inka unka isme usme isse usse isko usko
mujhe mujhko hume humein hamein tumhe aapko aap tum mera meri hamara hamari hamare apna apni apne
batao btao bta batana btana bataiye bataye samjhao samjhaiye dikhao dikhaiye likho likhiye
chahiye chahie sakta sakti sakte karna karo kare kiya kiye karte karta karti krna kr
dena diya liya lena milta milti mila mili jaana jao gaya gayi gaye
matlab mtlb baare baat liye lie wala wali wale sabse kuch koi kisi kaafi bahut bohot zyada jyada
tarah tareeka tarika sahi galat pehle pehla baad abhi phir fir kal aaj
dono dusra dusri teesra pura puri poora poori sirf sif
kaun kaunsa kaunsi kaunse kidhar kahaan kyunki isliye isiliye jaise jaisa jaisi
topic chapter_
samajh samjha samjhao ke_baare
""".split()) - {"main_", "is_", "us_", "chapter_", "ke_baare", "topic"}


# Correct romanized-Hindi words that must never be "spell-corrected" into English look-alikes
# (jama -> java, tak -> take ...). Used for protection only, not for language detection.
HINGLISH_PROTECTED = set("""
tak jama jaama zaruri zaroori jaruri jarurat zarurat naam tarikh tareekh tithi saal mahina din samay waqt kaam jagah
sawal sawaal jawab jawaab kitab pariksha natija nateeja parinam uddeshya uddesh vishay jankari jaankari suchna shabd arth
paribhasha nishkarsh prashn uttar sabhi sab saare saari mahatvapurn khaas khas alag bada bade badi chhota chhote chhoti
accha achha acchi theek thik bilkul shayad hamesha kabhi kahin jabki tab jab wahan yahan yaha waha ab saath sath bina
upar neeche andar bahar beech pass door thoda thodi kam itna itni itne utna utni utne jitna jitni jitne kisne kisko kisse
kiska kiski kiske mere tere tumhara aapka aapki aapke unhe unhone usne isne humne maine tumne aapne
karni karne karna karo kariye karein karenge karunga karti karta karte kiya kiye kiyi karwana karvana
hona hone honi hua hui hue hoon hu hun hoge honge
dena dene deni diya diye dijiye dijie dikhana dikha dikhaye dikhayen
lena lene leni liya liye lijiye jaana jana jane jani gaya gayi gaye gayee aana aane aata aati aate aaya aayi aaye
bolna bolo bola bole dekhna dekho dekha dekhe dekhiye sunna suno suna samjhe samjhana samjhna milna milta milti mile mila mili
chalna chalta chalti chalte rakhna rakho rakha rakhi nikalna nikalo nikli nikla nikle jodna jodo bhejna bheja bhejo bhejna
padhna padho padha padhe padhi likhna likha likhi likhe likhiye banana banao banaya banta banti bante banaye
batana bataya bataye batayein samjhaya samjhaye samjhana samjhayein pata pta lagta lagti lagte lagega
bhej bhai bahan ghar kaha kahe kahi kehna kehte kehta kahte kahlata kahlati kehlata
wala wali wale waale waali ek do teen char paanch chhe saat aath nau das sau hazaar lakh crore
ho gaya gayi hua hui chuka chuki chuke rahe rahi raha rahega rahegi rahenge
isko usko inko unko isse usse inse unse isme usme inme unme
yahaan wahaan kahaan jahan jahaan tahan
shuru khatam poora pura puri poori adhoora aakhri aakhir pehli pehla pehle doosra dusra teesra
tareeka tarika tarah tarha vajah wajah kaaran karan zimmedari jimmedari
naya nayi naye purana purani purane sasta mehnga mehenga
fees fee_
""".split()) - {"fee_", "pass", "do", "ho", "hu", "ab", "tab", "jab", "kam", "bhej", "sab", "pata", "ek", "das", "sau", "lakh", "crore", "fees", "gayee"}

# Short tokens that are only weak evidence (also English words or ambiguous).
HINGLISH_WEAK = {"h", "hn", "ha", "to", "he", "me", "main", "is", "us", "so", "or", "the_"}

# Informal abbreviation / phonetic variants -> canonical form. Language-specific ones are applied only for Hinglish.
ABBREVIATIONS_COMMON = {
    "imp": "important", "impt": "important", "whn": "when", "wht": "what", "wat": "what", "wut": "what",
    "hw": "how", "hv": "have", "pls": "please", "plz": "please", "ques": "question", "qs": "questions",
    "ans": "answer", "info": "information", "exm": "exam", "exms": "exams", "assgn": "assignment",
    "assgnmt": "assignment", "sub": "submission", "reg": "registration", "dept": "department",
    "univ": "university", "sem": "semester", "lec": "lecture", "doc": "document", "docs": "documents",
    "abt": "about", "btw": "between", "b/w": "between", "diff": "difference", "ur": "your", "u": "you",
    "r": "are", "y": "why", "wen": "when", "wer": "where", "whr": "where", "wch": "which",
}
ABBREVIATIONS_HINGLISH = {
    "h": "hai", "hn": "hain", "btao": "batao", "bta": "batao", "btana": "batana", "bataao": "batao",
    "kia": "kya", "kyaa": "kya", "mtlb": "matlab", "ktna": "kitna", "kese": "kaise", "kr": "kar", "krna": "karna",
    "smjhao": "samjhao", "smjha": "samjha", "bhut": "bahut", "bohot": "bahut", "nhi": "nahi", "nhin": "nahin",
    "kb": "kab", "kyu": "kyon", "kyun": "kyon", "jyada": "zyada", "kaun": "kaun",
    "chahie": "chahiye", "chaiye": "chahiye", "dikhao": "dikhao", "likhao": "likho", "pura": "poora",
    "sbse": "sabse", "kuchh": "kuch", "isliye": "isliye", "bare": "baare", "bareme": "baare mein",
}

EN_STOP = set("""
a an the is are was were be been being am do does did have has had of in on at to for from with by about as into
and or but if then than so that this these those it its i you he she we they me my your his her our their what which
who whom whose when where why how can could should would will shall may might must not no yes please tell give show
explain describe list mention state say there here also any some all each every more most other such only own same
too very just
""".split())

HINGLISH_FUNCTION = set("""
hai hain ho tha thi kya kyon kaise kaun kab kahan kitna ka ki ke ko se mein par aur ya bhi hi nahi
batao samjhao bataiye dikhao likho mujhe aap ye yeh wo woh iska iski iske
""".split())

HINDI_STOP = set("""
है हैं था थी थे हो का की के को से में पर और या भी ही नहीं यह ये वह वे इस उस इसका इसकी इसके उसका उसकी उसके
क्या कौन कब कहाँ कहां क्यों कैसे कितना कितनी कितने एक तो लिए बारे द्वारा साथ बताइए बताओ बताएं समझाइए
""".split())

# A few Hindi/English month names for date extraction live in extraction/dates.py.

DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
