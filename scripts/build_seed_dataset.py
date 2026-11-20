"""Build the SEED QA dataset for the Bennett policy corpus and validate it mechanically.

Honest status: every row is written with reviewer_status = "draft". The questions, Hindi/Hinglish wording and short
answers were drafted from the OCR text; they are NOT human-verified. What IS checked here, automatically:
  * evidence_text is a verbatim substring of the stated page (whitespace/case-insensitive), so labels point at real text
  * unanswerable questions contain terms that appear nowhere in the corpus (word-boundary check)
  * Hindi / Hinglish / English variants of one question share a split (no leakage between dev and test)
OCR text itself is unverified, so a reviewer must still compare each evidence quote with the PDF page image.

Usage (repo root):  python scripts/build_seed_dataset.py
Outputs: data/eval/seed_all.jsonl, seed_dev.jsonl, seed_test.jsonl, seed_report.json
"""
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = {
    "HOSTEL": "Hostel-Sports-Refund-Policy-for-Returning-Students-AY-2025-26.pdf",
    "RETENTION": "Retention-Disposal-Policy-–-Answer-Sheets-Examination-Material_.pdf",
    "PROF": "Policy_Professor-of-Practice.pdf",
    "SPSCH": "Sports-Scholarship-Policy.pdf",
    "SCH": "Scholarship-Policy-26-27_compressed.pdf",
    "PLACE": "Placement-Policy.pdf",
    "INTERN": "Internship-Policy-SOL.pdf",
    "UFM": "UFM.pdf",
    "POSH": "Posh_.pdf",
    "SPORTS": "Sports-Policy.pdf",
}
BASE = []


def Q(id, doc, page, typ, diff, en, hi, hg, ans, ev, extra=None):
    BASE.append(dict(id=id, doc=doc, page=page, type=typ, diff=diff, en=en, hi=hi, hg=hg, ans=ans, ev=ev, extra=extra or []))


# ---------------- Hostel & sports charges refund ----------------
Q("HOS01", "HOSTEL", 1, "numerical", "easy", "How much hostel charge refund is given if the withdrawal notice is received before the session starts?",
  "यदि सत्र शुरू होने से पहले प्रवेश वापसी की सूचना मिले तो छात्रावास शुल्क का कितना रिफंड मिलता है?",
  "Session shuru hone se pehle withdrawal notice dene par hostel charges ka kitna refund milta hai?", "100%", "100% Before the date of commencement of sessions")
Q("HOS02", "HOSTEL", 1, "numerical", "easy", "What percentage of hostel charges is refunded if the withdrawal notice is received till the 7th day of the session?",
  "सत्र के 7वें दिन तक वापसी की सूचना मिलने पर छात्रावास शुल्क का कितना प्रतिशत रिफंड होता है?",
  "Session ke 7th day tak withdrawal notice dene par hostel charges ka kitna percent refund hota hai?", "50%", "50% Till 7th day of commencement of sessions")
Q("HOS03", "HOSTEL", 1, "numerical", "medium", "How much hostel refund is given if notice is received between the 8th and 10th day?",
  "8वें से 10वें दिन के बीच सूचना देने पर छात्रावास का कितना रिफंड मिलता है?",
  "8th se 10th din ke beech notice dene par hostel ka kitna refund milega?", "25%", "25% 8th-10th day of commencement of sessions")
Q("HOS04", "HOSTEL", 1, "numerical", "easy", "Is any hostel refund given if notice is received from the 11th day onwards?",
  "क्या 11वें दिन के बाद सूचना देने पर छात्रावास का कोई रिफंड मिलता है?",
  "Kya 11th din ke baad notice dene par hostel ka koi refund milta hai?", "No, the refund is 0%", "0% From 11th day of commencement of sessions")
Q("HOS05", "HOSTEL", 1, "exception", "medium", "Is a refund allowed if hostel allocation is cancelled because of disciplinary action?",
  "यदि अनुशासनात्मक कार्रवाई के कारण छात्रावास आवंटन रद्द हो जाए तो क्या रिफंड मिलेगा?",
  "Agar disciplinary action ki wajah se hostel allotment cancel ho jaye to kya refund milega?", "No, no refund of fees is permissible", "NO REFUND of fees is permissible")
Q("HOS06", "HOSTEL", 1, "direct", "medium", "When is a hostel room deemed to be vacated?",
  "छात्रावास का कमरा कब खाली माना जाता है?",
  "Hostel room kab vacated maana jata hai?", "Only after taking clearance from the Warden/Hostel In-charge", "Hostel shall have deemed to be vacated only after taking clearance from Warden/Hostel In-charge")
Q("HOS07", "HOSTEL", 2, "eligibility", "medium", "What refund of sports charges do day scholars get if they withdraw before registration?",
  "यदि डे स्कॉलर पंजीकरण से पहले वापसी करे तो खेल शुल्क का कितना रिफंड मिलता है?",
  "Day scholar registration se pehle withdraw kare to sports charges ka kitna refund milta hai?", "Full refund of the advance sports charges", "Till the date of Registration, a candidate is entitled for full refund of advance of Sport charges")
Q("HOS08", "HOSTEL", 2, "numerical", "hard", "How many months is a semester counted as for pro-rata sports charge refunds?",
  "खेल शुल्क के आनुपातिक रिफंड के लिए एक सेमेस्टर कितने महीने का गिना जाता है?",
  "Sports charges ke pro-rata refund ke liye ek semester kitne mahine ka maana jata hai?", "5 months", "Semester shall be counted of 5 months duration")
