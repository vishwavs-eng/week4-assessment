import json, os
from dotenv import load_dotenv
from groq import Groq

load_dotenv()
client = Groq(api_key=os.getenv("GROQ_API_KEY"))

invoices = [
    "Invoice INV-204 from Sri Traders dated 12 March 2026 for Rs. 45,000 including 18% GST",
    "Invoice INV-205 from Kumar Stores dated 15 March 2026 for Rs. 12,500 including 5% GST",
    "Invoice INV-206 from Lakshmi Enterprises dated 18 March 2026 for Rs. 78,000 including 18% GST",
    "Invoice INV-207 from Raja Traders dated 20 March 2026 for Rs. 9,999 including 12% GST",
    "Invoice INV-208 from Devi Agencies dated 22 March 2026 for Rs. 1,20,000 including 18% GST"
]

clean_needed = 0

for text in invoices:
    prompt = f'Respond ONLY with valid JSON. No explanation. Schema: {{"invoice_number": "string", "vendor": "string", "date": "YYYY-MM-DD", "amount": number, "gst_percent": number}} Extract: {text}'
    
    response = client.chat.completions.create(
        model="openai/gpt-oss-120b",
        messages=[{"role": "user", "content": prompt}],
        response_format={"type": "json_object"}
    )
    
    output = response.choices[0].message.content
    print(output)
    
    if "```" in output:
        clean_needed += 1
        
    parsed = json.loads(output)
    print("Parsed:", parsed)
    print("---")

print(f"Cleaning needed without JSON mode: {clean_needed}/5")