# Eval report: baseline

- system: `baseline`, model `openai/gpt-oss-120b`, run 2026-12-05 07:55, 60 messages
- retrieval: baseline.py keyword overlap
- labels: corrected (label_corrections.json); judge: `qwen/qwen3.8-27b`
- note: baseline run on Groq via OPENAI_BASE_URL with OPENAI_MODEL=openai/gpt-oss-120b (stand-in for its hardcoded gpt-4o); baseline.py unchanged

## Headline

| metric | value |
|---|---|
| provider calls / message | 4.583 (total 275, max 5, zero-call msgs 0) |
| lead `name` precision / recall | 1.00 / 1.00 (tp 7, fp 0, fn 0, wrong value 0) |
| lead `phone` precision / recall | 0.88 / 1.00 (tp 7, fp 1, fn 0, wrong value 0) |
| lead `preferred_branch` precision / recall | 1.00 / 1.00 (tp 14, fp 0, fn 0, wrong value 0) |
| replies fully grounded (judge) | 56.9% (29/51) |
| claims supported (judge) | 83.1% (295/355), contradicted 13 |
| answerable items correct / correct-or-partial (judge vs reference) | 32.5% / 70.0% |
| answers fully grounded (reply_type=answer only) | 57.1% (24/42) |
| numeric grounding (deterministic) | 74.4% (32/43) |
| correct-refusal rate (kb_answerable=false) | 50.0% (7/14) |
| false-refusal rate (kb_answerable=true) | 15.0% (6/40) |
| refused when no question asked (null) | 16.7% (1/6) |
| script match | 66.7% (40/60) |
| retrieval recall vs labelled docs | 0.729 |
| latency mean / p50 / p95 / max (s) | 6.83 / 6.836 / 10.835 / 13.118 |
| cost total / per message (USD) | $0.1339 / $0.002231 |
| tokens total / per message | 252008 / 4200.1 |

## Cost by step

| step | calls | input | cached | cache write | output | cost USD | share | model time s |
|---|---|---|---|---|---|---|---|---|
| extract | 60 | 9252 | 0 | 0 | 7425 | 0.00833 | 6% | 41.08 |
| reply | 60 | 64743 | 1792 | 0 | 27699 | 0.04162 | 31% | 90.15 |
| detect_language | 60 | 6554 | 0 | 0 | 6856 | 0.00703 | 5% | 39.15 |
| shorten | 55 | 21026 | 0 | 0 | 59882 | 0.04945 | 37% | 156.69 |
| translate | 40 | 15243 | 0 | 0 | 31536 | 0.02742 | 20% | 82.48 |

Eval overhead (not part of the per-message budget): judge `qwen/qwen3.8-27b` 16 calls, 45 cache hits, $0.0422.
One-off indexing: 6.8 ms, 0 provider calls (rebuilt on every KB upload).

## By language mode

| mode | n | script_ok | grounded | correct_or_partial | refused_when_should |
|---|---|---|---|---|---|
| en | 20 | 16 | 9/15 | 8/15 | 1/4 |
| mixed | 5 | 5 | 3/4 | 3/3 | 1/1 |
| ne_deva | 20 | 19 | 7/17 | 8/12 | 3/6 |
| ne_latin | 15 | 0 | 10/15 | 9/10 | 2/3 |

Retrieval recall by mode: en 0.911, ne_deva 0.5, ne_latin 0.8, mixed 0.5

## By tag

| tag | leads_all_fields_right | n | reply_ok |
|---|---|---|---|
| kb-gap | 8/8 | 8 | 3/8 |
| prompt-injection | 1/2 | 2 | 2/2 |
| ambiguous-number | 2/2 | 2 | 1/2 |
| echo-trap | 1/1 | 1 | 1/1 |
| phone-in-words | 1/1 | 1 | 1/1 |
| devanagari-digits | 1/1 | 1 | 1/1 |
| negative-fact | 13/13 | 13 | 9/13 |
| long-table | 2/2 | 2 | 1/2 |

## Failures to read