# ---------------- Retention and disposal of answer sheets ----------------
Q("RET01", "RETENTION", 2, "numerical", "easy", "For how long does the Controller of Examinations retain answer sheets?",
  "परीक्षा नियंत्रक उत्तर पुस्तिकाओं को कितने समय तक रखता है?",
  "COE answer sheets ko kitne time tak retain karta hai?", "A minimum of twelve months from the date of announcement of results", "for a minimum period of twelve months from the date of announcement of results")
Q("RET02", "RETENTION", 1, "direct", "medium", "Until when are answer sheets retained with the faculty?",
  "उत्तर पुस्तिकाएं फैकल्टी के पास कब तक रखी जाती हैं?",
  "Answer sheets faculty ke paas kab tak rakhi jati hain?", "Till the end of the Semester/Term concerned", "retained with faculty, till the end of the Semester/Term concerned")
Q("RET03", "RETENTION", 2, "direct", "medium", "Who is responsible for destroying examination records?",
  "परीक्षा रिकॉर्ड को नष्ट करने की जिम्मेदारी किसकी है?",
  "Exam records destroy karne ki zimmedari kiski hai?", "A three-member committee constituted by the Registrar and approved by the Vice-Chancellor", "A three-member committee duly constituted by the Registrar")
Q("RET04", "RETENTION", 3, "direct", "easy", "How must examination records be disposed of?",
  "परीक्षा रिकॉर्ड का निपटान कैसे किया जाना चाहिए?",
  "Exam records ka disposal kaise hona chahiye?", "By shredding or any other appropriate means", "Records must be disposed of by shredding or any other appropriate means")
Q("RET05", "RETENTION", 3, "direct", "medium", "What happens to the shredded paper after disposal?",
  "नष्ट किए गए कागज के टुकड़ों का क्या किया जाता है?",
  "Shredded paper ka disposal ke baad kya hota hai?", "It is given for recycling to approved paper merchants", "shredded paper bits shall be given for recycling to approved paper merchants")
# ---------------- Professor of Practice ----------------
Q("PRO01", "PROF", 1, "numerical", "easy", "What is the minimum experience required to be appointed as a Professor of Practice?",
  "प्रोफेसर ऑफ प्रैक्टिस बनने के लिए न्यूनतम कितना अनुभव चाहिए?",
  "Professor of Practice banne ke liye minimum kitna experience chahiye?", "15 years", "minimum of 15 years of experience in the relevant field")
Q("PRO02", "PROF", 1, "numerical", "easy", "What is the tenure of a Professor of Practice appointment?",
  "प्रोफेसर ऑफ प्रैक्टिस की नियुक्ति की अवधि कितनी होती है?",
  "Professor of Practice ki appointment ka tenure kitna hota hai?", "Contractual, 1 to 3 years, extendable", "ranging from 1 to 3 years")
Q("PRO03", "PROF", 1, "eligibility", "easy", "Is a PhD mandatory to become a Professor of Practice?",
  "क्या प्रोफेसर ऑफ प्रैक्टिस बनने के लिए पीएचडी अनिवार्य है?",
  "Kya Professor of Practice banne ke liye PhD zaroori hai?", "No, there are no mandatory academic qualifications such as a Ph.D.", "No mandatory academic qualifications such as a Ph.D.")
Q("PRO04", "PROF", 1, "exception", "medium", "Can a person who teaches at another university be appointed Professor of Practice?",
  "क्या किसी अन्य विश्वविद्यालय में पढ़ाने वाला व्यक्ति प्रोफेसर ऑफ प्रैक्टिस बन सकता है?",
  "Kya kisi aur university me padhane wala vyakti Professor of Practice ban sakta hai?", "No, they are not eligible", "Individuals engaged in teaching positions in other universities or institutions are not eligible")
Q("PRO05", "PROF", 2, "direct", "medium", "Are Professors of Practice part of the regular teaching cadre?",
  "क्या प्रोफेसर ऑफ प्रैक्टिस नियमित शिक्षण कैडर का हिस्सा होते हैं?",
  "Kya Professors of Practice regular teaching cadre ka hissa hote hain?", "No", "Professors of Practice will not be part of the regular teaching cadre")
Q("PRO06", "PROF", 2, "exception", "hard", "Who must approve exceptions to the Professor of Practice policy?",
  "प्रोफेसर ऑफ प्रैक्टिस नीति के अपवादों को कौन मंजूरी देता है?",
  "Professor of Practice policy ke exceptions ko kaun approve karta hai?", "Written approval from the Chancellor", "Any exceptions to the policy require written approval from the Chancellor")
# ---------------- Sports scholarship scheme ----------------
Q("SPS01", "SPSCH", 2, "numerical", "easy", "What tuition fee waiver is given for position or participation at international level competitions?",
  "अंतरराष्ट्रीय स्तर की प्रतियोगिताओं में स्थान या भागीदारी पर ट्यूशन फीस में कितनी छूट मिलती है?",
  "International level competitions me position ya participation par tuition fee me kitni chhoot milti hai?", "100% waiver on tuition fees", "Scholarships of 100% waiver on tuition fees")
Q("SPS02", "SPSCH", 2, "numerical", "medium", "How much tuition fee is waived for a first position at Senior National or National Games?",
  "सीनियर नेशनल या नेशनल गेम्स में प्रथम स्थान पर ट्यूशन फीस में कितनी छूट मिलती है?",
  "Senior National ya National Games me first position par tuition fee me kitni chhoot milti hai?", "90%", "Scholarships of 90 % tuition fee waived off")
