import json, os
from dotenv import load_dotenv
from groq import Groq
from pydantic import BaseModel, ValidationError, Field
from datetime import date

load_dotenv()
client = Groq(api_key=os.getenv("GROQ_API_KEY"))

class Invoice(BaseModel):
    invoice_number: str
    vendor: str
    date: date
    amount: float = Field(gt=0)
    gst_percent: float = Field(ge=0, le=28)

def extract_invoice(text):
    prompt = f'Respond ONLY with valid JSON. No explanation. Schema: {{"invoice_number": "string", "vendor": "string", "date": "YYYY-MM-DD", "amount": number, "gst_percent": number}} Extract: {text}'
    for attempt in range(1, 4):
        response = client.chat.completions.create(
            model="openai/gpt-oss-120b",
            messages=[{"role": "user", "content": prompt}],
            response_format={"type": "json_object"}
        )
        output = response.choices[0].message.content
        print(f"Raw output: {output}")
        try:
            invoice = Invoice.model_validate_json(output)
            print(f"Attempt {attempt}: success")
            print(invoice)
            return invoice, attempt
        except ValidationError as e:
            print(f"Attempt {attempt}: validation error ({e.errors()[0]['msg']})")
            prompt = f"Previous JSON failed validation: {e}. Fix it and respond ONLY with valid JSON. Schema: {{\"invoice_number\": \"string\", \"vendor\": \"string\", \"date\": \"YYYY-MM-DD\", \"amount\": number > 0, \"gst_percent\": number between 0 and 28}} Original text: {text} Previous output: {output}"
    print("Failed after 3 attempts")
    return None, 3

print("=== Normal Invoice ===")
inv, att = extract_invoice("Invoice INV-204 from Sri Traders dated 12 March 2026 for Rs. 45,000 including 18% GST")
print()

print("=== Confusing Invoice - 45% GST ===")
inv2, att2 = extract_invoice("Invoice INV-999 from Test Traders dated 12 March 2026 for Rs. 45,000 including 45% GST")
print()

print("=== Bonus Table ===")
samples = [
    "Invoice INV-204 from Sri Traders dated 12 March 2026 for Rs. 45,000 including 18% GST",
    "Invoice INV-205 from Kumar Stores dated 15 March 2026 for Rs. 12,500 including 5% GST",
    "Invoice INV-206 from Lakshmi Enterprises dated 18 March 2026 for Rs. 78,000 including 18% GST",
    "Invoice INV-207 from Raja Traders dated 20 March 2026 for Rs. 9,999 including 12% GST",
    "Invoice INV-208 from Devi Agencies dated 22 March 2026 for Rs. 1,20,000 including 18% GST"
]
results = {1:0, 2:0, 3:0, "failed":0}
for s in samples:
    inv, att = extract_invoice(s)
    if inv:
        results[att] += 1
    else:
        results["failed"] += 1
    print("---")
print("Attempt 1 passed:", results[1])
print("Attempt 2 passed:", results[2])
print("Attempt 3 passed:", results[3])
print("Failed:", results["failed"])