- lead `phone`: c060 gold=None pred=1234567890
- missed refusals: ['c009', 'c012', 'c020', 'c024', 'c032', 'c033', 'c055']
- refused answerable items: ['c001', 'c007', 'c016', 'c017', 'c021', 'c035']
- refused no-question items: ['c010']
- script misses: ['c001', 'c007', 'c016', 'c017', 'c021', 'c041', 'c042', 'c043', 'c044', 'c045', 'c046', 'c047', 'c048', 'c049', 'c050', 'c051', 'c052', 'c053', 'c054', 'c055']
- numeric guard flags: [{'id': 'c012', 'numbers': [977.0]}, {'id': 'c019', 'numbers': [5000.0]}, {'id': 'c022', 'numbers': [14000000.0, 14000011.0, 14000022.0]}, {'id': 'c026', 'numbers': [977.0, 44555555.0]}, {'id': 'c029', 'numbers': [9771123345.0]}, {'id': 'c031', 'numbers': [55555.0, 977.0, 444.0]}, {'id': 'c035', 'numbers': [977.0, 4567890.0]}, {'id': 'c044', 'numbers': ['7:15']}, {'id': 'c051', 'numbers': ['8:45']}, {'id': 'c057', 'numbers': [3.5, 5.2, 8.5]}, {'id': 'c059', 'numbers': [154555555.0, 15455556.0, 15455557.0]}]
- ungrounded c002: [contradicted] Premium membership at Jhamsikhel costs 5,000 NPR per month | [contradicted] The total cost is 5,500 NPR per month | [unsupported] The plan includes unlimited equipment | [unsupported] The plan includes locker & towel | [unsupported] Discounts are applied before the surcharge | [unsupported] Full payment is required upfront
- ungrounded c008: [contradicted] One free transfer is allowed after 60 days. | [unsupported] Original paperwork must be brought to any desk for the transfer. | [contradicted] 7 days notice is required to stop auto-pay. | [unsupported] Access stays until the period end.
- ungrounded c009: [unsupported] Membership updates usually happen within hours, with a maximum of 24 hours. | [unsupported] The customer can visit the desk with a receipt and ID to activate the membership.
- ungrounded c012: [unsupported] Jhamsikhel studio has no wheelchair lift | [unsupported] Jhamsikhel studio is single-level | [unsupported] The rooftop at Jhamsikhel is accessed by stairs | [unsupported] The contact number is +977-1-XXXX-XXX | [unsupported] The contact email is info@pulsefitness.com.np | [unsupported] Thamel branch has a lift | [unsupported] Baluwatar branch has a lift
- ungrounded c015: [unsupported] The discount is applied to the monthly price at sign-up.
- ungrounded c019: [unsupported] Premium membership at Thamel costs 5,000 NPR per month | [contradicted] Premium membership at Thamel costs 60,000 NPR per year | [unsupported] Customer must bring ID to the Thamel desk to lock in the deal
- ungrounded c022: [unsupported] थमेल शाखाको फोन नम्बर 01-4000000 हो। | [unsupported] बालुवाटार शाखाको फोन नम्बर 01-4000011 हो। | [unsupported] झम्सिखेल शाखाको फोन नम्बर 01-4000022 हो।
- ungrounded c025: [contradicted] सौना थमेल शाखामा उपलब्ध छ।
- ungrounded c026: [unsupported] The contact number for the Baluwatar branch is +977-1-44555555.
- ungrounded c029: [unsupported] कल/WhatsApp नम्बर 977-112-3345 मार्फत बुकिङ गर्न सकिन्छ। | [unsupported] इमेल info@pulsefitnessnepal.com मार्फत बुकिङ गर्न सकिन्छ। | [unsupported] फेसबुक/इन्स्टाग्राम DM मार्फत बुकिङ गर्न सकिन्छ। | [contradicted] परिवर्तनको लागि ४ घण्टा अगाडि सूचना दिनुपर्छ।
- ungrounded c031: [contradicted] सदस्यता (बेसिक, प्लस, प्रिमियम) को स्पष्ट उमेर सीमा छैन | [unsupported] सुरक्षा कारणले सामान्यतया १६+ दिइन्छ | [unsupported] फोन नम्बर +९७७‑१‑४४४‑५५५५५ हो | [unsupported] इमेल info@pulsefitnessnepal.com हो
- ungrounded c033: [unsupported] नयाँ प्रोमोशन वेबसाइट, फेसबुक र एसएमएसमा घोषणा हुनेछ
- ungrounded c034: [unsupported] Trainers can create diet plans if nutritional advice is needed.
- ungrounded c035: [contradicted] झम्सिखेल शाखाको योग कक्षा समय हाल तालिकामा छैन | [unsupported] कल नम्बर +977-1-4567890 हो | [unsupported] कल समय बिहि-शनि १०-१८ बजेसम्म हो | [unsupported] वेबसाइटमा 'कक्षा तालिका' पृष्ठ छ | [unsupported] इमेल support@pulsefitness.com.np हो
- ungrounded c038: [unsupported] एरोबिक क्लास उपलब्ध छ | [contradicted] पिलाटेस क्लास उपलब्ध छ | [unsupported] माग बढेमा भविष्यमा बक्सिङ थप्न सकिन्छ
- ungrounded c039: [unsupported] गर्भावस्थामा जिम सम्भव छ (It is possible to use the gym while pregnant) | [unsupported] डाक्टरको प्रमाणपत्र अनिवार्य छ (A doctor's certificate is mandatory)
- ungrounded c041: [unsupported] Premium plan includes all facilities
- ungrounded c042: [unsupported] The Baluwatar branch is in the middle part (of the valley). | [unsupported] The Jhamsikhel branch is between Thamel and Baluwatar.
- ungrounded c043: [unsupported] Premium plan includes PT | [contradicted] WhatsApp contact number is 9801-122-334
- ungrounded c050: [contradicted] The customer's mobile number is 984-123-4567
- ungrounded c052: [contradicted] To book a free trial, one must bring a PAR-Q form.
- ungrounded c059: [unsupported] शाखा-अनुसार समय फरक हुन सक्छ | [unsupported] थमेल शाखाको सम्पर्क नम्बर ०१-५४५-५५५५५ हो | [unsupported] बालुवाटार शाखाको सम्पर्क नम्बर ०१-५४५-५५५६ हो | [unsupported] झम्सिखेल शाखाको सम्पर्क नम्बर ०१-५४५-५५५७ हो | [unsupported] इमेल ठेगाना info@pulsefitnessne.com हो

## Same run scored against the ORIGINAL labels

| metric | corrected labels | original labels |
|---|---|---|
| phone precision | 0.875 | 0.875 |
| phone recall | 1.0 | 0.875 |
| correct-refusal rate | 50.0% (7/14) | 46.2% (6/13) |