Q("SPS03", "SPSCH", 3, "multi-condition", "medium", "What academic conditions must a student meet to continue the sports scholarship?",
  "खेल छात्रवृत्ति जारी रखने के लिए छात्र को कौन सी शैक्षणिक शर्तें पूरी करनी होती हैं?",
  "Sports scholarship continue karne ke liye student ko kaun si academic conditions puri karni hoti hain?", "Minimum 6.5 CGPA and no backlogs", "minimum 6.5 CGPA) & without any backlogs")
Q("SPS04", "SPSCH", 3, "eligibility", "medium", "Which students is the sports scholarship applicable to?",
  "खेल छात्रवृत्ति किन छात्रों के लिए लागू है?",
  "Sports scholarship kin students ke liye applicable hai?", "First-year students (admission year only)", "applicable to the first-year students (Admission year only)")
Q("SPS05", "SPSCH", 3, "exception", "medium", "Can a student claim more than one sports scholarship in a single year?",
  "क्या कोई छात्र एक वर्ष में एक से अधिक खेल छात्रवृत्ति का दावा कर सकता है?",
  "Kya ek student ek saal me ek se zyada sports scholarship claim kar sakta hai?", "No", "cannot claim more than one scholarship in a single year")
Q("SPS06", "SPSCH", 4, "numerical", "medium", "How much attendance is granted to students participating in state, national or inter-university (AIU) competitions?",
  "राज्य, राष्ट्रीय या अंतर-विश्वविद्यालय (AIU) प्रतियोगिताओं में भाग लेने वाले छात्रों को कितनी उपस्थिति दी जाती है?",
  "State, national ya inter-university (AIU) competitions me bhaag lene wale students ko kitni attendance milti hai?", "35%", "35% for students who are participating in state, national, or inter-university")
Q("SPS07", "SPSCH", 4, "numerical", "medium", "How many years of previous performance are considered for the sports scholarship?",
  "खेल छात्रवृत्ति के लिए पिछले कितने वर्षों का प्रदर्शन माना जाता है?",
  "Sports scholarship ke liye pichhle kitne saalon ki performance consider hoti hai?", "Previous three (3) years", "Performance of previous three (3) years will be considered")
Q("SPS08", "SPSCH", 4, "numerical", "medium", "How much attendance is granted for inter-school matches or Delhi NCR competitions?",
  "इंटर-स्कूल मैचों या दिल्ली एनसीआर प्रतियोगिताओं के लिए कितनी उपस्थिति दी जाती है?",
  "Inter school matches ya Delhi NCR competitions ke liye kitni attendance milti hai?", "10%", "10% for inter school matches or other Delhi NCR competitions")
Q("SPS09", "SPSCH", 3, "exception", "medium", "What happens if a student does not meet the minimum renewal standard of the sports scholarship?",
  "यदि छात्र खेल छात्रवृत्ति के नवीनीकरण के न्यूनतम मानक को पूरा नहीं करता तो क्या होता है?",
  "Agar student sports scholarship renewal ka minimum standard puri na kare to kya hota hai?", "The scholarship is withdrawn for the current academic session", "the scholarship would be withdrawn for the current academic session")
Q("SPS10", "SPSCH", 3, "direct", "easy", "Who decides on the award of the sports scholarship?",
  "खेल छात्रवृत्ति देने का निर्णय कौन लेता है?",
  "Sports scholarship dene ka decision kaun leta hai?", "The Sports Committee", "The decision for the award of scholarship shall be taken by the Sports committee")
# ---------------- Scholarship policy 2026-27 ----------------
Q("SCH01", "SCH", 2, "numerical", "easy", "How much scholarship is given under the Single Girl Child scholarship?",
  "सिंगल गर्ल चाइल्ड छात्रवृत्ति में कितनी छात्रवृत्ति मिलती है?",
  "Single Girl Child scholarship me kitni scholarship milti hai?", "10% of the tuition fee", "A total of 10% of the tuition fee is applicable for the single girl child")
Q("SCH02", "SCH", 3, "numerical", "easy", "What is the amount of the Sibling Scholarship?",
  "सिबलिंग छात्रवृत्ति की राशि कितनी है?",
  "Sibling scholarship ki amount kitni hai?", "10%", "A scholarship amount of 10% is offered to the eligible students as Sibling Scholarship")
Q("SCH03", "SCH", 1, "exception", "medium", "Which scholarship is awarded if a student qualifies for more than one scholarship?",
  "यदि कोई छात्र एक से अधिक छात्रवृत्ति के लिए पात्र हो तो कौन सी छात्रवृत्ति दी जाती है?",
  "Agar student ek se zyada scholarship ke liye eligible ho to kaun si scholarship milti hai?", "The scholarship with the highest monetary value", "the scholarship with the highest monetary value")
Q("SCH04", "SCH", 4, "multi-condition", "hard", "What are the conditions for continuing the admission scholarship from the second year onwards?",
  "दूसरे वर्ष से प्रवेश छात्रवृत्ति जारी रखने की शर्तें क्या हैं?",
  "Dusre saal se admission scholarship continue karne ki conditions kya hain?", "Minimum CGPA for the school/program, no backlogs or supplementary exams, no Unfair Means case, good conduct",
  "not being involved in any case of Unfair Means (UFM)")
Q("SCH05", "SCH", 5, "multi-condition", "hard", "Who is eligible for the Academic Scholarship and how much is it?",
  "एकेडमिक छात्रवृत्ति के लिए कौन पात्र है और वह कितनी है?",
  "Academic scholarship ke liye kaun eligible hai aur wo kitni hai?", "CGPA 8.5+ (School of AI) or 8.0+ (other schools) and top 10% performers; 10% of tuition fee",
  "shall be eligible to receive an Academic Scholarship equivalent to 10% of the Tuition Fee")
