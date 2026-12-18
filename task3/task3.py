import json, os
from dotenv import load_dotenv
from groq import Groq

load_dotenv()
client = Groq(api_key=os.getenv("GROQ_API_KEY"))

# Our data
customers = {
    1: {"id": 1, "name": "Arun", "plan": "Basic", "city": "Chennai"},
    2: {"id": 2, "name": "Priya", "plan": "Premium", "city": "Chennai"},
    3: {"id": 3, "name": "Rahul", "plan": "Basic", "city": "Bangalore"},
    4: {"id": 4, "name": "Divya", "plan": "Premium", "city": "Chennai"},
}

def get_customer(customer_id):
    return customers.get(customer_id, {"error": "Customer not found"})

# Tool schema - LLM ku idha anupuvom
tools = [
    {
        "type": "function",
        "function": {
            "name": "get_customer",
            "description": "Get customer details by customer_id",
            "parameters": {
                "type": "object",
                "properties": {
                    "customer_id": {"type": "integer", "description": "The customer ID"}
                },
                "required": ["customer_id"]
            }
        }
    }
]

# Step 1: User message anuppu
messages = [{"role": "user", "content": "Tell me the plan of customer 2"}]

response = client.chat.completions.create(
    model="openai/gpt-oss-120b",
    messages=messages,
    tools=tools,
    tool_choice="auto"
)

message = response.choices[0].message
print("First response:", message)

# Step 2: Tool call detect pannu
if message.tool_calls:
    tool_call = message.tool_calls[0]
    print(f'Tool called: {tool_call.function.name}({tool_call.function.arguments})')
    
    args = json.loads(tool_call.function.arguments)
    result = get_customer(args["customer_id"])
    print("Tool result:", result)
    
    # Step 3: Tool result ah thirumba anuppu
    messages.append(message)
    messages.append({
        "role": "tool",
        "tool_call_id": tool_call.id,
        "content": json.dumps(result)
    })
    
    final_response = client.chat.completions.create(
        model="openai/gpt-oss-120b",
        messages=messages
    )
    
    final_answer = final_response.choices[0].message.content
    print(f"Final: {final_answer}")
else:
    print("No tool call, direct answer:", message.content)