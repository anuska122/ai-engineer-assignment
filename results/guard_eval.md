# Numeric guard evaluation (no model calls)

| | result |
|---|---|
| false alarms on clean reference answers | 0/40  |
| one-number perturbations caught | 17/23 |

Missed perturbations (the changed number exists elsewhere in the context, so a
bag-of-numbers check cannot see that it is attached to the wrong thing):

- c011: Spin (indoor cycling) runs at Baluwatar only, as it is the only branch with a bike studio. Classes are Tuesday, Thursday and Saturday at 9:00 and 18:00, capped 
- c023: आइतबार बालुवाटार शाखा बन्द रहन्छ। आइतबार थमेल बिहान ९:०० देखि बेलुका ७:०० र झम्सिखेल बिहान ८:०० देखि बेलुका ६:०० बजेसम्म खुल्छ।
- c035: झम्सिखेलमा योग मङ्गलबार, बिहीबार र शनिबार बिहान ९:०० बजे हुन्छ। योग प्लस र प्रिमियम योजनामा समावेश छ; बेसिक सदस्यले ग्रुप क्लास लिन मिल्दैन।
- c036: बालुवाटारमा महिलाका लागि छुट्टै समय छैन; शाखा खुला संरचनाको हुनाले छुट्याउन सम्भव भएन। थमेलमा हरेक दिन बिहान १३:०० देखि दिउँसो १:०० बजेसम्म पूरै फ्लोर महिलाका ल
- c044: Ho, aaitabar Thamel bihana 9:00 dekhi beluka 7:00 samma khulcha. Baluwatar aaitabar banda huncha. Banda hunu bhanda 45 minute agadi antim prawesh.
- c051: Baluwatar somabar dekhi sukrabar bihana 7:00 dekhi rati 9:30 samma khulcha. Sanibar bihana 6:00 dekhi beluka 8:00, ra aaitabar banda. Antim prawesh banda hunu b