Q("SCH06", "SCH", 5, "exception", "medium", "Can a student who already has an admission scholarship also get the Academic Scholarship?",
  "क्या प्रवेश छात्रवृत्ति पाने वाला छात्र एकेडमिक छात्रवृत्ति भी पा सकता है?",
  "Kya admission scholarship wala student Academic scholarship bhi pa sakta hai?", "No", "is not eligible for Academic Scholarship")
Q("SCH07", "SCH", 4, "numerical", "medium", "What fee rebate do Times Group employees get?",
  "टाइम्स ग्रुप के कर्मचारियों को कितनी फीस छूट मिलती है?",
  "Times Group employees ko kitni fee rebate milti hai?", "INR one lakh (INR 50,000 per semester), first year only", "INR 50,000/- per semester")
Q("SCH08", "SCH", 2, "direct", "medium", "What document is needed for the Single Girl Child scholarship if there is no ration card or Family ID?",
  "यदि राशन कार्ड या फैमिली आईडी न हो तो सिंगल गर्ल चाइल्ड छात्रवृत्ति के लिए कौन सा दस्तावेज चाहिए?",
  "Ration card ya Family ID na ho to Single Girl Child scholarship ke liye kaun sa document chahiye?", "A declaration on Non-Judicial Stamp Paper of INR 100", "declaration on Non-Judicial Stamp Paper of INR 100/-")
Q("SCH09", "SCH", 6, "exception", "medium", "What happens if an applicant concealed information to obtain a scholarship?",
  "यदि आवेदक ने छात्रवृत्ति पाने के लिए जानकारी छिपाई हो तो क्या होगा?",
  "Agar applicant ne scholarship pane ke liye information chhupayi ho to kya hoga?", "Admission/scholarship is cancelled and the financial support is recovered", "will stand cancelled, and all such financial support will be recovered by the University")
Q("SCH10", "SCH", 6, "direct", "easy", "Who gives the final decision in a scholarship dispute?",
  "छात्रवृत्ति विवाद में अंतिम निर्णय कौन लेता है?",
  "Scholarship dispute me final decision kaun leta hai?", "The Vice Chancellor", "the decision of the Vice Chancellor will be final and binding")
Q("SCH11", "SCH", 3, "numerical", "easy", "How much scholarship does the Alumni Scholarship offer?",
  "एलुमनाई छात्रवृत्ति में कितनी छात्रवृत्ति मिलती है?",
  "Alumni scholarship me kitni scholarship milti hai?", "10% on tuition fee", "Scholarship of 10% on tuition fee shall be off")
Q("SCH12", "SCH", 10, "numerical", "hard", "What recovery rate applies if the single girl child affidavit is found false?",
  "यदि सिंगल गर्ल चाइल्ड का हलफनामा झूठा पाया जाए तो वसूली की दर क्या होगी?",
  "Agar single girl child ka affidavit false nikle to recovery rate kitna hoga?", "18% per annum", "a recovery rate of 18% per annum")
# ---------------- Placement policy ----------------
Q("PLC01", "PLACE", 4, "eligibility", "easy", "What is the minimum CGPA required for placement eligibility?",
  "प्लेसमेंट की पात्रता के लिए न्यूनतम सीजीपीए कितना चाहिए?",
  "Placement eligibility ke liye minimum CGPA kitna chahiye?", "CGPA of 6 or higher with no backlogs", "CGPA equivalent to 6 or higher, and with no backlogs")
Q("PLC02", "PLACE", 4, "numerical", "medium", "What attendance is required in the Bennett Finishing School trainings?",
  "बेनेट फिनिशिंग स्कूल की ट्रेनिंग में कितनी उपस्थिति जरूरी है?",
  "Bennett Finishing School trainings me kitni attendance zaroori hai?", "90%", "90% attendance in the proposed trainings")
Q("PLC03", "PLACE", 5, "direct", "easy", "When does the placement process start every year?",
  "प्लेसमेंट प्रक्रिया हर साल कब शुरू होती है?",
  "Placement process har saal kab shuru hota hai?", "It is a rolling process starting September every year", "rolling placement process starting September every year")
Q("PLC04", "PLACE", 3, "numerical", "medium", "How many attempts of selection rounds are allowed for securing a job?",
  "नौकरी पाने के लिए चयन राउंड के कितने प्रयास की अनुमति है?",
  "Job paane ke liye selection rounds ke kitne attempts allowed hain?", "A maximum of five (5)", "a maximum of five (5) attempts of selection rounds will be allowed")
Q("PLC05", "PLACE", 3, "numerical", "medium", "How many consecutive eligible job postings can a student skip before being denied placement assistance?",
  "प्लेसमेंट सहायता बंद होने से पहले छात्र कितनी लगातार पात्र नौकरियों को छोड़ सकता है?",
  "Placement assistance band hone se pehle student kitni consecutive eligible job postings skip kar sakta hai?", "Three (3) consecutive postings", "chooses not to apply for three (3) consecutive eligible job postings")
Q("PLC06", "PLACE", 3, "direct", "medium", "How many job offers can a student hold under the placement policy?",
  "प्लेसमेंट नीति के तहत एक छात्र कितने जॉब ऑफर रख सकता है?",
  "Placement policy ke under ek student kitne job offers rakh sakta hai?", "One student, one job offer", "The University follows a one student, one job offer policy")
Q("PLC07", "PLACE", 6, "exception", "hard", "Is early joining allowed and who must approve it?",
  "क्या जल्दी जॉइनिंग की अनुमति है और इसे कौन मंजूरी देता है?",
  "Kya early joining allowed hai aur ise kaun approve karta hai?", "Only if recommended by the Dean and approved by the Vice Chancellor", "only if recommended by the respective Dean and approved by the Vice Chancellor")
Q("PLC08", "PLACE", 4, "exception", "hard", "How can a student defer placement to pursue a startup?",
  "स्टार्टअप के लिए छात्र प्लेसमेंट को कैसे टाल सकता है?",
  "Startup ke liye student placement ko kaise defer kar sakta hai?", "With approvals from the Dean, CIE and final approval from the Vice Chancellor", "final approval from Vice Chancellor")
Q("PLC09", "PLACE", 5, "exception", "medium", "What happens if a shortlisted student does not appear for the interview?",
  "यदि शॉर्टलिस्ट किया गया छात्र इंटरव्यू में उपस्थित न हो तो क्या होगा?",
  "Agar shortlisted student interview me na aaye to kya hoga?", "The student is debarred from the placement assistance process", "Absence from the interview would result in debarring such student(s) from the placement assistance process")
# ---------------- Internship policy (School of Law) ----------------
Q("INT01", "INTERN", 5, "numerical", "easy", "What is the minimum number of internship weeks required to complete the law degree?",
  "लॉ डिग्री पूरी करने के लिए इंटर्नशिप के न्यूनतम कितने सप्ताह जरूरी हैं?",
  "Law degree complete karne ke liye internship ke minimum kitne weeks zaroori hain?", "20 weeks", "Every student shall complete minimum 20 weeks of internship")
Q("INT02", "INTERN", 8, "numerical", "medium", "What is the minimum attendance requirement during the internship?",
  "इंटर्नशिप के दौरान न्यूनतम उपस्थिति कितनी जरूरी है?",
  "Internship ke dauran minimum attendance kitni zaroori hai?", "70%", "minimum attendance requirement of seventy percent (70%)")
Q("INT03", "INTERN", 9, "numerical", "medium", "Within how much time must the internship report be submitted after the internship?",
  "इंटर्नशिप खत्म होने के बाद इंटर्नशिप रिपोर्ट कितने समय में जमा करनी होती है?",
  "Internship khatam hone ke baad internship report kitne time me submit karni hoti hai?", "Within two weeks", "Within two weeks of completing the internship program")
Q("INT04", "INTERN", 10, "multi-condition", "hard", "How are the 100 marks of the internship evaluated?",
  "इंटर्नशिप के 100 अंकों का मूल्यांकन कैसे होता है?",
  "Internship ke 100 marks ka evaluation kaise hota hai?", "Weekly reports 20, internship report and certificate 20, presentation and viva 50, supervisor assessment 10", "Weekly Report: 20 marks (4 weeks X 5 marks = 20 marks)")
Q("INT05", "INTERN", 1, "eligibility", "medium", "Which students does the School of Law internship policy apply to?",
  "स्कूल ऑफ लॉ की इंटर्नशिप नीति किन छात्रों पर लागू होती है?",
  "School of Law ki internship policy kin students par lagu hoti hai?", "Students of the five-year integrated BBA LLB (Hons) and BA LLB (Hons)", "five-year integrated course of BBA LLB (Hons) and BA LLB (Hons)")
Q("INT06", "INTERN", 4, "numerical", "medium", "How long is the internship that the IPC assists students in obtaining?",
  "IPC छात्रों को कितनी अवधि की इंटर्नशिप दिलाने में मदद करता है?",
  "IPC students ko kitne time ki internship dilane me help karta hai?", "One internship of four weeks", "IPC shall assist in obtaining one (1) internship of four (4) weeks")
Q("INT07", "INTERN", 5, "exception", "medium", "Do teaching assignments qualify as an internship?",
  "क्या शिक्षण कार्य को इंटर्नशिप माना जाता है?",
  "Kya teaching assignments ko internship maana jata hai?", "No", "do not qualify as an internship experience")
# ---------------- Unfair means (UFM) ----------------
Q("UFM01", "UFM", 1, "numerical", "easy", "How long after the start of the paper can a student leave the examination hall?",
  "पेपर शुरू होने के कितने समय बाद छात्र परीक्षा हॉल छोड़ सकता है?",
  "Paper shuru hone ke kitne time baad student exam hall chhod sakta hai?", "Not before 30 minutes from the start of the paper", "not allowed to leave the hall before 30 Minutes from start of paper")
Q("UFM02", "UFM", 1, "numerical", "easy", "How many minutes before the exam must students be in their seats?",
  "परीक्षा शुरू होने से कितने मिनट पहले छात्रों को अपनी सीट पर होना चाहिए?",
  "Exam shuru hone se kitne minute pehle students ko apni seat par hona chahiye?", "Five minutes", "Be in the respective seats five minutes before the exams")
Q("UFM03", "UFM", 3, "direct", "medium", "What action is taken for a Category 1 offence such as talking in the examination hall?",
  "परीक्षा हॉल में बात करने जैसे श्रेणी 1 के अपराध पर क्या कार्रवाई होती है?",
  "Exam hall me baat karne jaise Category 1 offence par kya action hota hai?", "The first answer book is cancelled and a second answer book is evaluated", "the first answer sheet is being recommended to be cancelled")
Q("UFM04", "UFM", 4, "direct", "medium", "What is the penalty for copying or using unauthorized material such as notes on the body or desk?",
  "नकल करने या शरीर या डेस्क पर नोट्स जैसी अनधिकृत सामग्री के उपयोग की सजा क्या है?",
  "Copying ya body ya desk par notes jaisi unauthorized material use karne ki saza kya hai?", "Fail grade in that subject", "The student should be awarded Fail grade in that subject")
Q("UFM05", "UFM", 5, "exception", "hard", "What is the punishment for repeat unfair means offences in the same academic year?",
  "एक ही शैक्षणिक वर्ष में अनुचित साधनों के दोहराए गए अपराधों की सजा क्या है?",
  "Ek hi academic year me UFM ke repeat offences ki saza kya hai?", "One step higher than the most severe punishment awarded so far", "One step higher punishment than the most severe punishment awarded so far")
Q("UFM06", "UFM", 2, "exception", "medium", "Is extra time given to a student caught using unfair means after the formalities?",
  "क्या अनुचित साधन में पकड़े गए छात्र को औपचारिकताओं के बाद अतिरिक्त समय मिलता है?",
  "Kya UFM me pakde gaye student ko formalities ke baad extra time milta hai?", "No extra time is given", "No extra time will be given for completing the Examination")
Q("UFM07", "UFM", 5, "multi-condition", "hard", "What happens to a student found impersonating another candidate in an examination?",
  "परीक्षा में किसी अन्य उम्मीदवार का रूप धारण करने वाले छात्र के साथ क्या होता है?",
  "Exam me kisi aur candidate ki jagah baithne wale student ke saath kya hota hai?", "All exams of the semester are cancelled, fail grade in all courses, debarred for one semester or expelled", "All Examinations of that semester to be cancelled")
# ---------------- POSH ----------------
Q("POS01", "POSH", 4, "numerical", "medium", "Within what time limit can a sexual harassment complaint be filed?",
  "यौन उत्पीड़न की शिकायत कितने समय के भीतर दर्ज की जा सकती है?",
  "Sexual harassment ki complaint kitne time ke andar file ki ja sakti hai?", "Within one month of the last incident, extendable by another month for satisfactory reason", "within a time limit of one (1) month from the date of the last incident")
Q("POS02", "POSH", 3, "direct", "medium", "Who heads the Internal Committee under the POSH policy?",
  "POSH नीति के तहत आंतरिक समिति की अध्यक्षता कौन करता है?",
  "POSH policy me Internal Committee ko kaun head karta hai?", "A senior woman faculty/staff member", "The Committee will be headed by a senior woman faculty/staff member")
Q("POS03", "POSH", 3, "multi-condition", "hard", "What is the composition requirement of the Internal Committee?",
  "आंतरिक समिति की संरचना की क्या आवश्यकताएं हैं?",
  "Internal Committee ki composition ki requirements kya hain?", "Headed by a senior woman; more than half women; includes an independent NGO/lawyer representative", "more than half its members will be women")
Q("POS04", "POSH", 5, "direct", "medium", "Is retaliation against a person who files a harassment complaint allowed?",
  "क्या शिकायत दर्ज करने वाले व्यक्ति के खिलाफ प्रतिशोध की अनुमति है?",
  "Kya complaint file karne wale ke khilaf retaliation allowed hai?", "No, it will not be tolerated", "No retaliation or intimidation directed at anyone who makes/assists in filing a complaint")
Q("POS05", "POSH", 8, "eligibility", "hard", "What gender-related requirement must students fulfil to be eligible for the award of a degree?",
  "डिग्री प्रदान किए जाने के लिए छात्रों को जेंडर से संबंधित कौन सी शर्त पूरी करनी होती है?",
  "Degree milne ke liye students ko gender se related kaun si requirement puri karni hoti hai?", "Participation in some programme, workshop or course on gender", "All students should have participated in some programme, workshop or course on gender to be eligible for the award of a degree")
Q("POS06", "POSH", 8, "direct", "medium", "When must orientation workshops on gender be conducted for students?",
  "छात्रों के लिए जेंडर पर ओरिएंटेशन वर्कशॉप कब आयोजित की जानी चाहिए?",
  "Students ke liye gender par orientation workshops kab honi chahiye?", "In their first year", "orientation workshops must be conducted in their first year")
Q("POS07", "POSH", 1, "direct", "easy", "Which Act does the university sexual harassment policy comply with?",
  "विश्वविद्यालय की यौन उत्पीड़न नीति किस अधिनियम का पालन करती है?",
  "University ki sexual harassment policy kis Act ko follow karti hai?", "The Sexual Harassment of Women at Workplace (Prevention, Prohibition & Redressal) Act, 2013", "Act, 2013")
Q("POS08", "POSH", 7, "exception", "hard", "Can the Vice Chancellor or Deans be members of the Internal Committee?",
  "क्या कुलपति या डीन आंतरिक समिति के सदस्य हो सकते हैं?",
  "Kya Vice Chancellor ya Deans Internal Committee ke member ho sakte hain?", "No, to ensure autonomy of the committee", "shall not be members of ICs in order to ensure autonomy of their functioning")
# ---------------- Sports policy ----------------
Q("SPP01", "SPORTS", 3, "numerical", "easy", "How many minutes before the scheduled time must teams report for a tournament match?",
  "टूर्नामेंट मैच के निर्धारित समय से कितने मिनट पहले टीमों को रिपोर्ट करना होता है?",
  "Tournament match ke scheduled time se kitne minute pehle teams ko report karna hota hai?", "At least 15 minutes", "atleast 15 Minutes before the Scheduled Time")
Q("SPP02", "SPORTS", 5, "numerical", "medium", "What is the duration of a men's football match?",
  "पुरुष फुटबॉल मैच की अवधि कितनी होती है?",
  "Men's football match ki duration kitni hoti hai?", "90 minutes with a ten-minute half-time break (45-10-45)", "The Duration of the Match shall be 90 Minutes with Ten Minutes Break at Half-Time (45-10-45)")
Q("SPP03", "SPORTS", 10, "numerical", "hard", "What contingency amount is kept with managers for Inter-University tournaments?",
  "इंटर-यूनिवर्सिटी टूर्नामेंट के लिए मैनेजर के पास कितनी आकस्मिक राशि रखी जाती है?",
  "Inter-University tournaments ke liye managers ke paas kitni contingency amount rakhi jati hai?", "Rs. 10,000", "Rs. 10000/- (Rupees Ten Thousand only) for Inter-University Tournaments")
Q("SPP04", "SPORTS", 9, "numerical", "medium", "How much kit allowance is given to each player?",
  "प्रत्येक खिलाड़ी को कितना किट भत्ता दिया जाता है?",
  "Har player ko kitna kit allowance diya jata hai?", "Rs. 1200 per player", "Rs.1200/- for each Players")
Q("SPP05", "SPORTS", 6, "numerical", "medium", "What is the maximum number of players in a volleyball team?",
  "वॉलीबॉल टीम में अधिकतम कितने खिलाड़ी हो सकते हैं?",
  "Volleyball team me maximum kitne players ho sakte hain?", "Twelve players", "The Team may Comprise of a Maximum of Twelve Players")
Q("SPP06", "SPORTS", 9, "numerical", "hard", "What mileage rate is paid per km for a petrol car?",
  "पेट्रोल कार के लिए प्रति किलोमीटर कितना माइलेज रेट दिया जाता है?",
  "Petrol car ke liye per km kitna mileage rate milta hai?", "Rs. 15 per km", "Petrol Car 15/Km")
Q("SPP07", "SPORTS", 3, "exception", "medium", "Can a contingent take part in competitions without a Team Manager?",
  "क्या कोई दल टीम मैनेजर के बिना प्रतियोगिता में भाग ले सकता है?",
  "Kya koi contingent Team Manager ke bina competition me bhaag le sakta hai?", "No", "Contingents not Accompanied by Team Manager will not be Allowed to take part in the Competitions")
Q("SPP08", "SPORTS", 4, "numerical", "hard", "What is the minimum number of players needed to start a women's badminton match?",
  "महिला बैडमिंटन मैच शुरू करने के लिए न्यूनतम कितने खिलाड़ी चाहिए?",
  "Women's badminton match shuru karne ke liye minimum kitne players chahiye?", "Two players", "A Minimum of Two Players must be present in a Team to start the match")
# ---------------- Cross-page (evidence on two pages) ----------------
Q("CRS01", "PLACE", 3, "cross-page", "hard", "In what situations can a student be debarred from placement assistance?",
  "किन परिस्थितियों में छात्र को प्लेसमेंट सहायता से वंचित किया जा सकता है?",
  "Kin situations me student ko placement assistance se debar kiya ja sakta hai?", "Violating professional code of conduct; withdrawing after the process starts; not appearing for a shortlisted interview",
  "he/she is liable to be debarred from placement assistance", extra=[(5, "Absence from the interview would result in debarring such student(s) from the placement assistance process")])
Q("CRS02", "SCH", 4, "cross-page", "hard", "When can an admission scholarship be withdrawn because of disciplinary issues?",
  "अनुशासन संबंधी मामलों के कारण प्रवेश छात्रवृत्ति कब वापस ली जा सकती है?",
  "Disciplinary issues ki wajah se admission scholarship kab withdraw ho sakti hai?", "On an adverse disciplinary finding; further confirmed violation discontinues it permanently",
  "Any adverse finding related to disciplinary conduct may result in withdrawal of the scholarship", extra=[(6, "scholarship will be discontinued permanently")])
Q("CRS03", "SPSCH", 3, "cross-page", "hard", "What are the sports scholarship renewal rules and what happens if standards are not met?",
  "खेल छात्रवृत्ति नवीनीकरण के नियम क्या हैं और मानक पूरे न होने पर क्या होता है?",
  "Sports scholarship renewal ke rules kya hain aur standard puri na hone par kya hota hai?", "Min 6.5 CGPA, no backlogs, apply every year; otherwise withdrawn for the academic session",
  "Students must apply every year for the continuation of the scholarship", extra=[(3, "the scholarship would be withdrawn for the current academic session")])

# ---------------- Unanswerable (terms must be absent from the whole corpus) ----------------
UNANS = [
    ("UNA01", "What is the hostel mess menu?", "छात्रावास मेस का मेन्यू क्या है?", "Hostel mess menu kya hai?", ["menu", "mess"]),
    ("UNA02", "What is the last date to apply for B.Tech admission in 2026?", "2026 में बी.टेक प्रवेश के लिए आवेदन की अंतिम तिथि क्या है?", "2026 me B.Tech admission ke liye apply karne ki last date kya hai?", ["b.tech", "btech"]),
    ("UNA03", "What are the rules for organising a hackathon on campus?", "कैंपस में हैकाथॉन आयोजित करने के नियम क्या हैं?", "Campus me hackathon organise karne ke rules kya hain?", ["hackathon"]),
    ("UNA04", "What is the policy on parking vehicles on campus?", "कैंपस में वाहन पार्क करने की नीति क्या है?", "Campus me vehicle parking ki policy kya hai?", ["parking"]),
    ("UNA05", "Who won the 2011 cricket world cup?", "2011 क्रिकेट वर्ल्ड कप किसने जीता?", "2011 cricket world cup kisne jeeta?", ["2011"]),
    ("UNA06", "How many credits are needed to graduate in B.Tech Computer Science?", "बी.टेक कंप्यूटर साइंस में स्नातक होने के लिए कितने क्रेडिट चाहिए?", "B.Tech Computer Science me graduate hone ke liye kitne credits chahiye?", ["b.tech", "btech"]),
    ("UNA07", "Are pets allowed in the hostel?", "क्या छात्रावास में पालतू जानवर रखने की अनुमति है?", "Kya hostel me pets rakhne ki permission hai?", ["pet", "pets"]),
    ("UNA08", "What is the revaluation fee for answer sheets?", "उत्तर पुस्तिकाओं के पुनर्मूल्यांकन की फीस कितनी है?", "Answer sheets ke revaluation ki fees kitni hai?", ["revaluation", "re-evaluation"]),
    ("UNA09", "What is the visa support policy for international students?", "अंतरराष्ट्रीय छात्रों के लिए वीज़ा सहायता नीति क्या है?", "International students ke liye visa support policy kya hai?", ["visa"]),
    ("UNA10", "What is the university Wi-Fi usage policy?", "विश्वविद्यालय की वाई-फाई उपयोग नीति क्या है?", "University ki Wi-Fi usage policy kya hai?", ["wi-fi", "wifi"]),
    ("UNA11", "How can I get a bonafide certificate from the university?", "विश्वविद्यालय से बोनाफाइड सर्टिफिकेट कैसे मिलेगा?", "University se bonafide certificate kaise milega?", ["bonafide"]),
    ("UNA12", "What is the minimum salary package offered in campus placements?", "कैंपस प्लेसमेंट में न्यूनतम सैलरी पैकेज कितना है?", "Campus placements me minimum salary package kitna hai?", ["lpa", "lakh per annum"]),
]


def norm(s):
    return re.sub(r"\s+", " ", s).strip().lower()


def split_of(base_id):
    return "test" if int(hashlib.md5(base_id.encode()).hexdigest(), 16) % 10 < 3 else "dev"


def main():
    pages = [json.loads(l) for l in open(ROOT / "data/processed/all_pages.jsonl", encoding="utf-8")]
    text = {(p["document_name"], p["page_number"]): norm(p["page_text"]) for p in pages}
    corpus = " ".join(text.values())
    errors, rows = [], []

    def add(base, qid, lang, question, answer, doc, page, evidence, status, typ, diff, extra):
        rows.append({"question_id": f"{qid}-{lang}", "base_id": qid, "split": split_of(qid), "question": question,
                     "language": lang, "expected_answer": answer, "expected_document": doc, "expected_page": page,
                     "evidence_text": evidence, "extra_evidence": extra, "answerable_status": status,
                     "question_type": typ, "difficulty": diff, "reviewer_status": "draft",
                     "source": "seed drafted from OCR text; NOT human verified"})

    for b in BASE:
        doc = DOCS[b["doc"]]
        pairs = [(b["page"], b["ev"])] + list(b["extra"])
        for pg, ev in pairs:
            if (doc, pg) not in text:
                errors.append(f"{b['id']}: no such page {doc} p{pg}")
            elif norm(ev) not in text[(doc, pg)]:
                errors.append(f"{b['id']}: evidence not found on {doc} p{pg}: {ev!r}")
        extra = [{"page": pg, "evidence_text": ev} for pg, ev in b["extra"]]
        for lang, q in (("en", b["en"]), ("hi", b["hi"]), ("hinglish", b["hg"])):
            add(b, b["id"], lang, q, b["ans"], doc, b["page"], b["ev"], "answerable", b["type"], b["diff"], extra)
    for qid, en, hi, hg, absent in UNANS:
        for term in absent:
            if re.search(r"(?<![\w.])" + re.escape(term) + r"(?![\w])", corpus):
                errors.append(f"{qid}: supposedly absent term {term!r} FOUND in corpus; question may be answerable")
        for lang, q in (("en", en), ("hi", hi), ("hinglish", hg)):
            add(None, qid, lang, q, "", "", 0, "", "unanswerable", "unanswerable", "easy", [])

    if errors:
        print("VALIDATION ERRORS:")
        print("\n".join(" -", *errors) if False else "\n".join(" - " + e for e in errors))
        sys.exit(1)

    out = ROOT / "data" / "eval"
    out.mkdir(parents=True, exist_ok=True)
    for name, sel in (("seed_all", rows), ("seed_dev", [r for r in rows if r["split"] == "dev"]),
                      ("seed_test", [r for r in rows if r["split"] == "test"])):
        with open(out / f"{name}.jsonl", "w", encoding="utf-8") as f:
            for r in sel:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    from collections import Counter
    rep = {"rows": len(rows), "base_questions": len(BASE) + len(UNANS), "by_split": Counter(r["split"] for r in rows),
           "by_language": Counter(r["language"] for r in rows), "by_status": Counter(r["answerable_status"] for r in rows),
           "by_type": Counter(r["question_type"] for r in rows), "by_document": Counter(r["expected_document"][:24] for r in rows),
           "reviewer_status": "all rows are draft; none human-verified"}
    (out / "seed_report.json").write_text(json.dumps(rep, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(rep, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
